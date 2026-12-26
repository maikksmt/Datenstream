"""Begrenzung fehlgeschlagener Anmeldungen, gemeinsam für Control Center und Django-Admin.

Liegt in der Datenbank, damit ein Redis-Ausfall den Schutz nicht aufhebt.
"""

import ipaddress
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ..models import LoginAttempt

WINDOW = timedelta(minutes=15)
MAX_PER_ACCOUNT_AND_ADDRESS = 5
MAX_PER_ADDRESS = 30
# Über alle Adressen hinweg, gegen verteiltes Raten. Hoch genug, damit einzelne Fremde das
# Konto nicht nebenbei aussperren.
MAX_PER_ACCOUNT = 60


def client_address(request) -> str:
    """Hinter dem eigenen Proxy zählt nur der von ihm angehängte letzte Eintrag."""
    if request is None:
        return "-"
    proxies = settings.REST_FRAMEWORK["NUM_PROXIES"]
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if proxies and forwarded:
        parts = [part.strip() for part in forwarded.split(",")]
        return parts[-min(proxies, len(parts))]
    return request.META.get("REMOTE_ADDR", "-")


def _network(address: str) -> str:
    """IPv6-Anschlüsse erhalten ganze /64-Netze; einzelne Adressen begrenzen dort nichts."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 4:
        return address
    if parsed.ipv4_mapped:
        return str(parsed.ipv4_mapped)
    return str(ipaddress.ip_network((parsed, 64), strict=False))


def _keys(request, username: str) -> dict[str, int]:
    address = _network(client_address(request))

    def digest(*parts):
        return salted_hmac("control.login", "\x00".join(parts), algorithm="sha256").hexdigest()

    return {
        digest("account", address, (username or "").casefold()): MAX_PER_ACCOUNT_AND_ADDRESS,
        digest("address", address): MAX_PER_ADDRESS,
        digest("name", (username or "").casefold()): MAX_PER_ACCOUNT,
    }


def blocked(request, username: str) -> bool:
    since = timezone.now() - WINDOW
    return any(
        LoginAttempt.objects.filter(key=key, at__gte=since).count() >= limit
        for key, limit in _keys(request, username).items()
    )


def note_failure(request, username: str) -> None:
    now = timezone.now()
    LoginAttempt.objects.filter(at__lt=now - timedelta(days=1)).delete()
    LoginAttempt.objects.bulk_create(
        LoginAttempt(key=key, at=now) for key in _keys(request, username)
    )


def note_success(request, username: str) -> None:
    account_key = next(iter(_keys(request, username)))
    LoginAttempt.objects.filter(key=account_key).delete()


class GuardedBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get("username", "")
        if request is not None and blocked(request, username):
            raise PermissionDenied("Zu viele Fehlversuche.")
        return super().authenticate(request, username=username, password=password, **kwargs)
