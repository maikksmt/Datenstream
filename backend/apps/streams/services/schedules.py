"""Zeitplanung: lokale Uhrzeit in Europe/Berlin, gespeichert und verglichen in UTC."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone

from ..models import ScheduleOccurrence, StreamControl, StreamSchedule
from . import control

ZONE = ZoneInfo("Europe/Berlin")
# Später entdeckte Termine gelten als verpasst und werden nicht nachgeholt.
GRACE = timedelta(minutes=5)
LOOKBACK = timedelta(hours=24)
Occurrence = ScheduleOccurrence.State


def to_utc(day: date, clock) -> datetime:
    """Nicht existierende Zeiten rücken um die Lücke vor, doppelte meinen die erste."""
    local = datetime.combine(day, clock, tzinfo=ZONE)
    return local.replace(fold=0).astimezone(UTC)


def _days(schedule: StreamSchedule, first: date, last: date):
    if schedule.date:
        if first <= schedule.date <= last:
            yield schedule.date
        return
    day = first
    while day <= last:
        if day.weekday() in schedule.weekdays:
            yield day
        day += timedelta(days=1)


def between(schedule: StreamSchedule, start: datetime, end: datetime) -> list[datetime]:
    """Termine im halboffenen Zeitraum (start, end]."""
    first, last = start.astimezone(ZONE).date(), end.astimezone(ZONE).date()
    moments = (to_utc(day, schedule.start_time) for day in _days(schedule, first, last))
    return [moment for moment in moments if start < moment <= end]


def upcoming(schedule: StreamSchedule, *, limit: int = 3, now=None) -> list[datetime]:
    now = now or timezone.now()
    horizon = timedelta(days=370 * 3 if schedule.date else 8 * limit)
    return between(schedule, now, now + horizon)[:limit]


def _decide(schedule, starts_at, state, detail="", run=None) -> bool:
    """Legt den Termin genau einmal fest; False, wenn er bereits entschieden ist."""
    try:
        with transaction.atomic():
            ScheduleOccurrence.objects.create(
                schedule=schedule, starts_at=starts_at, state=state, detail=detail[:300], run=run
            )
        return True
    except IntegrityError:
        return False


def run_due(now=None) -> int:
    """Startet fällige freigegebene Termine. Läuft auch nach Neustarts gefahrlos erneut."""
    now = now or timezone.now()
    paused = StreamControl.load().schedules_paused
    started = 0
    rows = StreamSchedule.objects.filter(
        enabled=True, profile__archived_at__isnull=True
    ).select_related("profile")
    for schedule in rows:
        # Vor der Freigabe liegende Termine wurden nie genehmigt.
        since = max(now - LOOKBACK, schedule.approved_at)
        for starts_at in between(schedule, since, now):
            if ScheduleOccurrence.objects.filter(schedule=schedule, starts_at=starts_at).exists():
                continue
            if now - starts_at > GRACE:
                _decide(schedule, starts_at, Occurrence.MISSED, "Nicht rechtzeitig ausgeführt.")
            elif paused:
                _decide(schedule, starts_at, Occurrence.SKIPPED, "Zeitpläne sind angehalten.")
            elif _decide(schedule, starts_at, Occurrence.STARTED):
                started += _start(schedule, starts_at)
    return started


def _start(schedule: StreamSchedule, starts_at: datetime) -> int:
    occurrence = ScheduleOccurrence.objects.get(schedule=schedule, starts_at=starts_at)
    try:
        if control.configuration.active_run(schedule.profile):
            raise control.ControlError("Es lief bereits eine Sitzung dieses Profils.")
        operation = control.start(
            schedule.profile_id,
            schedule.kind,
            user=schedule.approved_by,
            key=f"schedule:{schedule.pk}:{starts_at:%Y%m%dT%H%MZ}",
            trigger="schedule",
            ends_at=starts_at + timedelta(minutes=schedule.duration_minutes),
        )
    except control.ControlError as exc:
        occurrence.state, occurrence.detail = Occurrence.SKIPPED, str(exc)[:300]
        occurrence.save(update_fields=["state", "detail"])
        return 0
    occurrence.run = operation.run
    occurrence.save(update_fields=["run"])
    return 1
