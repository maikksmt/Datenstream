"""Eigene Bewertung von Aktualität, Datenqualität und Referenzlage.

Die drei Dimensionen bleiben getrennt. Keine davon ist eine amtliche Warnstufe.
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import (
    Case,
    CharField,
    DateTimeField,
    ExpressionWrapper,
    F,
    Q,
    QuerySet,
    Value,
    When,
)
from django.db.models.fields import DurationField
from django.db.models.functions import Greatest

from ..models import TimeSeries
from .sources import WATER_LEVEL, visible_source_slug

FRESHNESS = ("fresh", "stale", "unknown")
QUALITIES = ("unverified", "disturbed", "missing", "unit_conflict")
REFERENCE_STATES = ("low", "normal", "high", "unknown")
MINUTE = Value(timedelta(minutes=1), output_field=DurationField())
# Zwischen zwei Sammelabrufen kann die Historie einen etwas neueren Wert liefern.
STATE_TOLERANCE = timedelta(minutes=30)


def with_freshness(queryset: QuerySet[TimeSeries], now: datetime) -> QuerySet[TimeSeries]:
    """max(3 * Messintervall, 30 min), ohne Intervall der konfigurierte Ersatzwert."""
    limit = Case(
        When(equidistance_minutes__isnull=True, then=Value(settings.FRESHNESS_MINUTES_FALLBACK)),
        default=Greatest(F("equidistance_minutes") * 3, Value(30)),
    )
    oldest_fresh = ExpressionWrapper(
        Value(now, output_field=DateTimeField()) - limit * MINUTE, output_field=DateTimeField()
    )
    return queryset.annotate(
        freshness=Case(
            When(latest_observed_at__isnull=True, then=Value("unknown")),
            When(latest_observed_at__gte=oldest_fresh, then=Value("fresh")),
            default=Value("stale"),
            output_field=CharField(),
        )
    )


def fresh_until(series: TimeSeries) -> datetime | None:
    """Dieselbe Grenze als Zeitpunkt, damit Clients auch ohne neue Antwort altern lassen."""
    if series.latest_observed_at is None:
        return None
    interval = series.equidistance_minutes
    minutes = settings.FRESHNESS_MINUTES_FALLBACK if interval is None else max(3 * interval, 30)
    return series.latest_observed_at + timedelta(minutes=minutes)


def with_reference_state(queryset: QuerySet[TimeSeries]) -> QuerySet[TimeSeries]:
    """Quellstatus MNW/MHW, sofern er zum neuesten Wert gehört; sonst unbekannt."""
    belongs = Q(source_state_at__gte=F("latest_observed_at") - Value(STATE_TOLERANCE))
    return queryset.annotate(
        reference_state=Case(
            When(
                belongs & Q(unit_conflict="", state_mnw_mhw__in=("low", "normal", "high")),
                then=F("state_mnw_mhw"),
            ),
            default=Value("unknown"),
            output_field=CharField(),
        )
    )


def water_level_series(now: datetime) -> QuerySet[TimeSeries]:
    """Alle im aktuellen Datenmodus sichtbaren Wasserstandsreihen mit Zuständen."""
    queryset = TimeSeries.objects.filter(
        station__source__slug=visible_source_slug(),
        station__active=True,
        source_code=WATER_LEVEL,
    )
    return with_reference_state(with_freshness(queryset, now))


def quality(series: TimeSeries) -> str:
    if series.unit_conflict:
        return "unit_conflict"
    if series.source_comment or "commented" in (series.state_mnw_mhw, series.state_nsw_hsw):
        return "disturbed"
    if series.latest_value is None:
        return "missing"
    return "unverified"  # PEGELONLINE liefert ungeprüfte Rohdaten
