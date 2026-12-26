from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import OperationalError
from django.urls import reverse

from apps.core import clock
from apps.dashboards.models import DashboardConfiguration
from apps.hydrology.models import Measurement, TimeSeries
from apps.hydrology.services import catalog, current, history, snapshot

from .helpers import NOW, UUID_A, UUID_B, UUID_C, points, reference, series, station
from .helpers import current as cur

API = "/api/v1"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def data(source, upstream, adapter):
    refs = [reference("MNW", 50.0, timespanStart="1991"), reference("MHW", 400.0)]
    upstream.stations = [
        station(
            ts=[series(characteristicValues=refs, currentMeasurement=cur(value=123.0)), series("Q")]
        ),
        station(
            UUID_B, "BETA", "ANDERER", 10.0, 53.0,
            ts=[series(currentMeasurement=cur(NOW - timedelta(hours=9), 5.0, "high"))],
        ),
        station(UUID_C, "OHNE W", lon=None, ts=[series("Q")]),
    ]  # fmt: skip
    catalog.sync_catalog(source, adapter, now=NOW)
    current.fetch_current(source, adapter, now=NOW)
    upstream.history[UUID_A] = points(NOW - timedelta(hours=26), [100.0 + i for i in range(100)])
    history.run_history(source, adapter, clock=lambda: NOW)
    return TimeSeries.objects.get(station__external_id=UUID_A, source_code="W")


def test_station_list_contract(client, data):
    body = client.get(f"{API}/hydrology/stations/").json()
    assert body["count"] == 3
    item = next(s for s in body["results"] if s["external_id"] == UUID_A)
    assert item["id"] != item["external_id"]
    assert item["level"]["measured_at"] == "2026-01-15T12:00:00Z"
    assert item["level"]["value"] == "123.000000"
    assert item["level"]["freshness"] == "fresh"
    assert item["level"]["quality"] == "unverified"
    assert item["data_mode"] == "live"
    without = next(s for s in body["results"] if s["external_id"] == UUID_C)
    assert without["level"] is None and without["longitude"] is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("search=beta", [UUID_B]),
        ("water=testfluss", [UUID_A, UUID_C]),
        ("freshness=stale", [UUID_B]),
        ("reference_state=high", [UUID_B]),
        ("freshness=fresh&reference_state=high", []),
        ("bbox=9,52,11,54", [UUID_B]),
        ("ordering=-name", [UUID_A, UUID_C, UUID_B]),
    ],
)
def test_station_filters(client, data, query, expected):
    body = client.get(f"{API}/hydrology/stations/?{query}").json()
    found = [s["external_id"] for s in body["results"]]
    assert (found if "ordering" in query else sorted(found)) == expected


@pytest.mark.parametrize(
    "path",
    [
        "stations/?freshness=gut",
        "stations/?ordering=secret",
        "stations/?bbox=1,2,3",
        "stations/?bbox=10,52,9,54",
        "stations/?bbox=nan,0,1,1",
        "stations/?bbox=-200,0,1,1",
        "stations/?search=%00",
        "stations.geojson?bbox=a,b,c,d",
        "stations.geojson?snapshot=../../x",
    ],
)
def test_invalid_parameters_give_400(client, data, path):
    response = client.get(f"{API}/hydrology/{path}")
    body = response.json()
    assert response.status_code == 400
    assert body["code"] == "invalid_request" and body["fields"]
    assert body["request_id"] == response["X-Request-ID"]


def test_page_size_is_limited_and_links_stay_local(client, data):
    body = client.get(f"{API}/hydrology/stations/?page_size=1").json()
    assert len(body["results"]) == 1
    assert body["next"].startswith("http://testserver/api/v1/")
    from apps.hydrology.api.views import MeasurementPagination, StationPagination

    assert (StationPagination.page_size, StationPagination.max_page_size) == (100, 500)
    assert MeasurementPagination.max_page_size == 5000


def test_station_detail(client, data):
    body = client.get(f"{API}/hydrology/stations/{data.station_id}/").json()
    assert {(s["code"], s["imported"]) for s in body["series"]} == {("W", True), ("Q", False)}
    assert body["change"]["span_seconds"] == 86400
    refs = next(s for s in body["series"] if s["code"] == "W")["references"]
    assert refs[1] == {
        "code": "MNW",
        "name": "MNW",
        "value": "50.000000",
        "unit": "cm",
        "validity": {"timespanStart": "1991"},
    }


def test_unknown_objects_and_routes_are_404(client, data):
    for path in (f"stations/{UUID_A}/", f"timeseries/{UUID_A}/measurements/", "gibtsnicht/"):
        response = client.get(f"{API}/hydrology/{path}")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
    other = TimeSeries.objects.filter(source_code="Q").first()
    assert client.get(f"{API}/hydrology/timeseries/{other.id}/measurements/").status_code == 404


