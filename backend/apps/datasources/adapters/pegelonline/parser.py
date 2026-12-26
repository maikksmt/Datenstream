"""Validierung der PEGELONLINE-Antworten. Unbekannte Felder werden toleriert,
fehlerhafte Pflichtfelder als Issue des betroffenen Datensatzes gemeldet."""

import json
import math
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from ..contracts import (
    Issue,
    MeasurementBatch,
    MeasurementRecord,
    ReferenceRecord,
    SeriesRecord,
    SourceSchemaError,
    StationBatch,
    StationRecord,
)

MAX_ABS_VALUE = Decimal(10) ** 8
SIX_PLACES = Decimal("0.000001")
VALIDITY_FIELDS = ("validFrom", "timespanStart", "timespanEnd", "occurrences")


def loads(content: bytes):
    def reject(token):
        raise ValueError(f"nicht endliche Zahl {token}")

    try:
        return json.loads(content, parse_float=Decimal, parse_int=Decimal, parse_constant=reject)
    except (ValueError, RecursionError) as exc:
        raise SourceSchemaError("Antwort ist kein gültiges JSON.") from exc


def _clean(value: str) -> str:
    """PostgreSQL kann NUL-Zeichen weder in Text noch in JSONB speichern."""
    return value.replace("\x00", "")


def _text(data: dict, key: str, limit: int, *, required: bool = False) -> str:
    value = data.get(key)
    if value is None or value == "":
        if required:
            raise ValueError(f"Pflichtfeld {key} fehlt")
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{key} ist kein Text")
    value = _clean(value).strip()
    if required and not value:
        raise ValueError(f"Pflichtfeld {key} fehlt")
    if len(value) > limit:
        if required:
            raise ValueError(f"{key} ist zu lang")
        value = value[:limit]
    return value


def _decimal(value, key: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal):
        raise ValueError(f"{key} ist keine Zahl")
    if not value.is_finite():
        raise ValueError(f"{key} ist nicht endlich")
    try:
        value = value.quantize(SIX_PLACES)
    except InvalidOperation as exc:
        raise ValueError(f"{key} ist nicht darstellbar") from exc
    if abs(value) >= MAX_ABS_VALUE:
        raise ValueError(f"{key} liegt außerhalb des darstellbaren Bereichs")
    return value


def parse_timestamp(value) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Zeitstempel fehlt")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"ungültiger Zeitstempel {value[:40]!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"Zeitstempel ohne Zeitzonenoffset {value[:40]!r}")
    try:
        return parsed.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError(f"ungültiger Zeitstempel {value[:40]!r}") from exc


def _measurement(data) -> MeasurementRecord:
    if not isinstance(data, dict):
        raise ValueError("Messwert ist kein Objekt")
    if "value" not in data:
        raise ValueError("Pflichtfeld value fehlt")
    raw = data["value"]
    return MeasurementRecord(
        measured_at=parse_timestamp(data.get("timestamp")),
        value=None if raw is None else _decimal(raw, "value"),
        state_mnw_mhw=_text(data, "stateMnwMhw", 40) or None,
        state_nsw_hsw=_text(data, "stateNswHsw", 40) or None,
    )


def _plain(value):
    """Decimal ist nicht JSON-serialisierbar; Originalangaben als Text bewahren."""
    if isinstance(value, dict):
        return {_clean(str(k)): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, str):
        return _clean(value)
    return str(value) if isinstance(value, Decimal) else value


def _reference(data) -> ReferenceRecord:
    if not isinstance(data, dict):
        raise ValueError("Kennwert ist kein Objekt")
    return ReferenceRecord(
        code=_text(data, "shortname", 40, required=True),
        name=_text(data, "longname", 255),
        unit=_text(data, "unit", 40, required=True),
        value=_decimal(data.get("value"), "value"),
        validity={k: _plain(data[k]) for k in VALIDITY_FIELDS if data.get(k)},
    )


