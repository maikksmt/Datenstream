"""Stationskatalog, Zeitreihenmetadaten und Referenzwerte übernehmen."""

import hashlib
import json
from datetime import datetime, timedelta

from django.contrib.gis.geos import Point
from django.db import DatabaseError, transaction

from apps.datasources.adapters.contracts import (
    ReferenceRecord,
    SeriesRecord,
    StationRecord,
    Validators,
)
from apps.datasources.models import DataSource, HttpValidator, ImportRun
from apps.datasources.services import locks, runs
from apps.datasources.services.runs import RunRecorder

from ..models import (
    Measurement,
    MeasurementParameter,
    ReferenceValue,
    Station,
    TimeSeries,
    WaterBody,
)
from . import cache
from .sources import lock_name

LOCK_TTL = timedelta(minutes=15)
# Erst nach längerem Fehlen in vollständigen Katalogen inaktiv, niemals gelöscht.
DEACTIVATE_AFTER = timedelta(days=7)
TIDAL_CODES = {"MThw", "MTnw", "HThw", "NTnw"}
INLAND_CODES = {"MNW", "MHW"}


def load_validators(source: DataSource, resource: str) -> Validators | None:
    row = HttpValidator.objects.filter(source=source, resource=resource).first()
    return Validators(row.etag, row.last_modified) if row else None


def store_validators(source: DataSource, resource: str, validators: Validators) -> None:
    if validators.etag or validators.last_modified:
        HttpValidator.objects.update_or_create(
            source=source,
            resource=resource,
            defaults={"etag": validators.etag, "last_modified": validators.last_modified},
        )
    else:
        HttpValidator.objects.filter(source=source, resource=resource).delete()


def classify_tidal(series: SeriesRecord) -> tuple[str, str]:
    """Zuordnung nur anhand der von der Quelle gelieferten Kennwertarten, nie nach Namen."""
    codes = {reference.code for reference in series.references}
    tidal, inland = codes & TIDAL_CODES, codes & INLAND_CODES
    if tidal and not inland:
        return Station.Tidal.TIDAL, f"PEGELONLINE-Kennwerte {', '.join(sorted(tidal))}"
    if inland and not tidal:
        return Station.Tidal.INLAND, f"PEGELONLINE-Kennwerte {', '.join(sorted(inland))}"
    return Station.Tidal.UNKNOWN, ""


def fingerprint(record: ReferenceRecord) -> str:
    content = [record.code, record.name, record.unit, str(record.value), record.validity]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _sync_references(series: TimeSeries, record: SeriesRecord, now: datetime) -> None:
    incoming = {fingerprint(item): item for item in record.references}
    known = {row.fingerprint: row for row in series.references.all()}
    ReferenceValue.objects.bulk_create(
        ReferenceValue(
            time_series=series,
            code=item.code,
            name=item.name,
            unit=item.unit,
            value=item.value,
            validity=item.validity,
            fingerprint=key,
            first_seen_at=now,
        )
        for key, item in incoming.items()
        if key not in known
    )
    for key, row in known.items():
        if row.active != (key in incoming):
            row.active = key in incoming
            row.deactivated_at = None if row.active else now
            row.save(update_fields=["active", "deactivated_at"])


def apply_series_metadata(series: TimeSeries, record: SeriesRecord, run: RunRecorder) -> None:
    """Metadaten einer gesperrten oder neuen Reihe; blockiert bei Einheitenwechsel."""
    series.name = record.name
    series.equidistance_minutes = record.equidistance_minutes
    series.source_comment = record.comment
    if record.unit == series.source_unit:
        series.unit_conflict = ""
    elif Measurement.objects.filter(time_series=series).exists():
        series.unit_conflict = record.unit
        run.error(str(series.id), f"Einheit wechselte von {series.source_unit} zu {record.unit}")
    else:
        series.source_unit = record.unit
        series.unit_conflict = ""