def test_measurements_default_window_and_pagination(client, data):
    url = f"{API}/hydrology/timeseries/{data.id}/measurements/"
    body = client.get(url).json()
    assert body["start"] == "2026-01-14T12:00:00Z"
    assert body["unit"] == "cm"
    times = [m["measured_at"] for m in body["results"]]
    assert times == sorted(times)
    assert body["coverage"] == {"count": len(times), "expected": 96}

    collected, link = [], f"{url}?page_size=40"
    while link:
        page = client.get(link).json()
        assert len(page["results"]) <= 40
        collected += [m["measured_at"] for m in page["results"]]
        link = page["next"]
    assert collected == times


@pytest.mark.parametrize(
    "query",
    [
        "start=2026-01-01T00:00:00Z&end=2026-01-09T00:00:00Z",
        "start=2026-01-02T00:00:00Z&end=2026-01-01T00:00:00Z",
        "start=2026-01-01T00:00:00",
        "start=gestern",
        "start=2026-13-45T00:00:00Z",
        "end=0001-01-01T00:00:00Z",
    ],
)
def test_measurement_window_limits(client, data, query):
    response = client.get(f"{API}/hydrology/timeseries/{data.id}/measurements/?{query}")
    assert response.status_code == 400


def test_hourly_aggregates(client, data):
    url = f"{API}/hydrology/timeseries/{data.id}/aggregates/"
    query = "?start=2026-01-14T10:00:00Z&end=2026-01-14T11:59:00Z"
    body = client.get(url + query).json()
    assert body["results"][0] == {
        "start": "2026-01-14T10:00:00Z",
        "min": "100.000000",
        "max": "103.000000",
        "mean": "101.500000",
        "first": "100.000000",
        "last": "103.000000",
        "count": 4,
        "expected": 4,
        "condensed": False,
    }
    assert len(body["results"]) == 2
    # Angeschnittene Gruppen erwarten nur Werte innerhalb des Fensters.
    query = "?start=2026-01-14T10:30:00Z&end=2026-01-14T11:20:00Z"
    body = client.get(url + query).json()
    assert [(b["count"], b["expected"]) for b in body["results"]] == [(2, 2), (2, 2)]
    assert client.get(url + "?start=2025-01-01T00:00:00Z&resolution=day").status_code == 400
    assert client.get(url + "?start=2025-02-01T00:00:00Z").status_code == 400
    assert client.get(url + "?start=2025-02-01T00:00:00Z&resolution=day").status_code == 200


def test_daily_aggregates_follow_local_calendar_with_dst(client, data, monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(days=100))
    Measurement.objects.create(
        time_series=data,
        measured_at="2026-03-29T10:00:00Z",
        value=Decimal(1),
        first_received_at=NOW,
        last_changed_at=NOW,
    )
    query = "?start=2026-03-28T00:00:00Z&end=2026-03-30T00:00:00Z&resolution=day"
    body = client.get(f"{API}/hydrology/timeseries/{data.id}/aggregates/{query}").json()
    # Der Umstellungstag hat 23 Stunden und beginnt um 23:00 UTC des Vortags.
    assert body["results"][0]["start"] == "2026-03-28T23:00:00Z"
    assert body["results"][0]["expected"] == 23 * 4


def test_dashboard_and_map_share_one_snapshot(client, data):
    body = client.get(f"{API}/hydrology/dashboard/").json()
    assert body["counts"]["total"] == 2
    assert body["data_mode"] == "live"
    assert body["source"]["license_name"] == "DL-DE-Zero-2.0"
    assert body["history"] == {"expected": 2, "ready": 2, "complete": True}
    assert body["rankings"]["rising"][0]["change"]["span_seconds"] == 86400
    geo = client.get(f"{API}/hydrology/stations.geojson?snapshot={body['snapshot_id']}").json()
    assert geo["snapshot_id"] == body["snapshot_id"]
    assert geo["features"][0]["geometry"]["coordinates"] in ([7.0, 51.0], [10.0, 53.0])
    assert "history" not in str(geo["features"][0])


def test_geojson_refuses_instead_of_truncating(client, data, monkeypatch):
    monkeypatch.setattr("apps.hydrology.api.views.MAX_FEATURES", 1)
    assert client.get(f"{API}/hydrology/stations.geojson").status_code == 400
    small = client.get(f"{API}/hydrology/stations.geojson?bbox=9,52,11,54")
    assert len(small.json()["features"]) == 1


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_anonymous_writes_are_refused(client, data, method):
    for path in ("hydrology/stations/", "hydrology/dashboard/", "status/", "dashboards/"):
        assert getattr(client, method)(f"{API}/{path}").status_code in (403, 405)


