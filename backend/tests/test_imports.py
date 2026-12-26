import threading
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from django.core.exceptions import ValidationError
from django.db import DataError, IntegrityError, connection, transaction
from django.utils import timezone

from apps.datasources.adapters.contracts import SourceRateLimited
from apps.datasources.models import HttpValidator, ImportRun
from apps.datasources.services.locks import LockHeld, job_lock
from apps.datasources.services.runs import record_run
from apps.hydrology.models import (
    HistoryGap,
    Measurement,
    MeasurementRevision,
    ReferenceValue,
    Station,
    TimeSeries,
)
from apps.hydrology.services import catalog, current, history

from .helpers import NOW, UUID_A, UUID_B, UUID_C, points, reference, series, station
from .helpers import current as cur


def fetch(source, adapter, now=NOW):
    return current.fetch_current(source, adapter, now=now)


def reconcile(source, adapter, now=NOW, **kwargs):
    return history.run_history(source, adapter, clock=lambda: now, only_due=False, **kwargs)


def values(row):
    return [
        float(v) for v in row.measurements.order_by("measured_at").values_list("value", flat=True)
    ]


# --- Katalog -------------------------------------------------------------------------


def test_catalog_is_idempotent(source, upstream, adapter):
    upstream.stations = [
        station(ts=[series(), series("Q", unit="m³/s")]),
        station(UUID_B, "OHNE ORT", lon=None),
    ]
    for _ in range(2):
        run = catalog.sync_catalog(source, adapter, now=NOW)
        assert run.status == "succeeded"
    assert Station.objects.count() == 2
    assert TimeSeries.objects.count() == 3
    a = Station.objects.get(external_id=UUID_A)
    assert (a.location.x, a.location.y, a.location.srid) == (7.0, 51.0, 4326)
    assert Station.objects.get(external_id=UUID_B).location is None
    assert TimeSeries.objects.get(source_code="Q").source_unit == "m³/s"


def test_catalog_not_modified(source, upstream, adapter):
    upstream.stations, upstream.etag = [station()], '"1"'
    catalog.sync_catalog(source, adapter, now=NOW)
    run = catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=1))
    assert run.counts == {"not_modified": 1, "stations_deactivated": 0}
    assert Station.objects.get().last_seen_at == NOW + timedelta(days=1)


def test_missing_station_is_kept_and_deactivated_late(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.stations = [station()]
    catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=1))
    assert Station.objects.filter(active=True).count() == 2
    catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=8))
    assert list(Station.objects.filter(active=False).values_list("external_id")) == [(UUID_B,)]


def test_incomplete_catalog_deactivates_nothing_and_stores_no_etag(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.stations, upstream.etag = [station(), {"uuid": UUID_B}], '"2"'
    run = catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=30))
    assert run.status == "partial"
    assert Station.objects.filter(active=True).count() == 2
    assert not HttpValidator.objects.exists()


def test_reference_versions_are_appended(source, upstream, adapter):
    def sync(value, start):
        refs = [reference("MHW", value, timespanStart=start)]
        upstream.stations = [station(ts=[series(characteristicValues=refs)])]
        catalog.sync_catalog(source, adapter, now=NOW)

    sync(400.0, "1991")
    sync(400.0, "1991")
    sync(410.0, "2001")
    rows = ReferenceValue.objects.order_by("id")
    assert [(r.value, r.active, r.validity) for r in rows] == [
        (Decimal(400), False, {"timespanStart": "1991"}),
        (Decimal(410), True, {"timespanStart": "2001"}),
    ]
    sync(400.0, "1991")
    assert ReferenceValue.objects.get(active=True).value == 400


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        (["MThw", "MTnw"], "tidal"),
        (["MNW", "MHW"], "inland"),
        (["M_I"], "unknown"),
        ([], "unknown"),
    ],
)
def test_tidal_classification_uses_reference_kinds(source, upstream, adapter, codes, expected):
    refs = [reference(code, 1.0) for code in codes]
    upstream.stations = [station(ts=[series(characteristicValues=refs)])]
    catalog.sync_catalog(source, adapter, now=NOW)
    assert Station.objects.get().tidal_classification == expected


