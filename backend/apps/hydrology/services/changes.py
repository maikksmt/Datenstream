"""24-Stunden-Änderung mit dokumentierter Toleranz; ohne Basis gibt es keinen Wert."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db import connection

from ..models import TimeSeries

# Nur für die Sortierung verschiedener Einheiten; angezeigt wird die Originaleinheit.
CENTIMETRES = {"cm": Decimal(1), "m": Decimal(100), "m+NN": Decimal(100), "m+PNP": Decimal(100)}

_SQL = """
SELECT t.id, base.measured_at, base.value
FROM hydrology_timeseries t
CROSS JOIN LATERAL (
    SELECT t.latest_observed_at - interval '24 hours' AS target,
           make_interval(mins => CASE WHEN t.equidistance_minutes IS NULL THEN 30
                                      ELSE LEAST(2 * t.equidistance_minutes, 60) END) AS tolerance
) AS w
JOIN LATERAL (
    SELECT m.measured_at, m.value
    FROM hydrology_measurement m
    WHERE m.time_series_id = t.id
      AND m.measured_at BETWEEN w.target - w.tolerance AND w.target + w.tolerance
    ORDER BY abs(extract(epoch FROM m.measured_at - w.target)), m.measured_at
    LIMIT 1
) AS base ON true
WHERE t.id = ANY(%s)
"""


@dataclass(frozen=True, slots=True)
class Change:
    difference: Decimal
    unit: str
    centimetres: Decimal | None
    from_value: Decimal
    from_measured_at: datetime
    to_measured_at: datetime

    @property
    def span_seconds(self) -> int:
        return int((self.to_measured_at - self.from_measured_at).total_seconds())


def changes_24h(series: Iterable[TimeSeries]) -> dict:
    """Änderungen für frische Reihen; fehlende Schlüssel bedeuten: keine geeignete Basis."""
    fresh = {s.id: s for s in series if s.freshness == "fresh" and not s.unit_conflict}
    if not fresh:
        return {}
    with connection.cursor() as cursor:
        cursor.execute(_SQL, [list(fresh)])
        rows = cursor.fetchall()
    result = {}
    for series_id, measured_at, value in rows:
        item = fresh[series_id]
        difference = item.latest_value - value
        factor = CENTIMETRES.get(item.source_unit)
        result[series_id] = Change(
            difference=difference,
            unit=item.source_unit,
            centimetres=None if factor is None else difference * factor,
            from_value=value,
            from_measured_at=measured_at,
            to_measured_at=item.latest_observed_at,
        )
    return result
