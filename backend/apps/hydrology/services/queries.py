"""Lesezugriffe auf Messreihen."""

import math
from datetime import datetime, timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Exists, Max, OuterRef

from ..models import CondensedDay, DailyAggregate, HourlyAggregate, Measurement, TimeSeries

_BUCKETS = """
SELECT b.start,
       min(m.value), max(m.value), avg(m.value),
       (array_agg(m.value ORDER BY m.measured_at))[1],
       (array_agg(m.value ORDER BY m.measured_at DESC))[1],
       count(*),
       -- Randgruppen nur so weit zählen, wie das abgefragte Fenster reicht.
       extract(epoch FROM least(b.finish, %(end)s) - greatest(b.start, %(start)s)) / 60
FROM hydrology_measurement m
CROSS JOIN LATERAL (
    SELECT date_trunc(%(unit)s, m.measured_at, %(zone)s) AS start,
           -- Kalendertage können 23 oder 25 Stunden haben.
           CASE WHEN %(unit)s = 'day'
                THEN ((date_trunc('day', m.measured_at, %(zone)s) AT TIME ZONE %(zone)s)
                      + interval '1 day') AT TIME ZONE %(zone)s
                ELSE date_trunc('hour', m.measured_at, %(zone)s) + interval '1 hour' END AS finish
) AS b
WHERE m.time_series_id = %(series)s AND m.measured_at >= %(start)s AND m.measured_at <= %(end)s
  -- Gelöschte Tage kommen vollständig aus den gespeicherten Aggregaten.
  AND NOT EXISTS (SELECT 1 FROM hydrology_condensedday c
                  WHERE c.deletion_started_at IS NOT NULL
                    AND m.measured_at >= c.start AND m.measured_at < c."end")
GROUP BY b.start, b.finish
ORDER BY b.start
"""


def measurements_between(series: TimeSeries, start: datetime, end: datetime):
    return Measurement.objects.filter(
        time_series=series, measured_at__gte=start, measured_at__lte=end
    )


def expected_count(series: TimeSeries, start: datetime, end: datetime) -> int | None:
    if not series.equidistance_minutes:
        return None
    return int((end - start).total_seconds() // (series.equidistance_minutes * 60))


def buckets(series: TimeSeries, start: datetime, end: datetime, resolution: str) -> list[dict]:
    """Stunden- oder Kalendertagesgruppen; leere Gruppen fehlen, statt 0 zu melden."""
    with connection.cursor() as cursor:
        cursor.execute(
            _BUCKETS,
            {
                "unit": resolution,
                "zone": settings.TIME_ZONE,
                "series": series.id,
                "start": start,
                "end": end,
            },
        )
        rows = cursor.fetchall()
    interval = series.equidistance_minutes
    return [
        {
            "start": row[0],
            "min": row[1],
            "max": row[2],
            "mean": row[3],
            "first": row[4],
            "last": row[5],
            "count": row[6],
            "expected": max(math.ceil(row[7] / interval), row[6]) if interval else None,
            "condensed": False,
        }
        for row in rows
    ]


def condensed_before(start: datetime, end: datetime) -> datetime | None:
    """Ende des jüngsten bewusst verdichteten Tages im Zeitraum. Keine Quellenlücke."""
    return CondensedDay.objects.filter(
        deletion_started_at__isnull=False, start__lt=end, end__gt=start
    ).aggregate(end=Max("end"))["end"]


def _stored(series: TimeSeries, start: datetime, end: datetime, resolution: str) -> list[dict]:
    """Aggregate gelöschter Tage; nur Gruppen, die ganz im Zeitraum liegen."""
    days = CondensedDay.objects.filter(
        deletion_started_at__isnull=False, start__lt=end, end__gt=start
    )
    if resolution == "day":
        rows = DailyAggregate.objects.filter(
            time_series=series, day__in=days.values("day"), start__gte=start, end__lte=end
        )
    else:
        covered = days.filter(start__lte=OuterRef("start"), end__gt=OuterRef("start"))
        rows = HourlyAggregate.objects.filter(
            Exists(covered),
            time_series=series,
            start__gte=start,
            start__lte=end - timedelta(hours=1),
        )
    return [
        {
            "start": row.start,
            "min": row.minimum,
            "max": row.maximum,
            "mean": row.total / row.count,
            "first": row.first_value,
            "last": row.last_value,
            "count": row.count,
            "expected": None if row.expected is None else max(row.expected, row.count),
            "condensed": True,
        }
        for row in rows.order_by("start")
    ]


def buckets_with_condensed(
    series: TimeSeries, start: datetime, end: datetime, resolution: str
) -> list[dict]:
    """Verdichtete ältere und frisch berechnete jüngere Gruppen in einer Reihe."""
    rows = _stored(series, start, end, resolution) + buckets(series, start, end, resolution)
    return sorted(rows, key=lambda row: row["start"])
