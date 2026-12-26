"""Strikte Prüfung der Abfrageparameter; Fehler führen zu 400 mit Feldangabe."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.gis.geos import Polygon
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError


def parse_choice(params, name: str, allowed) -> str | None:
    value = params.get(name)
    if value in (None, ""):
        return None
    if value not in allowed:
        raise ValidationError({name: [f"Erlaubt sind: {', '.join(allowed)}."]})
    return value


def parse_bbox(value: str | None) -> Polygon | None:
    """west,south,east,north in EPSG:4326."""
    if value is None:
        return None
    try:
        west, south, east, north = (float(part) for part in value.split(","))
    except ValueError as exc:
        raise ValidationError({"bbox": ["Format: west,south,east,north."]}) from exc
    # Vergleiche mit NaN sind stets falsch und werden hier mit abgewiesen.
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValidationError({"bbox": ["Ungültige Reihenfolge oder Werte außerhalb von WGS84."]})
    polygon = Polygon.from_bbox((west, south, east, north))
    polygon.srid = 4326
    return polygon


def _timestamp(params, name: str) -> datetime | None:
    raw = params.get(name)
    if raw in (None, ""):
        return None
    try:
        value = parse_datetime(raw)
    except ValueError:
        value = None
    if value is None:
        raise ValidationError({name: ["ISO-8601-Zeitstempel erwartet."]})
    if value.tzinfo is None:
        raise ValidationError({name: ["Zeitstempel benötigt Z oder einen Zeitzonenoffset."]})
    return value


@dataclass(frozen=True, slots=True)
class Period:
    start: datetime
    end: datetime


def parse_period(params, *, now: datetime, default: timedelta, maximum: timedelta) -> Period:
    end = _timestamp(params, "end") or now
    try:
        start = _timestamp(params, "start") or end - default
        span = end - start
    except OverflowError as exc:
        raise ValidationError({"start": ["Zeitraum ist nicht darstellbar."]}) from exc
    if span <= timedelta(0):
        raise ValidationError({"start": ["start muss vor end liegen."]})
    if span > maximum:
        raise ValidationError({"start": [f"Höchstens {maximum.days} Tage je Abfrage."]})
    return Period(start, end)
