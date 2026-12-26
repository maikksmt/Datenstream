from django.conf import settings

from apps.datasources.models import DataSource
from apps.datasources.services import locks

LIVE_SLUG = "pegelonline"
DEMO_SLUG = "demo"
WATER_LEVEL = "W"


class ImportsDisabled(Exception):
    """Importe sind per Konfiguration, Admin oder Demo-Modus abgeschaltet."""


def visible_source_slug() -> str:
    """Die API zeigt je Modus genau eine Quelle; Demo und Live mischen sich nie."""
    return DEMO_SLUG if settings.DATA_MODE == "demo" else LIVE_SLUG


def live_source() -> DataSource:
    if settings.DATA_MODE != "live":
        raise ImportsDisabled("Live-Importe sind im Demo-Modus gesperrt.")
    if not settings.PEGELONLINE["ENABLED"]:
        raise ImportsDisabled("PEGELONLINE_ENABLED ist nicht aktiv.")
    source = DataSource.objects.get(slug=LIVE_SLUG)
    if not source.enabled:
        raise ImportsDisabled("Die Quelle ist im Admin deaktiviert.")
    return source


def lock_name(job: str) -> str:
    return f"{LIVE_SLUG}:{job}"


def job_is_running(job: str) -> bool:
    return locks.is_held(lock_name(job))