def test_manual_tidal_classification_survives(source, upstream, adapter, loaded):
    Station.objects.update(tidal_classification="tidal", tidal_manual=True)
    catalog.sync_catalog(source, adapter, now=NOW)
    assert Station.objects.get().tidal_classification == "tidal"


def test_empty_catalog_is_an_error_and_changes_nothing(source, upstream, adapter, loaded):
    upstream.stations = []
    run = catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=30))
    assert run.status == "failed"
    assert Station.objects.get().active


def test_first_absence_after_long_pause_does_not_deactivate(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.stations = [station()]
    catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=30))
    assert Station.objects.filter(active=True).count() == 2
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=31))
    assert not Station.objects.exclude(missing_since=None).exists()


def test_shrunken_catalog_does_not_deactivate_most_stations(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B"), station(UUID_C, "C")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.stations = [station()]
    catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=1))
    run = catalog.sync_catalog(source, adapter, now=NOW + timedelta(days=9))
    assert run.status == "partial"
    assert Station.objects.filter(active=True).count() == 3


# --- Aktuelle Werte ------------------------------------------------------------------


def test_current_repeated_without_duplicates(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    first = fetch(source, adapter)
    second = fetch(source, adapter)
    assert first.counts["created"] == 1
    assert (second.counts["created"], second.counts["unchanged"]) == (0, 1)
    assert Measurement.objects.count() == 1
    assert MeasurementRevision.objects.count() == 0
    loaded.refresh_from_db()
    assert (loaded.latest_value, loaded.latest_observed_at) == (231, NOW)
    # Der Sammelwert sagt nichts über die Historie aus.
    assert loaded.history_reconciled_until is None


def test_current_correction_creates_revision(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    fetch(source, adapter)
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=229.0, mnw="low"))])]
    run = fetch(source, adapter)
    revision = MeasurementRevision.objects.get()
    assert (revision.old_value, revision.new_value) == (231, 229)
    assert revision.old_metadata["stateMnwMhw"] == "normal"
    assert revision.import_run == run
    loaded.refresh_from_db()
    assert (loaded.latest_value, loaded.state_mnw_mhw) == (229, "low")


def test_older_current_value_does_not_reset_latest(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    fetch(source, adapter)
    earlier = NOW - timedelta(hours=1)
    upstream.stations = [station(ts=[series(currentMeasurement=cur(earlier, 200.0, "high"))])]
    fetch(source, adapter)
    loaded.refresh_from_db()
    assert (loaded.latest_value, loaded.latest_observed_at) == (231, NOW)
    assert loaded.state_mnw_mhw == "normal"
    assert Measurement.objects.count() == 2


def test_null_and_future_values_are_not_stored(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    fetch(source, adapter)
    later = NOW + timedelta(minutes=15)
    upstream.stations = [station(ts=[series(currentMeasurement=cur(later, None))])]
    assert fetch(source, adapter, later).counts["null_values"] == 1
    future = NOW + timedelta(hours=2)
    upstream.stations = [station(ts=[series(currentMeasurement=cur(future, 999.0))])]
    run = fetch(source, adapter, later)
    assert run.status == "failed"  # kein einziger brauchbarer Wert
    assert run.counts["quarantined_future"] == 1
    loaded.refresh_from_db()
    assert loaded.latest_value == 231


def test_partial_current_import_keeps_other_stations(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B"), station(UUID_C, "C")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.stations = [
        station(ts=[series(currentMeasurement=cur(value=1.0))]),
        station(UUID_B, "B", ts=[series(currentMeasurement=cur("2026-01-15T12:00:00", 2.0))]),
        station(UUID_C, "C", ts=[series(currentMeasurement=cur(value=3.0))]),
    ]
    run = fetch(source, adapter)
    assert run.status == "partial"
    assert run.counts["without_current"] == 1
    assert sorted(Measurement.objects.values_list("value", flat=True)) == [1, 3]


def test_old_current_value_does_not_load_the_archive(source, upstream, adapter, monkeypatch):
    """Regression: Ein Wochen alter Sammelwert zog das Archiv aller Reihen in den Speicher."""
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.history[UUID_A] = points(NOW - timedelta(hours=40), [1.0] * 160)
    reconcile(source, adapter)
    upstream.stations = [
        station(ts=[series(currentMeasurement=cur(value=1.0))]),
        station(UUID_B, "B", ts=[series(currentMeasurement=cur(NOW - timedelta(days=60)))]),
    ]
    loaded_rows = []
    original = Measurement.from_db.__func__

    def counting(cls, *args):
        loaded_rows.append(1)
        return original(cls, *args)

    monkeypatch.setattr(Measurement, "from_db", classmethod(counting))
    run = fetch(source, adapter)
    assert run.counts["created"] == 2
    assert len(loaded_rows) <= 2


def test_response_without_usable_values_is_no_success(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur("15.01.2026 12:00"))])]
    assert fetch(source, adapter).status == "failed"
    upstream.stations = []
    assert fetch(source, adapter).status == "failed"


