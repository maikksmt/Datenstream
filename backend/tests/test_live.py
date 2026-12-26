"""Kleine echte Probe: genau zwei Anfragen. Aufruf nur bewusst mit `pytest -m live`."""

from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings

from apps.datasources.adapters.pegelonline.client import PegelonlineAdapter

from .helpers import NoGate

BONN = "593647aa-9fea-43ec-a7d6-6476a76ae868"


@pytest.mark.live
def test_real_source_matches_contract():
    now = datetime.now(UTC)
    with PegelonlineAdapter(settings.PEGELONLINE, NoGate()) as adapter:
        batch = adapter.fetch_current("W")
        window = adapter.fetch_window(BONN, "W", now - timedelta(hours=3), now)
    assert len(batch.stations) > 500
    assert len(batch.issues) < 10
    assert window.measurements and not window.issues
    assert all(m.measured_at.tzinfo is not None for m in window.measurements)
