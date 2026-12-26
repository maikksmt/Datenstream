"""Fristen berechnen, simulieren, freigeben und anwenden."""

import logging
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.control.models import AuditEvent, MetricSample
from apps.datasources.models import ImportRun
from apps.datasources.services import locks
from apps.hydrology.models import CondensedDay, DailyAggregate, HistoryGap, HourlyAggregate
from apps.hydrology.services import condense
from apps.streams.models import StreamEvent

from ..models import RetentionPolicy, RetentionRun

logger = logging.getLogger(__name__)
LOCK, LOCK_TTL = "retention", timedelta(minutes=15)
TIME_BUDGET = 600.0
DRY_RUN_VALID = timedelta(hours=24)
RUN_HOUR = 3
ZONE = ZoneInfo("Europe/Berlin")
Kind, State = RetentionRun.Kind, RetentionRun.State


class PolicyError(Exception):
    """Abgelehnte Änderung; der Text ist für die Oberfläche bestimmt."""


def _cutoffs(values: dict, now: datetime) -> dict:
    return {name: now - timedelta(days=values[name]) for name in RetentionPolicy.FIELDS}


def _expired_imports(cutoff: datetime):
    """Alte Protokolle ohne den letzten Erfolg und den letzten Lauf je Auftrag."""
    keep = set()
    groups = ImportRun.objects.values("source", "job").order_by()
    keep.update(groups.annotate(pk_max=Max("pk")).values_list("pk_max", flat=True))
    good = groups.filter(status__in=(ImportRun.Status.SUCCEEDED, ImportRun.Status.PARTIAL))
    keep.update(good.annotate(pk_max=Max("pk")).values_list("pk_max", flat=True))
    return (
        ImportRun.objects.filter(started_at__lt=cutoff)
        .exclude(status=ImportRun.Status.RUNNING)
        .exclude(pk__in=keep)
    )


def _targets(cutoffs: dict) -> dict:
    """Zeilenweise löschbare Klassen. Messwerte haben einen eigenen, geprüften Ablauf."""
    # Stundenwerte sind erst entbehrlich, wenn ihr Tag samt Tageswert geprüft ist.
    open_day = CondensedDay.objects.filter(Q(dirty=True) | Q(verified_at__isnull=True))
    first_open = open_day.order_by("start").values_list("start", flat=True).first()
    hourly_limit = min(filter(None, (cutoffs["hourly_days"], first_open)))
    return {
        "hourly": HourlyAggregate.objects.filter(start__lt=hourly_limit),
        "daily": DailyAggregate.objects.filter(end__lt=cutoffs["daily_days"]),
        "gaps": HistoryGap.objects.filter(end__lt=cutoffs["daily_days"]),
        "imports": _expired_imports(cutoffs["import_days"]),
        "events": StreamEvent.objects.filter(at__lt=cutoffs["technical_days"]),
        "metrics": MetricSample.objects.filter(at__lt=cutoffs["technical_days"], daily=False),
        "audit": AuditEvent.objects.filter(at__lt=cutoffs["audit_days"]),
    }


LABELS = {
    "raw": "Messwerte in Originalauflösung",
    "hourly": "Stundenwerte",
    "daily": "Tageswerte",
    "gaps": "Hinweise auf alte Quellenlücken",
    "imports": "Importprotokolle",
    "events": "Technische Sitzungsprotokolle",
    "metrics": "Betriebsmesswerte (Tageswerte bleiben)",
    "audit": "Auditereignisse",
}


def _bytes_per_row(table: str) -> float | None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_total_relation_size(c.oid), c.reltuples FROM pg_class c"
            " WHERE c.oid = %s::regclass",
            [table],
        )
        size, rows = cursor.fetchone()
    return size / rows if rows and rows > 0 else None


