"""Gemeinsames Budget für alle Kanäle. Steueraktionen haben Vorrang vor Statistik."""

from django.conf import settings

from ..models import QuotaUsage
from .api import quota_day

# Anteile, ab denen erst Zuschauerzahlen und dann der regelmäßige Abgleich entfallen.
STATISTICS_UNTIL = 0.5
POLLING_UNTIL = 0.85


def state() -> dict:
    row = QuotaUsage.objects.filter(day=quota_day()).first()
    used, limit = row.units if row else 0, settings.YOUTUBE["DAILY_QUOTA"]
    exhausted = bool(row and row.exhausted_at)
    return {
        "used": used,
        "limit": limit,
        "exhausted": exhausted,
        "statistics_available": not exhausted and used < limit * STATISTICS_UNTIL,
        "polling_available": not exhausted and used < limit * POLLING_UNTIL,
        "control_available": not exhausted and used < limit,
    }
