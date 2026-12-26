"""Verdichtung von Messwerten zu Stunden- und Tageswerten.

Ein Kalendertag (Europe/Berlin) ist die Arbeitseinheit. Er gilt erst als verdichtet,
wenn die Aggregate je Reihe in Anzahl, Summe, Minimum und Maximum mit den Messwerten
übereinstimmen. Erst danach dürfen seine Messwerte gelöscht werden.
"""

import logging
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from ..models import CondensedDay

logger = logging.getLogger(__name__)
ZONE = ZoneInfo("Europe/Berlin")
BATCH = 5000

_DAYS_WITH_RAW = """
SELECT DISTINCT (measured_at AT TIME ZONE 'Europe/Berlin')::date
FROM hydrology_measurement WHERE measured_at < %s
"""

_HOURLY = """
INSERT INTO hydrology_hourlyaggregate
    (time_series_id, start, count, expected, total, minimum, maximum,
     first_at, first_value, last_at, last_value, corrections)
SELECT t.id, h.start, h.count, ceil(60.0 / NULLIF(t.equidistance_minutes, 0))::int, h.total,
       h.minimum, h.maximum, h.first_at, h.first_value, h.last_at, h.last_value, h.corrections
FROM hydrology_timeseries t
CROSS JOIN LATERAL (
    SELECT date_trunc('hour', m.measured_at, 'UTC') AS start, count(*) AS count,
           sum(m.value) AS total, min(m.value) AS minimum, max(m.value) AS maximum,
           min(m.measured_at) AS first_at,
           (array_agg(m.value ORDER BY m.measured_at))[1] AS first_value,
           max(m.measured_at) AS last_at,
           (array_agg(m.value ORDER BY m.measured_at DESC))[1] AS last_value,
           sum((SELECT count(*) FROM hydrology_measurementrevision r
                WHERE r.measurement_id = m.id)) AS corrections
    FROM hydrology_measurement m
    WHERE m.time_series_id = t.id AND m.measured_at >= %(start)s AND m.measured_at < %(end)s
    GROUP BY 1
) AS h
"""

_DAILY = """
INSERT INTO hydrology_dailyaggregate
    (time_series_id, day, start, "end", hours, count, expected, total, minimum, maximum,
     first_at, first_value, last_at, last_value, corrections)
SELECT h.time_series_id, %(day)s, %(start)s, %(end)s, count(*), sum(h.count),
       -- Bezugsgröße ist der ganze Tag, nicht nur die Stunden mit Messung.
       CASE WHEN t.equidistance_minutes > 0
            THEN ceil(extract(epoch FROM %(end)s::timestamptz - %(start)s::timestamptz)
                      / 60 / t.equidistance_minutes)::int END,
       sum(h.total), min(h.minimum), max(h.maximum),
       min(h.first_at), (array_agg(h.first_value ORDER BY h.start))[1],
       max(h.last_at), (array_agg(h.last_value ORDER BY h.start DESC))[1], sum(h.corrections)
FROM hydrology_hourlyaggregate h JOIN hydrology_timeseries t ON t.id = h.time_series_id
WHERE h.start >= %(start)s AND h.start < %(end)s
GROUP BY h.time_series_id, t.equidistance_minutes
"""

# Abweichungen je Reihe zwischen Messwerten, Stunden- und Tageswerten.
_MISMATCH = """
WITH raw AS (
    SELECT t.id, r.*
    FROM hydrology_timeseries t
    CROSS JOIN LATERAL (
        SELECT count(*) AS n, sum(value) AS s, min(value) AS lo, max(value) AS hi
        FROM hydrology_measurement m
        WHERE m.time_series_id = t.id AND m.measured_at >= %(start)s AND m.measured_at < %(end)s
    ) AS r
    WHERE r.n > 0
), hourly AS (
    SELECT time_series_id AS id, sum(count) AS n, sum(total) AS s,
           min(minimum) AS lo, max(maximum) AS hi
    FROM hydrology_hourlyaggregate WHERE start >= %(start)s AND start < %(end)s GROUP BY 1
), daily AS (
    SELECT time_series_id AS id, count AS n, total AS s, minimum AS lo, maximum AS hi
    FROM hydrology_dailyaggregate WHERE day = %(day)s
)
SELECT coalesce(sum(raw.n), 0),
       count(*) FILTER (WHERE (raw.n, raw.s, raw.lo, raw.hi)
                              IS DISTINCT FROM (hourly.n, hourly.s, hourly.lo, hourly.hi)
                           OR (raw.n, raw.s, raw.lo, raw.hi)
                              IS DISTINCT FROM (daily.n, daily.s, daily.lo, daily.hi))
FROM raw FULL JOIN hourly USING (id) FULL JOIN daily USING (id)
"""

