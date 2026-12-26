"""Historienabgleich: überlappende Zeitfenster mit eigenem, spät fortgeschriebenem Cursor."""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import DatabaseError
from django.db.models import F, Q, QuerySet

from apps.dashboards.models import DashboardConfiguration
from apps.datasources.adapters.contracts import SourceError, SourceRateLimited, SourceUnavailable
from apps.datasources.models import DataSource, ImportRun
from apps.datasources.services import locks, runs
from apps.datasources.services.runs import RunRecorder
from apps.streams.models import ConfigurationRevision

from ..models import HistoryGap, TimeSeries
from . import cache
from .measurements import store
from .sources import WATER_LEVEL, lock_name

LOCK_TTL = timedelta(minutes=10)
MAX_CONSECUTIVE_FAILURES = 3


@dataclass(frozen=True, slots=True)
class Window:
    start: datetime
    end: datetime
    gap: tuple[datetime, datetime] | None = None


def plan_window(series: TimeSeries, now: datetime, hours: int | None = None) -> Window:
    """Zeitfenster ab letztem Abgleich minus Überlappung, begrenzt durch das Quellenlimit."""
    config = settings.PEGELONLINE
    end = now.replace(microsecond=0)
    oldest = end - timedelta(days=config["HISTORY_LIMIT_DAYS"])
    cursor = series.history_reconciled_until
    if hours is not None:
        return Window(max(end - timedelta(hours=hours), oldest), end)
    if cursor is None:
        return Window(max(end - timedelta(hours=config["BOOTSTRAP_HOURS"]), oldest), end)
    start = cursor - timedelta(hours=config["OVERLAP_HOURS"])
    if start >= oldest:
        return Window(start, end)
    # Nur was nach dem Cursor liegt, wurde nie abgeglichen und ist jetzt verloren.
    return Window(oldest, end, (cursor, oldest) if cursor < oldest else None)


def candidates(source: DataSource) -> QuerySet[TimeSeries]:
    return TimeSeries.objects.filter(
        station__source=source, station__active=True, source_code=WATER_LEVEL, unit_conflict=""
    )


def due_series(source: DataSource, now: datetime) -> QuerySet[TimeSeries]:
    interval = timedelta(seconds=settings.PEGELONLINE["RECONCILE_INTERVAL"])
    return candidates(source).filter(
        Q(history_checked_at__isnull=True) | Q(history_checked_at__lte=now - interval)
    )


def prioritized(queryset: QuerySet[TimeSeries], limit: int | None) -> list[TimeSeries]:
    """Fokusstationen aller Ansichten zuerst, danach am längsten nicht geprüfte Reihen."""
    focus = set()
    for ids in DashboardConfiguration.objects.values_list("focus_external_ids", flat=True):
        focus.update(ids)
    for ids in ConfigurationRevision.objects.filter(
        number=F("profile__revision"), profile__archived_at__isnull=True
    ).values_list("overrides__module__focus_ids", flat=True):
        focus.update(ids or [])
    rows = list(
        queryset.select_related("station").order_by(
            F("history_checked_at").asc(nulls_first=True), "id"
        )
    )
    rows.sort(key=lambda s: (s.history_checked_at is not None, s.station.external_id not in focus))
    return rows[:limit]


def reconcile_series(
    series: TimeSeries, adapter, *, run: RunRecorder, now: datetime, hours: int | None = None
) -> None:
    """Lädt außerhalb der Transaktion und speichert Werte und Cursor gemeinsam."""
    window = plan_window(series, now, hours)
    batch = adapter.fetch_window(
        series.station.external_id, series.source_code, window.start, window.end
    )
    subject = series.station.external_id
    for issue in batch.issues:
        run.error(issue.subject, issue.message)

    with run.unit():
        locked = TimeSeries.objects.select_for_update().get(pk=series.pk)
        if locked.unit_conflict:
            run.error(subject, "Einheitenwechsel: Historie nicht gespeichert.")
            return
        store([(locked, record) for record in batch.measurements], run=run, now=now)
        if not batch.measurements:
            run.add("empty_windows")
        locked.history_checked_at = now
        locked.history_error = ""
        if batch.issues:
            # Unvollständig gelesenes Fenster: Cursor bleibt, der nächste Lauf wiederholt es.
            locked.history_error = f"{len(batch.issues)} ungültige Messwerte"
        else:
            _advance_cursor(locked, window, run, now)
            locked.last_success_at = now
        locked.save()