def test_one_unsaveable_series_does_not_block_its_chunk(
    source, upstream, adapter, loaded, monkeypatch
):
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    broken = TimeSeries.objects.get(station__external_id=UUID_B).id
    original = current.store

    def store(items, **kwargs):
        original(items, **kwargs)
        if any(item.id == broken for item, _ in items):
            raise DataError("numeric field overflow")

    monkeypatch.setattr(current, "store", store)
    upstream.stations = [
        station(ts=[series(currentMeasurement=cur(value=1.0))]),
        station(UUID_B, "B", ts=[series(currentMeasurement=cur(value=2.0))]),
    ]
    run = fetch(source, adapter)
    assert (run.status, run.counts["created"], run.error_count) == ("partial", 1, 1)
    assert Measurement.objects.get().value == 1


def test_unknown_station_waits_for_catalog(source, upstream, adapter, loaded):
    upstream.etag = '"n"'
    upstream.stations = [station(UUID_B, "NEU", ts=[series(currentMeasurement=cur())])]
    run = fetch(source, adapter)
    assert run.counts["not_in_catalog"] == 1
    # Ohne vollständige Übernahme darf kein 304 die Werte später verdecken.
    assert not HttpValidator.objects.filter(resource="current").exists()


def test_unit_change_blocks_series(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    fetch(source, adapter)
    later = NOW + timedelta(minutes=15)
    upstream.stations = [station(ts=[series(unit="m", currentMeasurement=cur(later, 2.3))])]
    assert fetch(source, adapter, later).status == "failed"
    loaded.refresh_from_db()
    assert (loaded.source_unit, loaded.unit_conflict, loaded.latest_value) == ("cm", "m", 231)
    assert Measurement.objects.count() == 1
    assert not history.candidates(source).exists()


def test_source_failure_is_recorded_and_keeps_values(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=231.0))])]
    fetch(source, adapter)
    upstream.failures = [httpx.ConnectError("x")] * 4
    assert fetch(source, adapter).status == "failed"
    loaded.refresh_from_db()
    assert loaded.latest_value == 231


def test_parallel_job_is_rejected(source, adapter, loaded):
    with job_lock("pegelonline:current", timedelta(minutes=1)), pytest.raises(LockHeld):
        fetch(source, adapter)
    assert not ImportRun.objects.filter(job="current").exists()


# --- Historie ------------------------------------------------------------------------


def test_backfill_loads_gaps_behind_latest_value(source, upstream, adapter, loaded):
    upstream.stations = [station(ts=[series(currentMeasurement=cur(value=5.0))])]
    fetch(source, adapter)
    upstream.history[UUID_A] = points(NOW - timedelta(minutes=60), [1.0, 2.0, 3.0, 4.0, 5.0])
    run = reconcile(source, adapter)
    assert (run.counts["created"], run.counts["unchanged"]) == (4, 1)
    loaded.refresh_from_db()
    assert values(loaded) == [1, 2, 3, 4, 5]
    assert loaded.history_reconciled_from == NOW - timedelta(hours=48)
    assert loaded.history_reconciled_until == NOW
    assert loaded.state_mnw_mhw == "normal"


