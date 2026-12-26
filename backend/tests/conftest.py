import httpx
import pytest
from django.core.cache import cache

from apps.core import clock
from apps.datasources.adapters.pegelonline.client import PegelonlineAdapter
from apps.datasources.models import DataSource
from apps.hydrology.services import catalog
from apps.hydrology.services import current as current_service
from apps.streams.models import StreamProfile

from .control_helpers import Api, FakeRunner, make_user
from .helpers import CONFIG, NOW, UUID_B, FakeSource, NoGate, series, station
from .helpers import current as measured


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


# --- Control Center ---------------------------------------------------------------


@pytest.fixture
def viewer(db):
    return make_user("Viewer")


@pytest.fixture
def operator(db):
    return make_user("Operator")


@pytest.fixture
def administrator(db):
    return make_user("Administrator")


@pytest.fixture
def as_user():
    """Angemeldeter Zugriff für ein Konto."""

    def login(user):
        api = Api()
        assert api.login(user.username).status_code == 200
        return api

    return login


@pytest.fixture
def profile(db):
    return StreamProfile.objects.get(slug="pegel-deutschland")


@pytest.fixture
def second_profile(db):
    return StreamProfile.objects.get(slug="pegel-rhein")


@pytest.fixture
def runner(db):
    return FakeRunner()


@pytest.fixture
def with_data(source, upstream, adapter):
    """Ein erfolgreicher Import, damit Streams startbereit sind."""
    upstream.stations = [
        station(ts=[{**series(), "currentMeasurement": measured(at=clock.now())}]),
        station(
            uuid=UUID_B,
            name="TESTPEGEL B",
            water="RHEIN",
            ts=[{**series(), "currentMeasurement": measured(at=clock.now(), value=210.0)}],
        ),
    ]
    catalog.sync_catalog(source, adapter, now=clock.now())
    current_service.fetch_current(source, adapter, now=clock.now())
