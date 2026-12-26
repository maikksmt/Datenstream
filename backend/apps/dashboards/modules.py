"""Vertrag zwischen Fachmodulen und Streamsteuerung.

Ein Modul ist geprüfter Projektcode und wird in settings.DASHBOARD_MODULES eingetragen.
Die Streamsteuerung kennt nur diesen Vertrag, keine Pegel, Stationen oder Quellen.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.serializers import Serializer


@dataclass(frozen=True, slots=True)
class Check:
    """Ergebnis einer Bereitschaftsprüfung. ok=None bedeutet: nicht feststellbar."""

    key: str
    label: str
    ok: bool | None
    detail: str
    blocking: bool = False


@dataclass(frozen=True, slots=True)
class DashboardModule:
    key: str
    title: str
    description: str
    # Kennung der Darstellung im Frontend (frontend/src/stage/registry.ts)
    component: str
    settings_serializer: type[Serializer]
    # (Moduleinstellungen) -> zusammenhängender Anzeigestand mit snapshot_id
    snapshot: Callable[[dict], dict]
    # (Moduleinstellungen, snapshot_id) -> GeoJSON passend zum Anzeigestand
    features: Callable[[dict, str | None], dict]
    snapshot_serializer: type[Serializer]
    features_serializer: type[Serializer]
    readiness: Callable[[], list[Check]]
    # Name, Quellenangabe, Lizenz; erscheint unveränderlich in der Ausgabe
    source: Callable[[], dict | None]
    # Datenalter und letzte erfolgreiche Übernahme für die Übersicht
    freshness: Callable[[dict], dict]
    is_test: bool = False


def all_modules() -> dict[str, DashboardModule]:
    modules = [import_string(path) for path in settings.DASHBOARD_MODULES]
    return {module.key: module for module in modules}


def get_module(key: str) -> DashboardModule | None:
    return all_modules().get(key)