def test_overlap_finds_late_and_corrected_values(source, upstream, adapter, loaded):
    upstream.history[UUID_A] = points(NOW - timedelta(minutes=45), [1.0, 2.0])
    reconcile(source, adapter)
    upstream.history[UUID_A] = points(NOW - timedelta(minutes=45), [1.0, 9.0, 3.0, 4.0])
    later = NOW + timedelta(hours=1)
    run = reconcile(source, adapter, later)
    request = upstream.requests[-1]
    assert request.url.params["start"] == (NOW - timedelta(hours=24)).isoformat()
    assert (run.counts["created"], run.counts["corrected"]) == (2, 1)
    assert values(loaded) == [1, 9, 3, 4]
    assert MeasurementRevision.objects.get().old_value == 2


def test_cursor_stays_after_failure_and_partial_window(source, upstream, adapter, loaded):
    upstream.history[UUID_A] = points(NOW, [1.0])
    reconcile(source, adapter)
    later = NOW + timedelta(hours=1)
    upstream.failures = [httpx.Response(404)]
    assert reconcile(source, adapter, later).status == "partial"
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until == NOW
    assert loaded.history_checked_at == later
    assert "404" in loaded.history_error

    upstream.history[UUID_A] = [*points(NOW, [1.0, 2.0]), {"timestamp": "kaputt", "value": 1}]
    reconcile(source, adapter, later)
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until == NOW
    assert values(loaded) == [1, 2]


def test_cursor_rolls_back_with_values(source, upstream, adapter, loaded, monkeypatch):
    upstream.history[UUID_A] = points(NOW, [1.0])

    def crash(*args):
        raise RuntimeError("Absturz nach dem Speichern")

    with monkeypatch.context() as patch:
        patch.setattr(history, "_advance_cursor", crash)
        with pytest.raises(RuntimeError):
            reconcile(source, adapter)
    assert not Measurement.objects.exists()
    reconcile(source, adapter)
    loaded.refresh_from_db()
    assert values(loaded) == [1]
    assert loaded.history_reconciled_until == NOW


def test_empty_window_is_a_successful_check_without_values(source, adapter, loaded):
    run = reconcile(source, adapter)
    assert run.status == "succeeded"
    assert run.counts["empty_windows"] == 1
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until == NOW
    assert loaded.latest_observed_at is None


def test_outage_beyond_source_limit_records_gap(source, upstream, adapter, loaded):
    reconcile(source, adapter)
    later = NOW + timedelta(days=40)
    run = reconcile(source, adapter, later)
    assert run.status == "partial"
    gap = HistoryGap.objects.get()
    assert (gap.start, gap.end) == (NOW, later - timedelta(days=30))
    loaded.refresh_from_db()
    assert loaded.history_reconciled_from == later - timedelta(days=30)
    assert upstream.requests[-1].url.params["start"] == gap.end.isoformat()


def test_short_backfill_does_not_skip_an_outage(source, adapter, loaded):
    reconcile(source, adapter)
    later = NOW + timedelta(hours=10)
    reconcile(source, adapter, later, hours=2)
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until == NOW
    reconcile(source, adapter, later)
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until == later


def test_short_first_backfill_keeps_the_initial_window_due(source, upstream, adapter, loaded):
    reconcile(source, adapter, hours=1)
    loaded.refresh_from_db()
    assert loaded.history_reconciled_until is None
    reconcile(source, adapter)
    assert upstream.requests[-1].url.params["start"] == (NOW - timedelta(hours=48)).isoformat()


def test_rate_limit_pause_keeps_series_due(source, adapter, loaded, monkeypatch):
    def paused(*args):
        raise SourceRateLimited("Pause")

    monkeypatch.setattr(adapter, "fetch_window", paused)
    assert reconcile(source, adapter).status == "failed"
    loaded.refresh_from_db()
    assert loaded.history_checked_at is None