def _advance_cursor(series: TimeSeries, window: Window, run: RunRecorder, now: datetime) -> None:
    if window.gap:
        HistoryGap.objects.get_or_create(
            time_series=series,
            start=window.gap[0],
            end=window.gap[1],
            defaults={"detected_at": now},
        )
        run.add("unrecoverable_gaps")
        run.error(
            str(series.id),
            f"Nicht nachladbare Lücke {window.gap[0].isoformat()} bis {window.gap[1].isoformat()}",
        )
        series.history_reconciled_from = window.start
        series.history_reconciled_until = window.end
        return
    until = series.history_reconciled_until
    if until is None:
        config = settings.PEGELONLINE
        if window.end - window.start < timedelta(hours=config["BOOTSTRAP_HOURS"]):
            # Zu kurz für den Erstimport: Der nächste reguläre Lauf holt das ganze Fenster.
            return
        series.history_reconciled_from = window.start
        series.history_reconciled_until = window.end
        return
    if window.start > until:
        # Fenster schließt nicht an: Der Cursor bleibt, damit die Zwischenzeit folgt.
        return
    series.history_reconciled_from = min(series.history_reconciled_from, window.start)
    series.history_reconciled_until = max(until, window.end)


def _process(rows, adapter, *, run, clock, hours=None, renew=None, max_seconds=None) -> None:
    deadline = None if max_seconds is None else time.monotonic() + max_seconds
    consecutive = 0
    for series in rows:
        if deadline is not None and time.monotonic() >= deadline:
            run.add("deferred", 1)
            break
        if renew is not None and not renew():
            run.error("sperre", "Jobsperre verloren, Lauf beendet.")
            break
        try:
            reconcile_series(series, adapter, run=run, now=clock(), hours=hours)
            run.add("series")
            consecutive = 0
        except SourceRateLimited as exc:
            # Die Quelle verlangt eine Pause; die Reihe bleibt fällig.
            run.fail("quelle", str(exc))
            break
        except SourceError as exc:
            _note_failure(series, str(exc), clock())
            run.error(series.station.external_id, str(exc))
            consecutive = consecutive + 1 if isinstance(exc, SourceUnavailable) else 0
            if consecutive >= MAX_CONSECUTIVE_FAILURES:
                run.fail("quelle", "Mehrere Abrufe in Folge fehlgeschlagen, Lauf beendet.")
                break
        except DatabaseError as exc:
            _note_failure(series, type(exc).__name__, clock())
            run.error(series.station.external_id, f"Nicht gespeichert: {type(exc).__name__}")
    if len(rows) >= MAX_CONSECUTIVE_FAILURES and not run.counts.get("series"):
        run.fail("quelle", "Keine einzige Reihe konnte abgeglichen werden.")
    cache.invalidate()


def _note_failure(series: TimeSeries, message: str, now: datetime) -> None:
    TimeSeries.objects.filter(pk=series.pk).update(
        history_checked_at=now, history_error=message[:300]
    )


def run_history(
    source: DataSource,
    adapter,
    *,
    clock,
    limit: int | None = None,
    max_seconds: float | None = None,
    hours: int | None = None,
    only_due: bool = True,
) -> ImportRun:
    """Geplanter oder vollständiger manueller Abgleich; höchstens einer gleichzeitig."""
    with locks.job_lock(lock_name("history"), LOCK_TTL) as renew:
        runs.mark_interrupted(source, ImportRun.Job.HISTORY, older_than=LOCK_TTL)
        now = clock()
        rows = prioritized(due_series(source, now) if only_due else candidates(source), limit)
        with runs.record_run(source, ImportRun.Job.HISTORY, window_end=now) as run:
            _process(
                rows,
                adapter,
                run=run,
                clock=clock,
                hours=hours,
                renew=renew,
                max_seconds=max_seconds,
            )
    return run.run


def run_history_for_stations(
    source: DataSource, adapter, external_ids: list[str], *, clock, hours: int | None = None
) -> ImportRun:
    """Gezielter Abruf. Parallel zum geplanten Lauf unkritisch: Speicherung sperrt je Reihe."""
    rows = list(
        candidates(source).filter(station__external_id__in=external_ids).select_related("station")
    )
    with runs.record_run(source, ImportRun.Job.HISTORY, window_end=clock()) as run:
        missing = set(external_ids) - {row.station.external_id for row in rows}
        for external_id in sorted(missing):
            run.error(external_id, "Keine importierbare W-Zeitreihe bekannt.")
        _process(rows, adapter, run=run, clock=clock, hours=hours)
    return run.run
