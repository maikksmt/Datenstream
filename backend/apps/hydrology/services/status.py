"""Reduzierter Importzustand für Dashboard, Status-API und Überwachung."""

from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Count, F, Max, Q

from apps.datasources.models import DataSource, ImportRun

from ..models import TimeSeries
from .sources import WATER_LEVEL, visible_source_slug

OK = (ImportRun.Status.SUCCEEDED, ImportRun.Status.PARTIAL)
DAY = timedelta(hours=24)
HISTORY_CURRENT_FOR = timedelta(hours=6)


def source_info() -> dict | None:
    return (
        DataSource.objects.filter(slug=visible_source_slug())
        .values("name", "attribution", "documentation_url", "license_name", "license_url")
        .first()
    )


def _job_state(success_at, last_status, interval: int, now: datetime) -> str:
    if success_at is None:
        return "failing" if last_status == ImportRun.Status.FAILED else "never"
    if last_status == ImportRun.Status.FAILED:
        return "failing"
    if now - success_at > timedelta(seconds=max(3 * interval, 900)):
        return "delayed"
    return "ok"


def job_states(now: datetime) -> dict:
    config = settings.PEGELONLINE
    intervals = {
        "catalog": config["METADATA_INTERVAL"],
        "current": config["CURRENT_INTERVAL"],
        "history": config["RECONCILE_INTERVAL"],
    }
    runs = ImportRun.objects.filter(source__slug=visible_source_slug())
    successes = dict(runs.filter(status__in=OK).values_list("job").annotate(at=Max("finished_at")))
    finished = runs.exclude(status=ImportRun.Status.RUNNING)
    latest = dict(
        finished.order_by("job", "-started_at", "-id").distinct("job").values_list("job", "status")
    )
    return {
        job: {
            "state": _job_state(successes.get(job), latest.get(job), interval, now),
            "last_success_at": successes.get(job),
        }
        for job, interval in intervals.items()
    }


def history_coverage(now: datetime) -> dict:
    """Reihen mit mindestens 24 h aktuell abgeglichenem Zeitraum (keine Lückenfreiheit)."""
    row = TimeSeries.objects.filter(
        station__source__slug=visible_source_slug(),
        station__active=True,
        source_code=WATER_LEVEL,
        unit_conflict="",
    ).aggregate(
        expected=Count("id"),
        ready=Count(
            "id",
            filter=Q(
                history_reconciled_from__lte=F("history_reconciled_until") - DAY,
                history_reconciled_until__gte=now - HISTORY_CURRENT_FOR,
            ),
        ),
    )
    # Einzelne dauerhaft fehlerhafte Reihen sollen den Aufbauhinweis nicht ewig halten.
    complete = row["expected"] > 0 and row["ready"] >= 0.95 * row["expected"]
    return {**row, "complete": complete}


def system_state(jobs: dict, coverage: dict) -> str:
    if coverage["expected"] == 0 or jobs["current"]["state"] == "never":
        return "initial"
    if jobs["current"]["state"] != "ok":
        return "degraded"
    if coverage["complete"]:
        return "ok"
    return "degraded" if jobs["history"]["state"] in {"failing", "delayed"} else "building"
