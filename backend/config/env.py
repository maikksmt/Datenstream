"""Kleine, strikte Helfer zum Lesen der Umgebungskonfiguration."""

import os
from decimal import Decimal

from django.core.exceptions import ImproperlyConfigured

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def text(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if default is None:
        raise ImproperlyConfigured(f"Umgebungsvariable {name} fehlt oder ist leer.")
    return default


def boolean(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ImproperlyConfigured(f"{name} muss true oder false sein.")


def integer(name: str, default: int, *, minimum: int = 0, maximum: int | None = None) -> int:
    value = os.environ.get(name, "").strip()
    try:
        number = int(Decimal(value)) if value else default
    except ArithmeticError as exc:
        raise ImproperlyConfigured(f"{name} muss eine ganze Zahl sein.") from exc
    if number < minimum or (maximum is not None and number > maximum):
        raise ImproperlyConfigured(f"{name} liegt außerhalb des erlaubten Bereichs.")
    return number


def words(name: str, default: str = "") -> list[str]:
    return [part.strip() for part in text(name, default).split(",") if part.strip()]


def choice(name: str, default: str, allowed: set[str]) -> str:
    value = text(name, default)
    if value not in allowed:
        raise ImproperlyConfigured(f"{name} muss einer der Werte {sorted(allowed)} sein.")
    return value
