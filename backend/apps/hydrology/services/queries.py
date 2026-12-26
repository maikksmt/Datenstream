"""Lesezugriffe auf Messreihen."""

import math
from datetime import datetime

from django.conf import settings
from django.db import connection

from ..models import Measurement, TimeSeries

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
        }
        for row in rows
    ]