def _raw_scope(cutoff: datetime) -> dict:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT count(*), min(m.measured_at), max(m.measured_at)
            FROM hydrology_measurement m JOIN hydrology_timeseries t ON t.id = m.time_series_id
            WHERE m.measured_at < %s AND m.measured_at IS DISTINCT FROM t.latest_observed_at
            """,
            [_day_floor(cutoff)],
        )
        count, oldest, newest = cursor.fetchone()
    return {"rows": count, "oldest": oldest, "newest": newest}


def _day_floor(cutoff: datetime) -> datetime:
    """Gelöscht werden nur ganze Kalendertage."""
    return condense.bounds(condense.local_day(cutoff))[0]


def scope(values: dict, now: datetime) -> dict:
    """Löschumfang ohne jede Änderung an den Daten."""
    cutoffs = _cutoffs(values, now)
    raw = _raw_scope(cutoffs["raw_days"])
    per_row = _bytes_per_row("hydrology_measurement")
    items = {
        "raw": {
            "label": LABELS["raw"],
            "rows": raw["rows"],
            "oldest": raw["oldest"].isoformat() if raw["oldest"] else None,
            "newest": raw["newest"].isoformat() if raw["newest"] else None,
            "estimated_bytes": None if per_row is None else int(per_row * raw["rows"]),
        }
    }
    for key, queryset in _targets(cutoffs).items():
        rows = queryset.count()
        size = _bytes_per_row(queryset.model._meta.db_table)
        items[key] = {
            "label": LABELS[key],
            "rows": rows,
            "oldest": None,
            "newest": None,
            "estimated_bytes": None if size is None else int(size * rows),
        }
    pending = condense.pending_days(now)
    return {
        "items": items,
        "total_rows": sum(item["rows"] for item in items.values()),
        "estimated_bytes": sum(item["estimated_bytes"] or 0 for item in items.values()),
        # Diese Tage würden vor der Löschung zuerst verdichtet und geprüft.
        "days_to_condense": len(pending),
    }


@contextmanager
def _run(kind: str, policy: RetentionPolicy, user, values=None):
    run = RetentionRun.objects.create(
        kind=kind,
        policy_version=policy.version,
        policy=values or policy.values(),
        started_at=timezone.now(),
        requested_by=user,
    )
    try:
        yield run
        if run.state == State.RUNNING:
            run.state = State.SUCCEEDED
    except Exception as exc:
        run.state, run.error = State.FAILED, type(exc).__name__
        raise
    finally:
        run.finished_at = timezone.now()
        run.save()


def dry_run(*, user, values: dict | None = None) -> RetentionRun:
    policy = RetentionPolicy.load()
    wanted = {**policy.values(), **(values or {})}
    _validated(wanted)
    now = timezone.now()
    with _run(Kind.DRY_RUN, policy, user, wanted) as run:
        run.report = scope(wanted, now)
        if wanted != policy.values():
            run.report["current_policy_rows"] = scope(policy.values(), now)["total_rows"]
    return run


def _validated(values: dict) -> RetentionPolicy:
    candidate = RetentionPolicy(id=1, **values)
    candidate.full_clean(validate_unique=False, validate_constraints=False)
    return candidate


@transaction.atomic
def update(values: dict, *, user, expected_version: int) -> tuple[RetentionPolicy, bool]:
    """Ändert Fristen. Jede Verkürzung nimmt eine bestehende Freigabe zurück."""
    RetentionPolicy.load()
    policy = RetentionPolicy.objects.select_for_update().get(id=1)
    if policy.version != expected_version:
        raise PolicyError("Die Richtlinie wurde inzwischen geändert. Bitte neu laden.")
    old = policy.values()
    wanted = {**old, **values}
    _validated(wanted)
    if wanted == old:
        return policy, False
    # Testvideos liegen außerhalb der Datenbank und unterliegen nicht der Freigabe.
    shortened = any(wanted[name] < old[name] for name in wanted if name != "artifact_days")
    for name, value in wanted.items():
        setattr(policy, name, value)
    policy.version += 1
    revoked = policy.active and shortened
    if revoked:
        policy.active, policy.activated_at, policy.activated_by = False, None, None
    policy.save()
    return policy, revoked


@transaction.atomic
def activate(*, user, dry_run_id: int) -> RetentionPolicy:
    """Freigabe nur auf Grundlage eines aktuellen Probelaufs mit genau diesen Fristen."""
    RetentionPolicy.load()
    policy = RetentionPolicy.objects.select_for_update().get(id=1)
    run = RetentionRun.objects.filter(
        pk=dry_run_id, kind=Kind.DRY_RUN, state=State.SUCCEEDED
    ).first()
    if run is None or run.policy != policy.values():
        raise PolicyError("Bitte zuerst einen Probelauf mit den gespeicherten Fristen ausführen.")
    if run.started_at < timezone.now() - DRY_RUN_VALID:
        raise PolicyError("Der Probelauf ist älter als 24 Stunden. Bitte erneut ausführen.")
    policy.active, policy.activated_at, policy.activated_by = True, timezone.now(), user
    policy.save(update_fields=["active", "activated_at", "activated_by"])
    return policy


def deactivate() -> RetentionPolicy:
    RetentionPolicy.load()
    RetentionPolicy.objects.filter(id=1).update(active=False, activated_at=None, activated_by=None)
    return RetentionPolicy.load()


def _delete_rows(queryset, proceed) -> tuple[int, bool]:
    """Kleine Schritte ohne Kaskaden: Die Modelle dieser Klassen haben keine Abhängigen."""
    model, total = queryset.model, 0
    while True:
        if not proceed():
            return total, False
        ids = list(queryset.order_by("pk").values_list("pk", flat=True)[: condense.BATCH])
        if not ids:
            return total, True
        with transaction.atomic():
            if model is ImportRun:
                # Korrekturen behalten ihren Inhalt; nur der Verweis entfällt.
                from apps.hydrology.models import MeasurementRevision

                MeasurementRevision.objects.filter(import_run__in=ids).update(import_run=None)
            total += model.objects.filter(pk__in=ids)._raw_delete(model.objects.db)


def execute(*, user=None, time_budget: float = TIME_BUDGET, now=None) -> RetentionRun:
    """Verdichtet immer; löscht nur bei freigegebener Richtlinie. Setzt Abbrüche fort."""
    now = now or timezone.now()
    policy = RetentionPolicy.load()
    kind = Kind.EXECUTE if policy.active else Kind.CONDENSE
    deadline = time.monotonic() + time_budget
    with locks.job_lock(LOCK, LOCK_TTL) as renew:
        # Mit gehaltener Sperre kann kein anderer Lauf mehr aktiv sein.
        RetentionRun.objects.filter(state=State.RUNNING).exclude(kind=Kind.DRY_RUN).update(
            state=State.FAILED, error="Unterbrochen", finished_at=now
        )

        def proceed() -> bool:
            return time.monotonic() < deadline and renew()

        def still_active() -> bool:
            # Eine zurückgenommene Freigabe oder geänderte Frist wirkt auch mitten im Lauf.
            return (
                proceed()
                and RetentionPolicy.objects.filter(
                    id=1, active=True, version=policy.version
                ).exists()
            )

        with _run(kind, policy, user) as run:
            run.report = {"condensed": condense.condense(now, proceed=proceed)}
            complete = run.report["condensed"]["remaining"] == 0
            failed = bool(run.report["condensed"]["failed"])
            if policy.active:
                cutoffs = _cutoffs(run.policy, now)
                raw = condense.delete_raw(_day_floor(cutoffs["raw_days"]), proceed=still_active)
                deleted = {"raw": raw["measurements"], "revisions": raw["revisions"]}
                complete &= raw["complete"]
                failed |= bool(raw["failed"])
                for key, queryset in _targets(cutoffs).items():
                    deleted[key], done = _delete_rows(queryset, still_active)
                    complete &= done
                run.report["deleted"] = deleted
                run.report["blocked_days"] = [
                    day.isoformat() for day in condense.blocked_days(cutoffs["raw_days"])
                ][:50]
            if failed or not complete:
                run.state = State.PARTIAL
                run.error = (
                    "Mindestens ein Tag ließ sich nicht prüfen; seine Messwerte bleiben erhalten."
                    if failed
                    else "Zeitbudget erreicht, wird fortgesetzt."
                )
    return run


def next_run(now: datetime) -> datetime:
    local = now.astimezone(ZONE)
    candidate = local.replace(hour=RUN_HOUR, minute=20, second=0, microsecond=0)
    if candidate <= local:
        candidate = (candidate + timedelta(days=1)).replace(hour=RUN_HOUR, minute=20)
    return candidate


def due(now: datetime) -> bool:
    """Täglich ab 3:20 Uhr; unvollständige Läufe werden bis zu sechsmal täglich fortgesetzt."""
    local = now.astimezone(ZONE)
    today = local.replace(hour=RUN_HOUR, minute=20, second=0, microsecond=0)
    if local < today:
        return False
    runs = RetentionRun.objects.exclude(kind=Kind.DRY_RUN).filter(started_at__gte=today)
    last = runs.first()
    if last is None:
        return True
    if last.state == State.RUNNING:
        return not locks.is_held(LOCK)
    unfinished = last.state in (State.PARTIAL, State.FAILED)
    return unfinished and runs.count() < 6 and last.finished_at < now - timedelta(minutes=10)
