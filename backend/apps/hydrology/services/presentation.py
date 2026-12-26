"""Zustände einer Station als schlichte Daten für Serializer und Snapshot."""

from datetime import datetime

from ..models import Station, TimeSeries
from .changes import Change
from .states import fresh_until, quality


def station_data(station: Station) -> dict:
    return {
        "id": station.id,
        "external_id": station.external_id,
        "name": station.shortname,
        "longname": station.longname,
        "water": str(station.water_body) if station.water_body else None,
        "river_km": station.river_km,
        "longitude": station.location.x if station.location else None,
        "latitude": station.location.y if station.location else None,
        "tidal": station.tidal_classification,
    }


def level_data(series: TimeSeries, now: datetime) -> dict:
    observed = series.latest_observed_at
    return {
        "time_series_id": series.id,
        "value": series.latest_value,
        "unit": series.source_unit,
        "measured_at": observed,
        "age_seconds": max(0, int((now - observed).total_seconds())) if observed else None,
        "freshness": series.freshness,
        "fresh_until": fresh_until(series),
        "quality": quality(series),
        "reference_state": series.reference_state,
        "source_state_mnw_mhw": series.state_mnw_mhw or None,
        "source_state_nsw_hsw": series.state_nsw_hsw or None,
        "source_comment": (series.source_comment or {}).get("short") or None,
        "equidistance_minutes": series.equidistance_minutes,
    }


def change_data(change: Change | None) -> dict | None:
    if change is None:
        return None
    return {
        "difference": change.difference,
        "unit": change.unit,
        "from_value": change.from_value,
        "from_measured_at": change.from_measured_at,
        "to_measured_at": change.to_measured_at,
        "span_seconds": change.span_seconds,
    }


def feature(series: TimeSeries, now: datetime) -> dict | None:
    station = series.station
    if station.location is None:
        return None
    level = level_data(series, now)
    keys = (
        "value",
        "unit",
        "measured_at",
        "age_seconds",
        "freshness",
        "fresh_until",
        "quality",
    )
    return {
        "type": "Feature",
        "id": station.id,
        "geometry": {"type": "Point", "coordinates": [station.location.x, station.location.y]},
        "properties": {
            "id": station.id,
            "name": station.shortname,
            "water": str(station.water_body) if station.water_body else None,
            "tidal": station.tidal_classification,
            "reference_state": level["reference_state"],
            **{key: level[key] for key in keys},
        },
    }
