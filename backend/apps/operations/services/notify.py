"""Benachrichtigungen. Ziele stehen ausschließlich in der Serverkonfiguration."""

import logging
from urllib.parse import urlsplit

import httpx
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)
TIMEOUT = 10
LAST_TEST = "operations:notify-test"
LAST_PING = "operations:heartbeat"


class DeliveryFailed(Exception):
    """Text ohne Adresse und Zugangsdaten."""


def channels() -> list[str]:
    result = []
    if settings.NOTIFY["NTFY_URL"]:
        result.append("ntfy")
    if settings.NOTIFY["EMAIL_TO"]:
        result.append("email")
    return result


def _ntfy(title: str, text: str, *, urgent: bool) -> None:
    parts = urlsplit(settings.NOTIFY["NTFY_URL"])
    token = settings.NOTIFY["NTFY_TOKEN"]
    body = {
        "topic": parts.path.strip("/"),
        "title": title,
        "message": text,
        "priority": 4 if urgent else 3,
        "tags": ["warning"] if urgent else ["white_check_mark"],
    }
    if settings.CONTROL_BASE_URL:
        body["click"] = f"{settings.CONTROL_BASE_URL}/control/"
    response = httpx.post(
        f"{parts.scheme}://{parts.netloc}/",
        json=body,
        headers={"Authorization": f"Bearer {token}"} if token else {},
        timeout=TIMEOUT,
        follow_redirects=False,
    )
    if response.status_code != 200:
        raise DeliveryFailed(f"ntfy antwortete mit HTTP {response.status_code}.")


def _email(title: str, text: str) -> None:
    link = f"\n\n{settings.CONTROL_BASE_URL}/control/" if settings.CONTROL_BASE_URL else ""
    send_mail(title, text + link, None, settings.NOTIFY["EMAIL_TO"], fail_silently=False)


def send(title: str, text: str, *, urgent: bool = True) -> list[str]:
    """Sendet über alle Wege und nennt gescheiterte. Fehler nur, wenn keiner zustellt."""
    errors, delivered = [], False
    for name in channels():
        try:
            _ntfy(title, text, urgent=urgent) if name == "ntfy" else _email(title, text)
            delivered = True
        except DeliveryFailed as exc:
            errors.append(str(exc))
        except (httpx.HTTPError, OSError) as exc:
            errors.append(f"{name}: {type(exc).__name__}")
    for error in errors:
        logger.warning("Benachrichtigung nicht zugestellt: %s", error)
    if not delivered:
        raise DeliveryFailed(" ".join(errors) or "Es ist kein Benachrichtigungsweg eingerichtet.")
    return errors


def test() -> None:
    """Testmeldung; das Ergebnis zeigt die Systemseite."""
    try:
        failed = send("Datenstream: Test", "Die Benachrichtigung funktioniert.", urgent=False)
        error = f"Nur teilweise zugestellt. {' '.join(failed)}" if failed else ""
    except DeliveryFailed as exc:
        error = str(exc)
    cache.set(LAST_TEST, {"at": timezone.now(), "error": error}, 86400)


def ping() -> None:
    """Lebenszeichen an eine externe Überwachung. Sie meldet sich, wenn es ausbleibt."""
    url = settings.NOTIFY["HEARTBEAT_URL"]
    if not url:
        return
    try:
        httpx.get(url, timeout=TIMEOUT).raise_for_status()
        cache.set(LAST_PING, timezone.now(), 86400)
    except httpx.HTTPError as exc:
        logger.warning("Lebenszeichen nicht zugestellt: %s", type(exc).__name__)