def _series(data, subject: str, issues: list[Issue]) -> SeriesRecord:
    if not isinstance(data, dict):
        raise ValueError("Zeitreihe ist kein Objekt")
    code = _text(data, "shortname", 40, required=True)
    interval = data.get("equidistance")
    if interval is not None:
        interval = int(_decimal(interval, "equidistance"))
        interval = interval if 0 < interval <= 525_600 else None

    references = []
    for item in data.get("characteristicValues") or []:
        try:
            references.append(_reference(item))
        except ValueError as exc:
            issues.append(Issue(f"{subject}/{code}", f"Kennwert verworfen: {exc}"))

    current = None
    if data.get("currentMeasurement") is not None:
        try:
            current = _measurement(data["currentMeasurement"])
        except ValueError as exc:
            issues.append(Issue(f"{subject}/{code}", f"Aktueller Wert verworfen: {exc}"))

    comment = data.get("comment")
    if isinstance(comment, dict):
        comment = {
            "short": _clean(str(comment.get("shortDescription") or ""))[:200],
            "long": _clean(str(comment.get("longDescription") or ""))[:1000],
        }
    else:
        comment = None
    gauge_zero = data.get("gaugeZero")
    return SeriesRecord(
        code=code,
        name=_text(data, "longname", 255),
        unit=_text(data, "unit", 40, required=True),
        equidistance_minutes=interval,
        gauge_zero=_plain(gauge_zero) if isinstance(gauge_zero, dict) else None,
        comment=comment,
        references=tuple(references),
        current=current,
    )


def _coordinate(data: dict, key: str, bound: float) -> float | None:
    value = data.get(key)
    if value is None:
        return None
    number = float(_decimal(value, key))
    if not math.isfinite(number) or abs(number) > bound:
        raise ValueError(f"{key} außerhalb von WGS84")
    return number


def _station(data, issues: list[Issue]) -> StationRecord:
    if not isinstance(data, dict):
        raise ValueError("Station ist kein Objekt")
    external_id = str(uuid.UUID(_text(data, "uuid", 64, required=True)))
    subject = external_id
    water = data.get("water") if isinstance(data.get("water"), dict) else {}

    longitude = latitude = None
    try:
        longitude = _coordinate(data, "longitude", 180)
        latitude = _coordinate(data, "latitude", 90)
    except ValueError as exc:
        issues.append(Issue(subject, f"Koordinaten verworfen: {exc}"))
    if longitude is None or latitude is None:
        longitude = latitude = None

    series = []
    for item in data.get("timeseries") or []:
        try:
            series.append(_series(item, subject, issues))
        except ValueError as exc:
            issues.append(Issue(subject, f"Zeitreihe verworfen: {exc}"))

    river_km = data.get("km")
    try:
        river_km = None if river_km is None else _decimal(river_km, "km").quantize(Decimal("0.001"))
    except ValueError as exc:
        issues.append(Issue(subject, str(exc)))
        river_km = None
    return StationRecord(
        external_id=external_id,
        number=_text(data, "number", 40),
        shortname=_text(data, "shortname", 100, required=True),
        longname=_text(data, "longname", 255),
        river_km=river_km,
        longitude=longitude,
        latitude=latitude,
        agency=_text(data, "agency", 200),
        remark=_text(data, "remark", 255),
        water_key=_text(water, "shortname", 100),
        water_shortname=_text(water, "shortname", 100),
        water_longname=_text(water, "longname", 255),
        series=tuple(series),
    )


def _items(payload) -> list:
    if not isinstance(payload, list):
        raise SourceSchemaError("Antwort ist keine Liste.")
    return payload


def parse_stations(payload) -> StationBatch:
    stations, issues, seen = [], [], set()
    items = _items(payload)
    for index, item in enumerate(items):
        subject = str(item.get("uuid", f"#{index}"))[:64] if isinstance(item, dict) else f"#{index}"
        try:
            station = _station(item, issues)
        except ValueError as exc:
            issues.append(Issue(subject, f"Station verworfen: {exc}"))
            continue
        if station.external_id in seen:
            issues.append(Issue(subject, "Station doppelt geliefert"))
            continue
        seen.add(station.external_id)
        stations.append(station)
    if not stations:
        raise SourceSchemaError("Keine einzige Station der Antwort war gültig.")
    return StationBatch(stations=tuple(stations), issues=tuple(issues))


def parse_measurements(payload, subject: str) -> MeasurementBatch:
    records, issues = [], []
    for item in _items(payload):
        try:
            records.append(_measurement(item))
        except ValueError as exc:
            issues.append(Issue(subject, f"Messwert verworfen: {exc}"))
    return MeasurementBatch(measurements=tuple(records), issues=tuple(issues))
