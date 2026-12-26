"""Störungen verfolgen und melden: einmal, danach täglich, zuletzt die Entwarnung."""

from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from ..models import Alert
from . import conditions, notify

REPEAT = timedelta(hours=24)
RETRY_CLOSING = timedelta(hours=1)
TITLE = "Datenstream"


def evaluate(now=None) -> None:
    now = now or timezone.now()
    present = {item.key: item for item in conditions.current(now)}
    for alert in Alert.objects.filter(resolved_at=None).exclude(key__in=present):
        alert.resolved_at = now
        alert.save(update_fields=["resolved_at"])
    for item in present.values():
        values = {"text": item.text, "level": item.level, "reportable": item.after is not None}
        alert, _ = Alert.objects.get_or_create(
            key=item.key,
            resolved_at=None,
            defaults={**values, "opened_at": now, "level_since": now},
        )
        if item.level > alert.level:
            alert.level_since = now
        for name, value in values.items():
            setattr(alert, name, value)
        alert.save(update_fields=[*values, "level_since"])
        if item.after is None or now - alert.level_since < item.after:
            continue
        worse = item.level > alert.notified_level
        if worse or alert.notified_at is None or now - alert.notified_at >= REPEAT:
            _deliver(
                alert,
                f"{TITLE}: Störung",
                alert.text,
                urgent=True,
                notified_at=now,
                notified_level=item.level,
            )
    # Entwarnung nur für Gemeldetes; lange Unzustellbares ist überholt.
    for alert in Alert.objects.filter(
        resolved_at__gt=now - RETRY_CLOSING, notified_at__isnull=False, closing_sent=False
    ).order_by(F("resolved_at")):
        _deliver(alert, f"{TITLE}: behoben", alert.text, urgent=False, closing_sent=True)
    Alert.objects.filter(resolved_at__lt=now - timedelta(days=90)).delete()


def _deliver(alert: Alert, title: str, text: str, *, urgent: bool, **done) -> None:
    if not notify.channels():
        return
    try:
        notify.send(title, text, urgent=urgent)
    except notify.DeliveryFailed as exc:
        alert.delivery_error = str(exc)[:200]
        alert.save(update_fields=["delivery_error"])
        return
    for name, value in done.items():
        setattr(alert, name, value)
    alert.delivery_error = ""
    alert.save(update_fields=[*done, "delivery_error"])