# Der neueste Wert jeder Reihe bleibt: Er ist der aktuelle Zustand stillgelegter Pegel.
_DELETABLE = """
SELECT m.id FROM hydrology_timeseries t
CROSS JOIN LATERAL (
    SELECT id, measured_at FROM hydrology_measurement
    WHERE time_series_id = t.id AND measured_at >= %(start)s AND measured_at < %(end)s
) AS m
WHERE m.measured_at IS DISTINCT FROM t.latest_observed_at
LIMIT %(limit)s
"""


class VerificationFailed(Exception):
    """Aggregate stimmen nicht mit den Messwerten überein."""


def bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, datetime.min.time(), tzinfo=ZONE)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=ZONE)
    return start.astimezone(UTC), end.astimezone(UTC)


def local_day(moment: datetime) -> date:
    return moment.astimezone(ZONE).date()


def settled_before(now: datetime) -> datetime:
    """Jüngere Tage ändern sich durch den überlappenden Historienabgleich noch regelmäßig."""
    return now - timedelta(hours=settings.PEGELONLINE["OVERLAP_HOURS"] + 24)


def _params(day: CondensedDay) -> dict:
    return {"day": day.day, "start": day.start, "end": day.end}


def _verify(cursor, params: dict) -> int:
    cursor.execute(_MISMATCH, params)
    raw_count, mismatches = cursor.fetchone()
    if mismatches:
        raise VerificationFailed(f"{mismatches} Reihen stimmen nicht mit den Messwerten überein.")
    return int(raw_count)  # sum() über bigint liefert numeric


def pending_days(now: datetime) -> list[date]:
    limit = settled_before(now)
    with connection.cursor() as cursor:
        cursor.execute(_DAYS_WITH_RAW, [limit])
        with_raw = {row[0] for row in cursor.fetchall()}
    done = set(
        CondensedDay.objects.exclude(dirty=True, deletion_started_at__isnull=True).values_list(
            "day", flat=True
        )
    )
    return sorted(day for day in with_raw - done if bounds(day)[1] <= limit)


def condense_day(day: date) -> int:
    """Berechnet einen Tag vollständig neu. Alles oder nichts."""
    start, end = bounds(day)
    # Eigene Transaktion: Gleichzeitige Importe sehen die Zeile und können sie markieren.
    CondensedDay.objects.get_or_create(day=day, defaults={"start": start, "end": end})
    with transaction.atomic(), connection.cursor() as cursor:
        row = CondensedDay.objects.select_for_update().get(day=day)
        if row.deletion_started_at:
            return row.raw_count
        params = _params(row)
        cursor.execute(
            "DELETE FROM hydrology_hourlyaggregate WHERE start >= %(start)s AND start < %(end)s",
            params,
        )
        cursor.execute("DELETE FROM hydrology_dailyaggregate WHERE day = %(day)s", params)
        cursor.execute(_HOURLY, params)
        cursor.execute(_DAILY, params)
        row.raw_count = _verify(cursor, params)
        row.dirty, row.verified_at, row.error = False, timezone.now(), ""
        row.save()
    return row.raw_count


def condense(now: datetime, *, proceed: Callable[[], bool] = lambda: True) -> dict:
    """Verdichtet alle offenen Tage. Ein fehlerhafter Tag blockiert nur sich selbst."""
    result = {"days": 0, "measurements": 0, "failed": [], "remaining": 0}
    days = pending_days(now)
    for index, day in enumerate(days):
        if not proceed():
            result["remaining"] = len(days) - index
            break
        try:
            result["measurements"] += condense_day(day)
            result["days"] += 1
        except (VerificationFailed, DatabaseError) as exc:
            text = str(exc) if isinstance(exc, VerificationFailed) else type(exc).__name__
            logger.error("Verdichtung %s fehlgeschlagen: %s", day, text)
            CondensedDay.objects.filter(day=day).update(error=text[:300], dirty=True)
            result["failed"].append({"day": day.isoformat(), "error": text[:300]})
    return result


