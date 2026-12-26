"""Gemeinsamer Einstieg für Celery-Aufgaben und Management-Commands."""

from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from apps.datasources.adapters.pegelonline.client import PegelonlineAdapter
from apps.datasources.models import DataSource, Heartbeat, ImportRun
from apps.datasources.services.throttle import DatabaseGate

from . import catalog, current, history
from .sources import ImportsDisabled, job_is_running, live_source

RETRY_DELAY = timedelta(minutes=10)
HISTORY_TIME_BUDGET = 600.0


def open_adapter(source: DataSource) -> PegelonlineAdapter:
    return PegelonlineAdapter(settings.PEGELONLINE, DatabaseGate(source, settings.PEGELONLINE))


def sync_catalog() -> ImportRun:
    source = live_source()
    with open_adapter(source) as adapter:
        return catalog.sync_catalog(source, adapter, now=timezone.now())


def fetch_current() -> ImportRun:
    source = live_source()
    with open_adapter(source) as adapter:
        return current.fetch_current(source, adapter, now=timezone.now())


def reconcile(*, limit=None, max_seconds=None, hours=None, only_due=True) -> ImportRun:
    source = live_source()
    with open_adapter(source) as adapter:
        return history.run_history(
            source,
            adapter,
            clock=timezone.now,
            limit=limit,
            max_seconds=max_seconds,
            hours=hours,
            only_due=only_due,
        )


def reconcile_stations(external_ids: list[str], *, hours=None) -> ImportRun:
    source = live_source()
    with open_adapter(source) as adapter:
        return history.run_history_for_stations(
            source, adapter, external_ids, clock=timezone.now, hours=hours
        )


def due_jobs(now: datetime) -> list[str]:
    """Fälligkeit aus dem Datenbankzustand; übersteht Neustarts von Beat und Broker."""
    Heartbeat.objects.update_or_create(name="worker", defaults={"beat_at": now})
    try:
        source = live_source()
    except ImportsDisabled:
        return []
    config = settings.PEGELONLINE
    ok = (ImportRun.Status.SUCCEEDED, ImportRun.Status.PARTIAL)
    runs = ImportRun.objects.filter(source=source)

    def last(job, **filters):
        return runs.filter(job=job, **filters).values_list("started_at", flat=True).first()

    jobs = []
    # Kleiner Abzug, damit ein 60-Sekunden-Takt nicht jeweils einen Takt zu spät kommt.
    slack = timedelta(seconds=30)
    catalog_ok = last(ImportRun.Job.CATALOG, status__in=ok)
    catalog_try = last(ImportRun.Job.CATALOG)
    if (
        (catalog_ok is None or catalog_ok <= now - timedelta(seconds=config["METADATA_INTERVAL"]))
        and (catalog_try is None or catalog_try <= now - RETRY_DELAY)
        and not job_is_running("catalog")
    ):
        jobs.append("catalog")
    if catalog_ok is None:
        return jobs  # Ohne Katalog lassen sich Messwerte keiner Reihe zuordnen.

    current_try = last(ImportRun.Job.CURRENT)
    if (
        current_try is None
        or current_try <= now - timedelta(seconds=config["CURRENT_INTERVAL"]) + slack
    ) and not job_is_running("current"):
        jobs.append("current")
    failed = runs.filter(job=ImportRun.Job.HISTORY, status=ImportRun.Status.FAILED)
    history_failed = failed.values_list("started_at", flat=True).first()
    paused = (
        history_failed is not None
        and history_failed == last(ImportRun.Job.HISTORY)
        and history_failed > now - RETRY_DELAY
    )
    if not paused and not job_is_running("history") and history.due_series(source, now).exists():
        jobs.append("history")
    return jobs