def _save_station(source, record: StationRecord, parameters: dict, run: RunRecorder, now) -> None:
    water = None
    if record.water_key:
        water, _ = WaterBody.objects.update_or_create(
            source=source,
            external_key=record.water_key,
            defaults={"shortname": record.water_shortname, "longname": record.water_longname},
        )
    location = None
    if record.longitude is not None:
        location = Point(record.longitude, record.latitude, srid=4326)
    station, created = Station.objects.update_or_create(
        source=source,
        external_id=record.external_id,
        defaults={
            "number": record.number,
            "shortname": record.shortname,
            "longname": record.longname,
            "water_body": water,
            "river_km": record.river_km,
            "location": location,
            "agency": record.agency,
            "remark": record.remark,
            "active": True,
            "last_seen_at": now,
            "missing_since": None,
        },
        create_defaults={
            "number": record.number,
            "shortname": record.shortname,
            "longname": record.longname,
            "water_body": water,
            "river_km": record.river_km,
            "location": location,
            "agency": record.agency,
            "remark": record.remark,
            "first_seen_at": now,
            "last_seen_at": now,
        },
    )
    run.add("stations_created" if created else "stations_updated")
    if location is None:
        run.add("stations_without_location")

    for item in record.series:
        if item.code not in parameters:
            parameters[item.code], _ = MeasurementParameter.objects.get_or_create(
                code=item.code, defaults={"name": item.name or item.code}
            )
        series, new = TimeSeries.objects.select_for_update().get_or_create(
            station=station,
            source_code=item.code,
            defaults={"parameter": parameters[item.code], "source_unit": item.unit},
        )
        run.add("series_created" if new else "series_updated")
        apply_series_metadata(series, item, run)
        series.gauge_zero = item.gauge_zero
        series.save(
            update_fields=[
                "name",
                "equidistance_minutes",
                "source_comment",
                "source_unit",
                "unit_conflict",
                "gauge_zero",
            ]
        )
        _sync_references(series, item, now)
        if item.code == "W" and not station.tidal_manual:
            classification, basis = classify_tidal(item)
            if (classification, basis) != (station.tidal_classification, station.tidal_source):
                station.tidal_classification = classification
                station.tidal_source = basis
                station.tidal_updated_at = now
                station.save(
                    update_fields=["tidal_classification", "tidal_source", "tidal_updated_at"]
                )


def _deactivate_missing(source: DataSource, run: RunRecorder, now: datetime) -> None:
    active = Station.objects.filter(source=source, active=True)
    missing = active.filter(missing_since__lte=now - DEACTIVATE_AFTER)
    # Verschwindet mehr als die Hälfte, ist eher die Quelle gestört als der Pegel abgebaut.
    if missing.count() * 2 > active.count():
        run.error("katalog", "Mehr als die Hälfte der Stationen fehlt; nichts deaktiviert.")
        return
    run.add("stations_deactivated", missing.update(active=False))


def sync_catalog(source: DataSource, adapter, *, now: datetime) -> ImportRun:
    with locks.job_lock(lock_name("catalog"), LOCK_TTL) as renew:
        runs.mark_interrupted(source, ImportRun.Job.CATALOG)
        with runs.record_run(source, ImportRun.Job.CATALOG) as run:
            batch = adapter.fetch_catalog(load_validators(source, "catalog"))
            if batch.not_modified:
                run.add("not_modified")
                # Nur Stationen des zuletzt gelesenen Katalogs gelten weiter als gesehen.
                Station.objects.filter(source=source, missing_since=None).update(last_seen_at=now)
                _deactivate_missing(source, run, now)
                return run.run
            for issue in batch.issues:
                run.error(issue.subject, issue.message)

            parameters = {p.code: p for p in MeasurementParameter.objects.all()}
            for index, record in enumerate(batch.stations):
                try:
                    with transaction.atomic():
                        _save_station(source, record, parameters, run, now)
                except DatabaseError as exc:
                    parameters = {p.code: p for p in MeasurementParameter.objects.all()}
                    run.error(record.external_id, f"Nicht gespeichert: {type(exc).__name__}")
                if index % 100 == 99:
                    renew()

            if not run.error_count:
                Station.objects.filter(
                    source=source, missing_since=None, last_seen_at__lt=now
                ).update(missing_since=now)
                _deactivate_missing(source, run, now)
                store_validators(source, "catalog", batch.validators)
            cache.invalidate()
    return run.run
