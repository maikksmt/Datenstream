"""Idempotentes Speichern von Messwerten mit Korrekturrevisionen."""

from collections.abc import Iterable
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction

from apps.datasources.adapters.contracts import MeasurementRecord
from apps.datasources.services.runs import RunRecorder

from ..models import Measurement, MeasurementRevision, TimeSeries
from . import condense


def _metadata(record: MeasurementRecord) -> dict | None:
    data = {"stateMnwMhw": record.state_mnw_mhw, "stateNswHsw": record.state_nsw_hsw}
    return {k: v for k, v in data.items() if v} or None


def _usable(series: TimeSeries, record: MeasurementRecord, now: datetime, run: RunRecorder) -> bool:
    if record.value is None:
        # Fehlender Wert ist keine Messung und löscht auch keine vorhandene.
        run.add("null_values")
        return False
    if record.measured_at > now + timedelta(minutes=settings.FUTURE_TOLERANCE_MINUTES):
        run.add("quarantined_future")
        run.error(str(series.id), f"Messzeit in der Zukunft: {record.measured_at.isoformat()}")
        return False
    return True


def store(
    items: Iterable[tuple[TimeSeries, MeasurementRecord]], *, run: RunRecorder, now: datetime
) -> None:
    """Speichert Messwerte bereits gesperrter Reihen (select_for_update) in einer Transaktion.

    Ein später eintreffender älterer Wert setzt den neuesten Stand nie zurück.
    """
    assert transaction.get_connection().in_atomic_block  # noqa: S101 - Programmierfehler
    pending: dict[tuple, tuple[TimeSeries, MeasurementRecord]] = {}
    for series, record in items:
        if _usable(series, record, now, run):
            pending[(series.id, record.measured_at)] = (series, record)
    if not pending:
        return

    series_ids = {series_id for series_id, _ in pending}
    times = {measured_at for _, measured_at in pending}
    stored = Measurement.objects.filter(time_series_id__in=series_ids)
    if len(series_ids) == 1:
        stored = stored.filter(measured_at__range=(min(times), max(times)))
    else:
        # Sammelabruf: Einzelne Werte können Wochen alt sein. Ein gemeinsamer Bereich
        # würde dann das halbe Archiv aller Reihen in den Speicher laden.
        stored = stored.filter(measured_at__in=times)
    existing = {
        (row.time_series_id, row.measured_at): row
        for row in stored
        if (row.time_series_id, row.measured_at) in pending
    }

    # Bewusst verdichtete Zeiträume werden durch erneute Abrufe nicht wieder aufgefüllt.
    affected = {
        key[1]: key
        for key, (_, record) in pending.items()
        if key not in existing or existing[key].value != record.value
    }
    closed = condense.note_changes(affected) if affected else set()

    created, changed, revisions = [], [], []
    for key, (series, record) in pending.items():
        if closed and key[1] in affected and condense.local_day(key[1]) in closed:
            run.add("condensed_skipped")
            continue
        metadata = _metadata(record)
        row = existing.get(key)
        if row is None:
            created.append(
                Measurement(
                    time_series=series,
                    measured_at=record.measured_at,
                    value=record.value,
                    first_received_at=now,
                    last_changed_at=now,
                    source_metadata=metadata,
                )
            )
        elif row.value != record.value:
            revisions.append(
                MeasurementRevision(
                    measurement=row,
                    old_value=row.value,
                    new_value=record.value,
                    old_metadata=row.source_metadata,
                    new_metadata=metadata,
                    import_run=run.run,
                    received_at=now,
                )
            )
            # Der alte Quellstatus galt für den alten Wert und wird nicht übernommen.
            row.value, row.source_metadata, row.last_changed_at = record.value, metadata, now
            changed.append(row)
        else:
            run.add("unchanged")
            if metadata and metadata != row.source_metadata:
                row.source_metadata = metadata
                changed.append(row)

    Measurement.objects.bulk_create(created, batch_size=1000)
    Measurement.objects.bulk_update(
        changed, ["value", "source_metadata", "last_changed_at"], batch_size=500
    )
    MeasurementRevision.objects.bulk_create(revisions, batch_size=500)
    run.add("created", len(created))
    run.add("corrected", len(revisions))

    for series, record in sorted(pending.values(), key=lambda item: item[1].measured_at):
        _advance_latest(series, record)


def _advance_latest(series: TimeSeries, record: MeasurementRecord) -> None:
    if series.latest_observed_at and record.measured_at < series.latest_observed_at:
        return
    corrected = (
        series.latest_observed_at == record.measured_at and series.latest_value != record.value
    )
    series.latest_observed_at = record.measured_at
    series.latest_value = record.value
    if record.state_mnw_mhw or record.state_nsw_hsw:
        series.source_state_at = record.measured_at
        series.state_mnw_mhw = record.state_mnw_mhw or ""
        series.state_nsw_hsw = record.state_nsw_hsw or ""
    elif corrected and series.source_state_at == record.measured_at:
        series.source_state_at = None
        series.state_mnw_mhw = series.state_nsw_hsw = ""
