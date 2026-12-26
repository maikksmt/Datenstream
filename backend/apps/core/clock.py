"""Zentrale Uhr. Nur der Demo-Modus darf eine feste Zeit verwenden."""

from datetime import UTC, datetime

from django.conf import settings
from django.utils import timezone


def now() -> datetime:
    if settings.DATA_MODE == "demo" and settings.DEMO_FIXED_NOW:
        return settings.DEMO_FIXED_NOW.astimezone(UTC)
    return timezone.now()


def iso_z(value: datetime | None) -> str | None:
    """ISO-8601 in UTC mit Z, wie im API-Vertrag festgelegt."""
    if value is None:
        return None
    text = value.astimezone(UTC).isoformat(timespec="seconds" if not value.microsecond else "auto")
    return text.replace("+00:00", "Z")