def test_views_never_call_the_source(client, data, upstream):
    before = len(upstream.requests)
    for path in ("hydrology/dashboard/", "hydrology/stations.geojson", "status/", "dashboards/"):
        assert client.get(f"{API}/{path}").status_code == 200
    assert len(upstream.requests) == before


def test_empty_database_is_an_explicit_initial_state(client, db):
    body = client.get(f"{API}/hydrology/dashboard/").json()
    assert body["system_state"] == "initial"
    assert body["counts"]["total"] == 0
    assert body["focus"] == []


def test_dashboard_catalog_shows_only_active(client, db):
    assert client.get(f"{API}/dashboards/").json()["results"][0]["slug"] == "pegel"
    DashboardConfiguration.objects.update(active=False)
    assert client.get(f"{API}/dashboards/").json()["results"] == []


def test_database_outage_is_503_without_details(client, db, monkeypatch):
    def broken():
        raise OperationalError("host=intern password=geheim")

    monkeypatch.setattr(snapshot, "get_snapshot", broken)
    response = client.get(f"{API}/hydrology/dashboard/")
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
    assert "geheim" not in response.content.decode()


def test_throttling_uses_error_format(client, db, monkeypatch):
    from rest_framework.throttling import AnonRateThrottle

    monkeypatch.setattr(AnonRateThrottle, "THROTTLE_RATES", {"anon": "1/min"})
    client.get(f"{API}/status/")
    response = client.get(f"{API}/status/")
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"
    assert "Retry-After" in response


def test_health(client, db, monkeypatch):
    assert client.get("/health/live/").json() == {"status": "ok"}
    assert client.get("/health/ready/").json()["database"] == "ok"
    from django.db import connection

    def broken():
        raise OperationalError("geheim")

    with monkeypatch.context() as patch:
        patch.setattr(connection, "cursor", broken)
        response = client.get("/health/ready/")
    assert response.status_code == 503
    assert "geheim" not in response.content.decode()
    assert client.get("/health/live/").status_code == 200


def test_cache_outage_is_tolerated(settings):
    from apps.core.cache import ResilientRedisCache

    broken = ResilientRedisCache("redis://127.0.0.1:1/0", {})
    assert broken.get("x", "ersatz") == "ersatz"
    broken.set("x", 1)
    broken.delete("x")
    assert broken.add("x", 1) is False


def test_schema_and_docs(client, db):
    assert client.get("/api/schema/").status_code == 200
    assert client.get("/api/docs/").status_code == 200


ADMIN_PAGES = [
    "datasources_datasource",
    "datasources_importrun",
    "hydrology_station",
    "hydrology_timeseries",
    "hydrology_measurement",
    "hydrology_measurementrevision",
    "hydrology_referencevalue",
    "hydrology_historygap",
    "hydrology_waterbody",
    "dashboards_dashboardconfiguration",
]


@pytest.mark.parametrize("name", ADMIN_PAGES)
def test_admin_pages(admin_client, client, data, name):
    url = reverse(f"admin:{name}_changelist")
    assert admin_client.get(url).status_code == 200
    client.logout()
    assert client.get(url).status_code == 302


def test_admin_detail_and_manual_tide(admin_client, data):
    row = data.station
    url = reverse("admin:hydrology_station_change", args=[row.pk])
    assert admin_client.get(url).status_code == 200
    form = {
        "tidal_classification": "tidal",
        "tidal_source": "geprüft",
        "series-TOTAL_FORMS": 0,
        "series-INITIAL_FORMS": 0,
    }
    assert admin_client.post(url, form).status_code == 302
    row.refresh_from_db()
    assert (row.tidal_classification, row.tidal_manual) == ("tidal", True)
    measurement = Measurement.objects.first()
    page = reverse("admin:hydrology_measurement_change", args=[measurement.pk])
    assert admin_client.get(page).status_code == 200
    assert admin_client.post(page, {"value": 1}).status_code == 403


def test_no_default_accounts(db):
    assert not get_user_model().objects.exists()


def test_commands_validate_and_report(db, data):
    with pytest.raises(CommandError, match="hours"):
        call_command("backfill_pegelonline", hours=721)
    with pytest.raises(CommandError, match="DATA_MODE=demo"):
        call_command("load_demo_data")
    out = StringIO()
    # Eine von zwei Reihen ist frisch; die Läufe liegen in der realen Zeit und sind "ok".
    call_command("check_data_freshness", stdout=out)
    assert "frisch 1, alt 1" in out.getvalue()
    with pytest.raises(CommandError, match="Zu wenige"):
        call_command("check_data_freshness", min_fresh_percent=90, stdout=out)
