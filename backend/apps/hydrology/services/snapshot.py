"""Zusammenhängender Dashboard-Stand: Kennzahlen, Ranglisten, Fokus und Karte."""

import hashlib
from collections import Counter
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q

from apps.core import clock
from apps.dashboards.models import DashboardConfiguration

from ..models import ReferenceValue
from . import status
from .cache import SNAPSHOT_KEY
from .changes import changes_24h
from .presentation import change_data, feature, level_data, station_data
from .states import quality, water_level_series

SNAPSHOT_TTL = 30
FEATURES_TTL = 180
FOCUS_REFERENCES = ("MNW", "MW", "MHW", "MTnw", "MThw")
DASHBOARD_SLUG = "pegel"


@dataclass(frozen=True, slots=True)
class SnapshotConfig:
    """Fachliche Auswahl. Alle Ansichten teilen sich dieselben importierten Daten."""

    waters: tuple[str, ...] = ()
    station_ids: tuple[str, ...] = ()
    include_tidal: bool = True
    focus_ids: tuple[str, ...] = ()
    focus_seconds: int = 30
    ranking_size: int = 5

    @property
    def key(self) -> str:
        return hashlib.sha256(repr(self).encode()).hexdigest()[:16]


def public_config() -> SnapshotConfig:
    """Konfiguration des öffentlichen Pegelmonitors."""
    row = (
        DashboardConfiguration.objects.filter(slug=DASHBOARD_SLUG).first()
        or DashboardConfiguration()
    )
    return SnapshotConfig(
        focus_ids=tuple(row.focus_external_ids),
        focus_seconds=row.focus_seconds,
        ranking_size=row.ranking_size,
    )


def filtered(rows, config: SnapshotConfig):
    if config.waters:
        rows = rows.filter(
            Q(station__water_body__shortname__in=config.waters)
            | Q(station__water_body__longname__in=config.waters)
        )
    if config.station_ids:
        rows = rows.filter(station__external_id__in=config.station_ids)
    if not config.include_tidal:
        rows = rows.filter(station__tidal_classification="inland")
    return rows


def _snapshot_key(config: SnapshotConfig | None) -> str:
    return SNAPSHOT_KEY if config is None else f"{SNAPSHOT_KEY}:{config.key}"


def _features_key(snapshot_id: str, config: SnapshotConfig | None) -> str:
    suffix = "" if config is None else f":{config.key}"
    return f"hydrology:features:{snapshot_id}{suffix}"


def get_snapshot(config: SnapshotConfig | None = None) -> dict:
    """Ohne config der öffentliche Pegelmonitor, sonst die Auswahl eines Streamprofils."""
    data = cache.get(_snapshot_key(config))
    if data is None:
        data, features = build(config)
        # Karte zuerst: Wer den Snapshot sieht, soll die passende Karte vorfinden.
        cache.set(_features_key(data["snapshot_id"], config), features, FEATURES_TTL)
        cache.set(_snapshot_key(config), data, SNAPSHOT_TTL)
    return data


def get_features(snapshot_id: str | None, config: SnapshotConfig | None = None) -> dict:
    if snapshot_id and (features := cache.get(_features_key(snapshot_id, config))):
        return features
    data = get_snapshot(config)
    features = cache.get(_features_key(data["snapshot_id"], config))
    return features if features is not None else build(config)[1]


def _entry(series, change, now) -> dict:
    return {
        "station": station_data(series.station),
        "level": level_data(series, now),
        "change": change_data(change),
    }


def _rank(rows, changes, size, *, key, accept) -> list:
    ranked = [
        (series, changes[series.id])
        for series in rows
        if series.id in changes
        and changes[series.id].centimetres is not None
        and quality(series) == "unverified"
        and accept(series, changes[series.id].centimetres)
    ]
    ranked.sort(key=lambda item: (key(item[1].centimetres), item[0].station.shortname, item[0].id))
    return ranked[:size]


