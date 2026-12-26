"""Sammelabruf der aktuellen Wasserstände (eine Anfrage für alle Stationen)."""

from datetime import datetime, timedelta
from itertools import batched

from django.db import DatabaseError

from apps.datasources.models import DataSource, ImportRun
from apps.datasources.services import locks, runs

from ..models import TimeSeries
from . import cache
from .catalog import apply_series_metadata, load_validators, store_validators
from .measurements import store
from .sources import WATER_LEVEL, lock_name

LOCK_TTL = timedelta(minutes=10)
CHUNK = 100


def fetch_current(source: DataSource, adapter, *, now: datetime) -> ImportRun:
    with locks.job_lock(lock_name("current"), LOCK_TTL):
        runs.mark_interrupted(source, ImportRun.Job.CURRENT)
        with runs.record_run(source, ImportRun.Job.CURRENT) as run:
            batch = adapter.fetch_current(WATER_LEVEL, load_validators(source, "current"))
            if batch.not_modified:
                run.add("not_modified")
                return run.run
            for issue in batch.issues:
                run.error(issue.subject, issue.message)

            incoming = {
                station.external_id: series
                for station in batch.stations
                for series in station.series
                if series.code == WATER_LEVEL
            }
            ids = dict(
                TimeSeries.objects.filter(
                    station__source=source,
                    source_code=WATER_LEVEL,
                    station__external_id__in=incoming,
                ).values_list("id", "station__external_id")
            )
            # Neue Stationen übernimmt der nächste Kataloglauf vollständig.
            run.add("not_in_catalog", len(incoming) - len(ids))
            failed = False
            for chunk in batched(sorted(ids), CHUNK, strict=False):
                failed |= not _store_chunk(chunk, ids, incoming, run, now)
            if not any(run.counts.get(key) for key in ("created", "corrected", "unchanged")):
                # Eine Antwort ohne brauchbaren Wert ist kein erfolgreicher Abruf.
                run.fail("quelle", "Kein einziger aktueller Wert konnte übernommen werden.")
            if not failed and not batch.issues and len(ids) == len(incoming):
                store_validators(source, "current", batch.validators)
            cache.invalidate()
    return run.run


def _store_chunk(chunk, ids, incoming, run, now) -> bool:
    try:
        with run.unit():
            locked = list(
                TimeSeries.objects.select_for_update().filter(id__in=chunk).order_by("id")
            )
            items = []
            for series in locked:
                record = incoming[ids[series.id]]
                apply_series_metadata(series, record, run)
                if series.unit_conflict:
                    continue
                if record.current is None:
                    run.add("without_current")
                    continue
                items.append((series, record.current))
                series.last_success_at = now
            store(items, run=run, now=now)
            TimeSeries.objects.bulk_update(
                locked,
                [
                    "name",
                    "equidistance_minutes",
                    "source_comment",
                    "source_unit",
                    "unit_conflict",
                    "latest_observed_at",
                    "latest_value",
                    "source_state_at",
                    "state_mnw_mhw",
                    "state_nsw_hsw",
                    "last_success_at",
                ],
            )
        return True
    except DatabaseError as exc:
        if len(chunk) > 1:
            # Eine fehlerhafte Reihe darf die übrigen nicht mitreißen.
            results = [_store_chunk((item,), ids, incoming, run, now) for item in chunk]
            return all(results)
        run.error(ids[chunk[0]], f"Nicht gespeichert: {type(exc).__name__}")
        return False
