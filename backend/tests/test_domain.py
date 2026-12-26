"""Frische, Referenzlage, 24-h-Änderung, Fälligkeit und Snapshot."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.core import clock
from apps.dashboards.models import DashboardConfiguration
from apps.datasources.models import DataSource, Heartbeat, ImportRun
from apps.hydrology import tasks
from apps.hydrology.models import Measurement, MeasurementParameter, Station, TimeSeries
from apps.hydrology.services import demo, jobs, snapshot, status
from apps.hydrology.services.changes import changes_24h
from apps.hydrology.services.sources import ImportsDisabled
from apps.hydrology.services.states import fresh_until, quality, water_level_series

from .helpers import NOW

DAY = timedelta(hours=24)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def make(source):
    parameter, _ = MeasurementParameter.objects.get_or_create(code="W", defaults={"name": "W"})
    counter = iter(range(1, 1000))

    def build(values=(), *, name=None, interval=15, unit="cm", state="", tidal="inland", **extra):
        """values: Paare (Minuten vor NOW, Wert)."""
        number = next(counter)
        station = Station.objects.create(
            source=source,
            external_id=f"00000000-0000-4000-8000-{number:012d}",
            shortname=name or f"S{number:03d}",
            tidal_classification=tidal,
            first_seen_at=NOW,
            last_seen_at=NOW,
        )
        latest = min(values, default=None)
        observed = NOW - timedelta(minutes=latest[0]) if latest else None
        row = TimeSeries.objects.create(
            station=station,
            parameter=parameter,
            source_code="W",
            source_unit=unit,
            equidistance_minutes=interval,
            latest_observed_at=observed,
            latest_value=latest[1] if latest else None,
            source_state_at=observed,
            state_mnw_mhw=state,
            **extra,
        )
        Measurement.objects.bulk_create(
            Measurement(
                time_series=row,
                measured_at=NOW - timedelta(minutes=minutes),
                value=Decimal(str(value)),
                first_received_at=NOW,
                last_changed_at=NOW,
            )
            for minutes, value in values
        )
        return row

    return build


def only():
    return water_level_series(NOW).get()


# --- Zustände ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("interval", "age", "expected"),
    [
        (1, 30, "fresh"),
        (1, 31, "stale"),
        (15, 45, "fresh"),
        (15, 46, "stale"),
        (None, 60, "fresh"),
        (None, 61, "stale"),
    ],
)
def test_freshness_limits(make, interval, age, expected):
    make([(age, 1)], interval=interval)
    row = only()
    assert row.freshness == expected
    assert (fresh_until(row) >= NOW) is (expected == "fresh")


def test_series_without_value_is_unknown_and_missing(make):
    make()
    row = only()
    assert (row.freshness, quality(row), row.latest_value) == ("unknown", "missing", None)


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("low", "low"),
        ("normal", "normal"),
        ("high", "high"),
        ("unknown", "unknown"),
        ("commented", "unknown"),
        ("out-dated", "unknown"),
        ("zukunft", "unknown"),
        ("", "unknown"),
    ],
)
def test_reference_state_is_defensive(make, state, expected):
    make([(0, 1)], state=state)
    assert only().reference_state == expected


def test_reference_state_expires_when_value_moves_on(make):
    row = make([(0, 1)], state="high")
    row.source_state_at = NOW - timedelta(minutes=31)
    row.save()
    assert only().reference_state == "unknown"


def test_dimensions_are_independent(make):
    """Alt, gestört und über MHW schließen sich nicht aus."""
    make([(600, 5)], state="high", source_comment={"short": "Störung", "long": ""})
    row = only()
    assert (row.freshness, row.reference_state, quality(row)) == ("stale", "high", "disturbed")


# --- 24-h-Änderung -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("interval", "offset", "found"),
    [
        (15, 30, True),  # zwei Intervalle
        (15, 31, False),
        (1, 2, True),
        (1, 3, False),
        (60, 60, True),  # Obergrenze 60 Minuten
        (60, 61, False),
        (None, 30, True),
        (None, 31, False),
    ],
)
def test_change_tolerance(make, interval, offset, found):
    row = make([(0, 110), (1440 + offset, 100)], interval=interval)
    result = changes_24h(water_level_series(NOW))
    assert (row.id in result) is found
    if found:
        assert result[row.id].difference == 10
        assert result[row.id].span_seconds == 86400 + offset * 60


def test_change_prefers_nearest_then_earlier_base(make):
    row = make([(0, 110), (1440 - 5, 1), (1440 + 5, 2), (1440 + 20, 3)])
    change = changes_24h(water_level_series(NOW))[row.id]
    assert change.from_value == 2


def test_change_needs_fresh_value_and_base(make):
    make([(0, 110)])
    make([(50, 110), (1490, 100)])
    assert changes_24h(water_level_series(NOW)) == {}


def test_change_keeps_unit_and_negative_levels(make):
    row = make([(0, "-0.25"), (1440, "0.5")], unit="m+NN")
    change = changes_24h(water_level_series(NOW))[row.id]
    assert (change.difference, change.unit, change.centimetres) == (Decimal("-0.75"), "m+NN", -75)


# --- Snapshot ------------------------------------------------------------------------


def names(entries):
    return [entry["station"]["name"] for entry in entries]


def test_rankings_separate_tidal_and_skip_unsuitable(make):
    make([(0, 120), (1440, 100)], name="PLUS20")
    make([(0, "1.5"), (1440, "1.0")], name="PLUS50", unit="m+NN")
    make([(0, 120), (1440, 100)], name="UNGEKLÄRT", tidal="unknown")
    make([(0, 70), (1440, 100)], name="MINUS30")
    make([(0, 100), (1440, 100)], name="GLEICH")
    make([(0, 400), (1440, 100)], name="TIDE", tidal="tidal")
    make([(0, 900), (1440, 100)], name="DEFEKT", source_comment={"short": "x", "long": ""})
    make([(0, 900), (1440, 100)], name="FREMD", unit="Faden")
    make([(0, 100)], name="NEU")
    data, _ = snapshot.build()
    assert names(data["rankings"]["rising"]) == ["PLUS50", "PLUS20"]
    assert names(data["rankings"]["falling"]) == ["MINUS30"]
    assert names(data["rankings"]["tidal"]) == ["TIDE", "UNGEKLÄRT"]
    assert data["trend_counts"] == {"rising": 3, "steady": 1, "falling": 1}
    assert data["counts"]["with_change"] == 8


def test_snapshot_counts_and_states(make):
    make([(0, 1)], state="high")
    make([(600, 1)], state="high")
    make()
    data, features = snapshot.build()
    counts = data["counts"]
    assert (counts["total"], counts["fresh"], counts["stale"], counts["unknown"]) == (3, 1, 1, 1)
    # Alte Werte zählen nicht zur aktuellen Lage.
    assert data["reference_counts"]["high"] == 1
    assert features["without_location"] == 3
    assert data["system_state"] == "initial"


def test_focus_order_and_fallback(make):
    a = make([(0, 1), (1440, 0)], name="A")
    b = make([(600, 1)], name="B")
    DashboardConfiguration.objects.update(
        focus_external_ids=[b.station.external_id, a.station.external_id]
    )
    data, _ = snapshot.build()
    assert [(f["station"]["name"], f["suitable"]) for f in data["focus"]] == [
        ("B", False),
        ("A", True),
    ]
    DashboardConfiguration.objects.update(focus_external_ids=[])
    data, _ = snapshot.build()
    assert names(data["focus"]) == ["A"]


def test_snapshot_query_count_does_not_grow(make, django_assert_num_queries):
    for _ in range(30):
        make([(0, 1), (1440, 0)])
    with django_assert_num_queries(8):
        snapshot.build()


def test_map_matches_requested_snapshot(make, monkeypatch):
    make([(0, 1)])
    first = snapshot.get_snapshot()
    make([(0, 2)])
    cache.delete("hydrology:snapshot")
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(seconds=30))
    second = snapshot.get_snapshot()
    assert (first["counts"]["total"], second["counts"]["total"]) == (1, 2)
    assert snapshot.get_features(first["snapshot_id"])["snapshot_id"] == first["snapshot_id"]
    assert snapshot.get_features(None)["snapshot_id"] == second["snapshot_id"]
    assert snapshot.get_features("abgelaufen")["snapshot_id"] == second["snapshot_id"]


# --- Fälligkeit und Importzustand ----------------------------------------------------


def run_at(source, job, minutes, state="succeeded"):
    at = NOW - timedelta(minutes=minutes)
    ImportRun.objects.create(source=source, job=job, status=state, started_at=at, finished_at=at)


def test_due_jobs_follow_database_state(source, make):
    assert jobs.due_jobs(NOW) == ["catalog"]
    assert Heartbeat.objects.get().beat_at == NOW
    run_at(source, "catalog", 10)
    make()
    assert jobs.due_jobs(NOW) == ["current", "history"]
    run_at(source, "current", 4)
    TimeSeries.objects.update(history_checked_at=NOW - timedelta(minutes=59))
    assert jobs.due_jobs(NOW) == []
    assert jobs.due_jobs(NOW + timedelta(minutes=1)) == ["current", "history"]


def test_failed_catalog_is_retried_with_delay(source):
    run_at(source, "catalog", 5, "failed")
    assert jobs.due_jobs(NOW) == []
    assert jobs.due_jobs(NOW + timedelta(minutes=5)) == ["catalog"]


def test_failed_history_is_retried_with_delay(source, make):
    make()
    run_at(source, "catalog", 10)
    run_at(source, "current", 1)
    run_at(source, "history", 5, "failed")
    assert jobs.due_jobs(NOW) == []
    assert jobs.due_jobs(NOW + timedelta(minutes=5)) == ["current", "history"]


def test_imports_respect_switches(source, settings):
    settings.PEGELONLINE = {**settings.PEGELONLINE, "ENABLED": False}
    assert jobs.due_jobs(NOW) == []
    settings.PEGELONLINE = {**settings.PEGELONLINE, "ENABLED": True}
    DataSource.objects.filter(slug="pegelonline").update(enabled=False)
    with pytest.raises(ImportsDisabled):
        jobs.fetch_current()
    assert tasks.fetch_current() is None


def test_tick_enqueues_due_jobs(source, monkeypatch):
    sent = []
    monkeypatch.setattr(tasks.sync_catalog, "apply_async", lambda **kw: sent.append(kw))
    tasks.tick()
    assert sent == [{"expires": 55}]


def test_job_states(source):
    run_at(source, "catalog", 60)
    run_at(source, "current", 20)
    run_at(source, "history", 60)
    run_at(source, "history", 5, "failed")
    states = {job: value["state"] for job, value in status.job_states(NOW).items()}
    assert states == {"catalog": "ok", "current": "delayed", "history": "failing"}


def test_system_state_progress(source, make):
    row = make([(0, 1)])

    def state():
        return status.system_state(status.job_states(NOW), status.history_coverage(NOW))

    assert state() == "initial"
    run_at(source, "current", 1)
    assert state() == "building"
    row.history_reconciled_from, row.history_reconciled_until = NOW - 2 * DAY, NOW
    row.save()
    assert state() == "ok"
    # Ein seit Stunden stehender Abgleich darf nicht als vollständig gelten.
    row.history_reconciled_until = NOW - timedelta(hours=7)
    row.save()
    run_at(source, "history", 1, "failed")
    assert state() == "degraded"
    row.history_reconciled_until = NOW
    row.save()
    assert state() == "ok"
    run_at(source, "current", 0, "failed")
    assert state() == "degraded"


# --- Demo-Trennung -------------------------------------------------------------------


def test_demo_and_live_never_mix(make, settings):
    make([(0, 1)], name="LIVE")
    with pytest.raises(ImportsDisabled):
        demo.load(NOW)
    settings.DATA_MODE = "demo"
    count = demo.load(NOW)
    assert demo.load(NOW) == count
    assert water_level_series(NOW).count() == count
    assert not water_level_series(NOW).filter(station__shortname="LIVE").exists()
    data, _ = snapshot.build()
    assert data["data_mode"] == "demo"
    assert "fiktiv" in data["source"]["name"]
    for job in (jobs.sync_catalog, jobs.fetch_current, jobs.reconcile):
        with pytest.raises(ImportsDisabled):
            job()
    settings.DATA_MODE = "live"
    assert water_level_series(NOW).get().station.shortname == "LIVE"


def test_fixed_clock_is_demo_only(monkeypatch, settings):
    monkeypatch.undo()
    settings.DEMO_FIXED_NOW = NOW
    settings.DATA_MODE = "live"
    assert abs(clock.now() - timezone.now()) < timedelta(seconds=5)


def test_defaults_match_contract():
    config = settings.PEGELONLINE
    assert config["REQUESTS_PER_MINUTE"] <= 30
    assert config["MAX_CONCURRENCY"] <= 2
    assert config["HISTORY_LIMIT_DAYS"] <= 30
