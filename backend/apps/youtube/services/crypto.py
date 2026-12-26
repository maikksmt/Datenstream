"""Verschlüsselung gespeicherter Zugangsdaten. Schlüssel kommen nur aus der Umgebung."""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings


class KeyMissing(Exception):
    """Es ist kein CREDENTIALS_KEYS gesetzt."""


class CannotDecrypt(Exception):
    """Der passende Schlüssel fehlt, etwa nach einem Restore ohne Schlüsselsicherung."""


def configured() -> bool:
    return bool(settings.CREDENTIALS_KEYS)


def _box() -> MultiFernet:
    if not configured():
        raise KeyMissing("CREDENTIALS_KEYS ist nicht gesetzt.")
    return MultiFernet([Fernet(key) for key in settings.CREDENTIALS_KEYS])


def encrypt(text: str) -> str:
    return _box().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _box().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise CannotDecrypt("Gespeicherte Zugangsdaten passen zu keinem Schlüssel.") from exc


def rotate(token: str) -> str:
    """Neu verschlüsselt mit dem ersten Schlüssel der Liste."""
    try:
        return _box().rotate(token.encode()).decode()
    except InvalidToken as exc:
        raise CannotDecrypt("Gespeicherte Zugangsdaten passen zu keinem Schlüssel.") from exc