def _focus(rows, changes, config, fallback, now) -> list:
    by_external = {series.station.external_id: series for series in rows}
    chosen = [by_external[i] for i in config.focus_ids if i in by_external]
    if not chosen:
        chosen = list(dict.fromkeys(series for series, _ in fallback))[:6]
    references: dict = {}
    for row in ReferenceValue.objects.filter(
        time_series__in=chosen, active=True, code__in=FOCUS_REFERENCES
    ).order_by("code", "id"):
        references.setdefault(row.time_series_id, []).append(row)
    result = []
    for series in chosen:
        result.append(
            {
                **_entry(series, changes.get(series.id), now),
                "suitable": series.freshness == "fresh" and quality(series) == "unverified",
                "references": [
                    {
                        "code": r.code,
                        "name": r.name.strip(),
                        "value": r.value,
                        "unit": r.unit,
                        "validity": r.validity,
                    }
                    for r in references.get(series.id, [])
                    if r.unit == series.source_unit
                ],
            }
        )
    return result


def build(config: SnapshotConfig | None = None) -> tuple[dict, dict]:
    now = clock.now()
    config = config or public_config()
    rows = list(filtered(water_level_series(now), config).select_related("station__water_body"))
    changes = changes_24h(rows)
    size = config.ranking_size

    # Tidepegel schwanken stark mit der Phase und stehen in einer eigenen Liste. Dort landen
    # auch ungeklärte Pegel: Viele liegen an der Unterelbe und verdrängten sonst echte Trends.
    def is_tidal(series):
        return series.station.tidal_classification != "inland"

    rising = _rank(
        rows, changes, size, key=lambda c: -c, accept=lambda s, c: c > 0 and not is_tidal(s)
    )
    falling = _rank(
        rows, changes, size, key=lambda c: c, accept=lambda s, c: c < 0 and not is_tidal(s)
    )
    tidal = _rank(
        rows, changes, size, key=lambda c: -abs(c), accept=lambda s, c: c != 0 and is_tidal(s)
    )

    freshness = Counter(series.freshness for series in rows)
    qualities = Counter(quality(series) for series in rows)
    fresh_references = Counter(s.reference_state for s in rows if s.freshness == "fresh")
    inland_changes = [
        changes[s.id].difference
        for s in rows
        if s.id in changes and not is_tidal(s) and quality(s) == "unverified"
    ]
    trend = Counter("rising" if c > 0 else "falling" if c < 0 else "steady" for c in inland_changes)
    jobs = status.job_states(now)
    coverage = status.history_coverage(now)
    features = [item for series in rows if (item := feature(series, now))]
    snapshot_id = clock.iso_z(now)

    dashboard = {
        "snapshot_id": snapshot_id,
        "generated_at": now,
        "data_mode": settings.DATA_MODE,
        "system_state": status.system_state(jobs, coverage),
        "source": status.source_info(),
        "last_successful_import_at": jobs["current"]["last_success_at"],
        "imports": jobs,
        "history": coverage,
        "refresh_seconds": settings.DASHBOARD_REFRESH_SECONDS,
        "focus_seconds": config.focus_seconds,
        "counts": {
            "total": len(rows),
            "on_map": len(features),
            "fresh": freshness["fresh"],
            "stale": freshness["stale"],
            "unknown": freshness["unknown"],
            "disturbed": qualities["disturbed"] + qualities["unit_conflict"],
            "with_change": len(changes),
        },
        "reference_counts": {
            key: fresh_references[key] for key in ("low", "normal", "high", "unknown")
        },
        "trend_counts": {key: trend[key] for key in ("rising", "steady", "falling")},
        "rankings": {
            name: [_entry(series, change, now) for series, change in ranked]
            for name, ranked in (("rising", rising), ("falling", falling), ("tidal", tidal))
        },
        "focus": _focus(rows, changes, config, rising + falling, now),
    }
    collection = {
        "type": "FeatureCollection",
        "snapshot_id": snapshot_id,
        "generated_at": now,
        "data_mode": settings.DATA_MODE,
        "without_location": len(rows) - len(features),
        "features": features,
    }
    return dashboard, collection