def test_parallel_manual_run_is_not_marked_interrupted(source, adapter, loaded):
    for minutes, expected in ((1, "running"), (30, "interrupted")):
        run = ImportRun.objects.create(
            source=source,
            job="history",
            status="running",
            started_at=timezone.now() - timedelta(minutes=minutes),
        )
        reconcile(source, adapter)
        run.refresh_from_db()
        assert run.status == expected


def test_run_stops_after_repeated_outage(source, upstream, adapter):
    upstream.stations = [station(f"00000000-0000-4000-8000-{i:012d}", f"S{i}") for i in range(6)]
    catalog.sync_catalog(source, adapter, now=NOW)
    before = len(upstream.requests)
    upstream.failures = [httpx.ConnectError("x")] * 100
    run = reconcile(source, adapter)
    assert run.status == "failed"
    assert len(upstream.requests) - before == 3 * 4


def test_one_failing_series_does_not_stop_others(source, upstream, adapter):
    upstream.stations = [station(), station(UUID_B, "B")]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.history = {UUID_A: httpx.Response(404), UUID_B: points(NOW, [7.0])}
    run = reconcile(source, adapter)
    assert run.status == "partial"
    assert run.counts["series"] == 1
    assert Measurement.objects.get().value == 7


def test_due_series_prefer_focus_and_never_checked(source, upstream, adapter):
    from apps.dashboards.models import DashboardConfiguration

    upstream.stations = [station(), station(UUID_B, "B"), station(UUID_C, "C")]
    catalog.sync_catalog(source, adapter, now=NOW)
    DashboardConfiguration.objects.update(focus_external_ids=[UUID_C])
    checked = TimeSeries.objects.get(station__external_id=UUID_A)
    checked.history_checked_at = NOW - timedelta(hours=2)
    checked.save()
    due = history.prioritized(history.due_series(source, NOW), None)
    assert [s.station.external_id for s in due] == [UUID_C, UUID_B, UUID_A]
    checked.history_checked_at = NOW - timedelta(minutes=10)
    checked.save()
    assert checked not in history.due_series(source, NOW)


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_parallel_imports_of_one_series_create_no_duplicates(upstream, adapter):
    """Manueller und geplanter Abruf derselben Reihe gleichzeitig."""
    from importlib import import_module

    from django.apps import apps

    from apps.datasources.models import DataSource

    # TransactionTestCase leert Tabellen; Stammdaten daher bei Bedarf neu anlegen.
    import_module("apps.datasources.migrations.0002_seed_sources").forwards(apps, None)
    source = DataSource.objects.get(slug="pegelonline")
    upstream.stations = [station()]
    catalog.sync_catalog(source, adapter, now=NOW)
    upstream.history[UUID_A] = points(NOW - timedelta(hours=10), [float(i) for i in range(40)])
    row = TimeSeries.objects.select_related("station").get()
    barrier, errors = threading.Barrier(4), []

    def work():
        try:
            barrier.wait()
            with record_run(source, "history") as run:
                history.reconcile_series(row, adapter, run=run, now=NOW)
        except Exception as exc:
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert Measurement.objects.count() == 40


# --- Datenbankregeln -----------------------------------------------------------------


def test_database_rejects_duplicate_measurements(loaded):
    data = {"value": 1, "first_received_at": NOW, "last_changed_at": NOW, "measured_at": NOW}
    Measurement.objects.create(time_series=loaded, **data)
    with pytest.raises(IntegrityError), transaction.atomic():
        Measurement.objects.create(time_series=loaded, **data)


def test_focus_configuration_is_validated(db):
    from apps.dashboards.models import DashboardConfiguration

    config = DashboardConfiguration.objects.get(slug="pegel")
    config.full_clean()
    for bad in (["keine-uuid"], [UUID_A, UUID_A], "text", [UUID_A] * 21):
        config.focus_external_ids = bad
        with pytest.raises(ValidationError):
            config.full_clean()
