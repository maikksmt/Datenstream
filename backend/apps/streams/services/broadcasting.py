"""Schnittstelle zu externen Sendeplattformen.

Die Streamsteuerung ruft nur diesen Vertrag auf. Anbieter registrieren sich in
settings.BROADCAST_PROVIDERS je Zielart; YouTube ist der erste.
"""

from importlib import import_module
from typing import Protocol

from django.conf import settings

from apps.dashboards.modules import Check

from ..models import StreamProfile, StreamRun


class BroadcastProvider(Protocol):
    def checks(self, profile: StreamProfile, config: dict) -> list[Check]:
        """Voraussetzungen für eine externe Sendung."""

    def plan(self, profile: StreamProfile, config: dict) -> dict:
        """Titel, Sichtbarkeit und Live-Verhalten des nächsten Starts zur Bestätigung."""

    def begin(self, run: StreamRun) -> None:
        """Legt den lokalen Vorgang an. Ohne Netzwerkzugriff, in der Starttransaktion."""

    def go_live(self, run: StreamRun) -> None:
        """Merkt das Live-Schalten vor. Raises ValueError, wenn das nicht möglich ist."""

    def ingest(self, run: StreamRun) -> dict:
        """Ziel für den Encoder: {"kind": ..., "url": ..., "key": ...}. Enthält Geheimnisse."""

    def state(self, run: StreamRun) -> dict | None:
        """Zuletzt beobachteter externer Zustand für die Anzeige."""


def provider_for(kind: str) -> BroadcastProvider | None:
    path = settings.BROADCAST_PROVIDERS.get(kind)
    return import_module(path) if path else None


def provider_of(profile: StreamProfile) -> BroadcastProvider | None:
    return provider_for(profile.target.kind) if profile.target else None


def provider_of_run(run: StreamRun) -> BroadcastProvider | None:
    if run.kind != StreamRun.Kind.BROADCAST:
        return None
    return provider_of(run.profile)
