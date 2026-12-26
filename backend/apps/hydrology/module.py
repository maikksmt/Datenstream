"""PEGELONLINE als Fachmodul der Streamsteuerung."""

import uuid
from datetime import timedelta

from django.db.models import Max
from rest_framework import serializers

from apps.core import clock
from apps.dashboards.models import MAX_FOCUS
from apps.dashboards.modules import Check, DashboardModule

from .api.serializers import DashboardSerializer, FeatureCollectionSerializer
from .services import snapshot, status
from .services.states import water_level_series

GERMANY = [5.87, 47.27, 15.04, 55.06]


def _external_ids(values):
    result = []
    for value in values:
        try:
            result.append(str(uuid.UUID(value)))
        except ValueError as exc:
            raise serializers.ValidationError(f"Ungültige Stationskennung: {value!r}") from exc
    if len(set(result)) != len(result):
        raise serializers.ValidationError("Stationen dürfen nicht doppelt vorkommen.")
    return result


class PegelSettingsSerializer(serializers.Serializer):
    waters = serializers.ListField(
        child=serializers.CharField(max_length=100),
        max_length=20,
        default=list,
        help_text="Nur Stationen dieser Gewässer; leer bedeutet alle.",
    )
    station_ids = serializers.ListField(
        child=serializers.CharField(max_length=64),
        max_length=300,
        default=list,
        help_text="Nur diese externen Stationskennungen; leer bedeutet alle.",
    )
    include_tidal = serializers.BooleanField(default=True)
    bounds = serializers.ListField(
        child=serializers.FloatField(),
        min_length=4,
        max_length=4,
        default=lambda: list(GERMANY),
        help_text="Kartenausschnitt west,süd,ost,nord in WGS84.",
    )
    focus_ids = serializers.ListField(
        child=serializers.CharField(max_length=64),
        max_length=MAX_FOCUS,
        default=list,
        help_text="Fokusstationen in Anzeigereihenfolge; leer bedeutet automatische Auswahl.",
    )
    focus_seconds = serializers.IntegerField(min_value=10, max_value=600, default=30)
    ranking_size = serializers.IntegerField(min_value=1, max_value=10, default=5)
    show_tidal_ranking = serializers.BooleanField(default=False)

    def validate_waters(self, value):
        return list(dict.fromkeys(item.strip() for item in value if item.strip()))

    def validate_station_ids(self, value):
        return _external_ids(value)

    def validate_focus_ids(self, value):
        return _external_ids(value)

    def validate_bounds(self, value):
        west, south, east, north = value
        if not (0 <= west < east <= 20 and 45 <= south < north <= 58):
            raise serializers.ValidationError(
                "Ausschnitt muss west < ost und süd < nord erfüllen und in Deutschland liegen."
            )
        if east - west < 0.3 or north - south < 0.3:
            raise serializers.ValidationError("Ausschnitt ist zu klein.")
        return value


def _config(settings: dict) -> snapshot.SnapshotConfig:
    return snapshot.SnapshotConfig(
        waters=tuple(settings["waters"]),
        station_ids=tuple(settings["station_ids"]),
        include_tidal=settings["include_tidal"],
        focus_ids=tuple(settings["focus_ids"]),
        focus_seconds=settings["focus_seconds"],
        ranking_size=settings["ranking_size"],
    )


def readiness() -> list[Check]:
    now = clock.now()
    jobs, coverage = status.job_states(now), status.history_coverage(now)
    state = status.system_state(jobs, coverage)
    has_data = state != "initial"
    return [
        Check(
            "data_available",
            "Messwerte vorhanden",
            has_data,
            "Mindestens ein erfolgreicher Import liegt vor."
            if has_data
            else "Noch kein erfolgreicher Import. Bitte zuerst Daten abrufen.",
            blocking=True,
        ),
        Check(
            "data_current",
            "Datenabruf aktuell",
            jobs["current"]["state"] == "ok",
            {
                "ok": "Der Sammelabruf läuft planmäßig.",
                "never": "Es gab noch keinen erfolgreichen Abruf.",
                "failing": "Der letzte Abruf ist fehlgeschlagen; gezeigt würden alte Werte.",
                "delayed": "Der letzte erfolgreiche Abruf ist überfällig.",
            }[jobs["current"]["state"]],
        ),
    ]


def freshness(settings: dict) -> dict:
    now = clock.now()
    rows = snapshot.filtered(water_level_series(now), _config(settings))
    newest = rows.aggregate(at=Max("latest_observed_at"))["at"]
    return {
        "stations": rows.count(),
        "newest_measured_at": newest,
        "fresh": rows.filter(freshness="fresh").count(),
        "last_import_at": status.job_states(now)["current"]["last_success_at"],
        "age_seconds": max(0, int((now - newest) / timedelta(seconds=1))) if newest else None,
    }


MODULE = DashboardModule(
    key="pegelonline",
    title="Pegelstände (PEGELONLINE)",
    description="Wasserstände an Bundeswasserstraßen mit Karte, Ranglisten und Verlauf",
    component="pegel",
    settings_serializer=PegelSettingsSerializer,
    snapshot=lambda settings: snapshot.get_snapshot(_config(settings)),
    features=lambda settings, snapshot_id: snapshot.get_features(snapshot_id, _config(settings)),
    snapshot_serializer=DashboardSerializer,
    features_serializer=FeatureCollectionSerializer,
    readiness=readiness,
    source=status.source_info,
    freshness=freshness,
)
