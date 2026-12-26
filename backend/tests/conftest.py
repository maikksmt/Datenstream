import httpx
import pytest
from django.core.cache import cache

from apps.datasources.adapters.pegelonline.client import PegelonlineAdapter
from apps.datasources.models import DataSource
from apps.hydrology.services import catalog

from .helpers import CONFIG, NOW, FakeSource, NoGate, station


@pytest.fixture(autouse=True)
def block_network(monkeypatch, request):
    """Jeder echte HTTP-Zugriff ist in normalen Tests ein Fehler."""
    if request.node.get_closest_marker("live"):
        return

    def refuse(*args, **kwargs):
        raise AssertionError("Netzwerkzugriff in Tests ist gesperrt")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()


@pytest.fixture
def source(db):
    return DataSource.objects.get(slug="pegelonline")


@pytest.fixture
def upstream():
    return FakeSource()


@pytest.fixture
def adapter(upstream):
    with PegelonlineAdapter(
        CONFIG,
        NoGate(),
        transport=httpx.MockTransport(upstream),
        sleep=lambda _: None,
        jitter=lambda: 0.5,
    ) as instance:
        yield instance


@pytest.fixture
def loaded(source, upstream, adapter):
    """Katalog mit einer Station; liefert die W-Zeitreihe."""
    from apps.hydrology.models import TimeSeries

    upstream.stations = [station()]
    catalog.sync_catalog(source, adapter, now=NOW)
    return TimeSeries.objects.get(source_code="W")