def note_changes(moments: Iterable[datetime]) -> set[date]:
    """Meldet geänderte Messzeiten; liefert Tage, deren Messwerte bereits gelöscht werden.

    Aufruf in der Importtransaktion. Betroffene Tage werden neu verdichtet, solange ihre
    Rohwerte vollständig sind. Für gelöschte Tage darf nichts mehr gespeichert werden.
    """
    days = {local_day(moment) for moment in moments}
    # Erst sperren, dann entscheiden: Sonst beginnt eine Löschung zwischen Prüfung und Import.
    rows = list(
        CondensedDay.objects.select_for_update()
        .filter(day__in=days)
        .order_by("day")
        .values_list("day", "deletion_started_at", "dirty")
    )
    CondensedDay.objects.filter(
        day__in=[day for day, deleting, dirty in rows if not deleting and not dirty]
    ).update(dirty=True)
    return {day for day, deleting, _ in rows if deleting}


def deletable_days(cutoff: datetime):
    return CondensedDay.objects.filter(
        end__lte=cutoff, dirty=False, verified_at__isnull=False, raw_deleted_at__isnull=True
    ).order_by("day")


def blocked_days(cutoff: datetime) -> list[date]:
    """Tage jenseits der Frist, die mangels geprüfter Verdichtung erhalten bleiben."""
    return [day for day in pending_days(timezone.now()) if bounds(day)[1] <= cutoff]


def _begin_deletion(day: date) -> CondensedDay | None:
    with transaction.atomic(), connection.cursor() as cursor:
        row = CondensedDay.objects.select_for_update().get(day=day)
        if row.dirty or row.verified_at is None:
            return None
        if row.deletion_started_at is None:
            # Letzte Prüfung unmittelbar vor der ersten Löschung.
            _verify(cursor, _params(row))
            row.deletion_started_at = timezone.now()
            row.save(update_fields=["deletion_started_at"])
    return row


def delete_raw(cutoff: datetime, *, proceed: Callable[[], bool] = lambda: True) -> dict:
    """Löscht Messwerte verdichteter Tage in kleinen Schritten; jederzeit fortsetzbar.

    Korrekturrevisionen gehören zum Messwert und werden ausdrücklich mit ihm gelöscht. Ihre
    Anzahl bleibt in den Aggregaten erhalten.
    """
    result = {"measurements": 0, "revisions": 0, "days": 0, "failed": [], "complete": True}
    for day in list(deletable_days(cutoff).values_list("day", flat=True)):
        if not proceed():
            result["complete"] = False
            break
        try:
            row = _begin_deletion(day)
        except VerificationFailed as exc:
            CondensedDay.objects.filter(day=day).update(dirty=True, error=str(exc)[:300])
            result["failed"].append({"day": day.isoformat(), "error": str(exc)})
            continue
        if row is None:
            continue
        while True:
            if not proceed():
                result["complete"] = False
                return result
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute(_DELETABLE, {**_params(row), "limit": BATCH})
                ids = [item[0] for item in cursor.fetchall()]
                cursor.execute(
                    "DELETE FROM hydrology_measurementrevision WHERE measurement_id = ANY(%s)",
                    [ids],
                )
                result["revisions"] += cursor.rowcount
                cursor.execute("DELETE FROM hydrology_measurement WHERE id = ANY(%s)", [ids])
                result["measurements"] += cursor.rowcount
            if len(ids) < BATCH:
                break
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT EXISTS (SELECT 1 FROM hydrology_timeseries t WHERE EXISTS ("
                "SELECT 1 FROM hydrology_measurement m WHERE m.time_series_id = t.id"
                " AND m.measured_at >= %(start)s AND m.measured_at < %(end)s))",
                _params(row),
            )
            # Geschützte letzte Werte: Der Tag bleibt für spätere Läufe vorgemerkt.
            if not cursor.fetchone()[0]:
                row.raw_deleted_at = timezone.now()
                row.save(update_fields=["raw_deleted_at"])
        result["days"] += 1
    return result
