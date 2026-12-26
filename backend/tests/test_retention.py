"""Verdichtung und Löschung: geprüft, begrenzt, fortsetzbar und nur nach Freigabe."""

import threading
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.utils import timezone

from apps.control.models import AuditEvent
from apps.datasources.adapters.contracts import MeasurementRecord
from apps.datasources.models import ImportRun
from apps.datasources.services import runs
from apps.hydrology.models import (
    CondensedDay,
    DailyAggregate,
    HourlyAggregate,
    Measurement,
    MeasurementRevision,
)
from apps.hydrology.services import condense, measurements
from apps.retention.models import RetentionPolicy, RetentionRun
from apps.retention.services import policy

from .helpers import NOW

pytestmark = pytest.mark.django_db
OLD = date(2025, 9, 10)


def fill(series, day, count=96, step=15, base=100):
    start = condense.bounds(day)[0]
    return Measurement.objects.bulk_create(
        Measurement(
            time_series=series,
            measured_at=start + timedelta(minutes=step * i),
            value=Decimal(base + i % 7),
            first_received_at=NOW,
            last_changed_at=NOW,
        )
        for i in range(count)
    )


def store(series, moment, value):
    """Derselbe Weg wie im Import, einschließlich Laufprotokoll."""
    with runs.record_run(series.station.source, "history") as run, transaction.atomic():
        measurements.store([(series, MeasurementRecord(moment, Decimal(value)))], run=run, now=NOW)
    return run.counts


@pytest.fixture
def old_data(loaded):
    """Ein alter Tag und ein junger Wert, der als letzter Stand gilt."""
    fill(loaded, OLD)
    latest = Measurement.objects.create(
        time_series=loaded, measured_at=NOW, value=1, first_received_at=NOW, last_changed_at=NOW
    )
    type(loaded).objects.filter(pk=loaded.pk).update(
        latest_observed_at=latest.measured_at, latest_value=latest.value
    )
    loaded.refresh_from_db()
    return loaded


@pytest.fixture
def active(old_data, administrator):
    RetentionPolicy.load()
    RetentionPolicy.objects.update(active=True, activated_at=NOW, activated_by=administrator)


def test_condensing_matches_raw_values(old_data):
    assert condense.condense_day(OLD) == 96
    day = DailyAggregate.objects.get()
    raw = Measurement.objects.filter(measured_at__lt=day.end)
    values = [m.value for m in raw]
    assert (day.count, day.expected, day.hours) == (96, 96, 24)
    assert (day.total, day.minimum, day.maximum) == (sum(values), min(values), max(values))
    assert HourlyAggregate.objects.count() == 24
    assert CondensedDay.objects.get().verified_at


@pytest.mark.parametrize(
    ("day", "hours"),
    [(date(2025, 3, 30), 23), (date(2025, 10, 26), 25), (date(2025, 6, 1), 24)],
)
def test_calendar_days_follow_berlin_time(loaded, day, hours):
    fill(loaded, day, count=hours * 4)
    condense.condense_day(day)
    row = DailyAggregate.objects.get()
    assert (row.hours, row.count, row.expected) == (hours, hours * 4, hours * 4)
    assert row.end - row.start == timedelta(hours=hours)


def test_gaps_stay_visible_in_coverage(loaded):
    fill(loaded, OLD, count=20)
    condense.condense_day(OLD)
    row = DailyAggregate.objects.get()
    assert (row.count, row.expected, row.hours) == (20, 96, 5)


def test_condensing_twice_changes_nothing(old_data):
    condense.condense_day(OLD)
    before = list(DailyAggregate.objects.values("count", "total"))
    condense.condense_day(OLD)
    assert list(DailyAggregate.objects.values("count", "total")) == before


def test_late_correction_marks_day_for_recalculation(old_data):
    condense.condense_day(OLD)
    row = Measurement.objects.order_by("measured_at").first()
    assert store(old_data, row.measured_at, 500) == {"created": 0, "corrected": 1}
    assert CondensedDay.objects.get().dirty
    condense.condense(NOW)
    day = DailyAggregate.objects.get()
    assert (day.maximum, day.corrections) == (500, 1)


def test_without_activation_nothing_is_deleted(old_data):
    before = Measurement.objects.count()
    run = policy.execute(now=NOW)
    assert (run.kind, run.state) == ("condense", "succeeded")
    assert Measurement.objects.count() == before
    assert "deleted" not in run.report


def test_dry_run_reports_scope_and_changes_nothing(old_data, administrator, monkeypatch):
    monkeypatch.setattr(policy.timezone, "now", lambda: NOW)
    before = Measurement.objects.count()
    run = policy.dry_run(user=administrator)
    assert run.report["items"]["raw"]["rows"] == 96
    assert run.report["days_to_condense"] == 1
    assert Measurement.objects.count() == before
    assert not CondensedDay.objects.exists()
    # Der tatsächliche Lauf löscht genau den angekündigten Umfang.
    RetentionPolicy.objects.update(active=True)
    done = policy.execute(now=NOW)
    assert done.report["deleted"]["raw"] == 96


def test_deletion_keeps_aggregates_and_latest_value(active, old_data):
    row = Measurement.objects.order_by("measured_at").first()
    MeasurementRevision.objects.create(
        measurement=row, old_value=1, new_value=row.value, received_at=NOW
    )
    run = policy.execute(now=NOW)
    assert run.state == "succeeded"
    assert run.report["deleted"]["raw"] == 96
    assert run.report["deleted"]["revisions"] == 1
    assert Measurement.objects.get().measured_at == NOW
    assert DailyAggregate.objects.get().corrections == 1
    assert HourlyAggregate.objects.count() == 24


def test_last_value_of_retired_series_survives(loaded, administrator):
    rows = fill(loaded, OLD)
    type(loaded).objects.filter(pk=loaded.pk).update(
        latest_observed_at=rows[-1].measured_at, latest_value=rows[-1].value
    )
    RetentionPolicy.load()
    RetentionPolicy.objects.update(active=True)
    policy.execute(now=NOW)
    assert Measurement.objects.get().measured_at == rows[-1].measured_at
    # Ein weiterer Lauf bleibt stabil.
    assert policy.execute(now=NOW).state == "succeeded"
    assert Measurement.objects.count() == 1


def test_failed_verification_deletes_nothing(active, monkeypatch):
    broken = condense._HOURLY.replace("sum(m.value) AS total", "sum(m.value) + 1 AS total")
    monkeypatch.setattr(condense, "_HOURLY", broken)
    before = Measurement.objects.count()
    run = policy.execute(now=NOW)
    assert run.state == "partial"
    assert Measurement.objects.count() == before
    assert not HourlyAggregate.objects.exists()  # vollständig zurückgerollt
    assert CondensedDay.objects.get().error
    assert run.report["blocked_days"] == [OLD.isoformat()]


def test_tampered_aggregate_is_noticed_before_deletion(active):
    condense.condense(NOW)
    HourlyAggregate.objects.filter(pk=HourlyAggregate.objects.first().pk).update(count=1)
    before = Measurement.objects.count()
    run = policy.execute(now=NOW)
    assert run.state == "partial"
    assert Measurement.objects.count() == before


def test_interrupted_deletion_continues(active, monkeypatch):
    monkeypatch.setattr(condense, "BATCH", 40)
    condense.condense(NOW)
    calls = iter([True, True, True, False])
    result = condense.delete_raw(NOW - timedelta(days=90), proceed=lambda: next(calls))
    assert (result["complete"], result["measurements"]) == (False, 80)
    # Der angefangene Tag darf nicht aus dem Rest neu berechnet werden.
    assert condense.pending_days(NOW) == []
    condense.condense_day(OLD)
    assert DailyAggregate.objects.get().count == 96
    run = policy.execute(now=NOW)
    assert (run.state, run.report["deleted"]["raw"]) == ("succeeded", 16)


def test_revoked_activation_stops_a_running_deletion(active, monkeypatch):
    monkeypatch.setattr(condense, "BATCH", 40)
    original = condense._begin_deletion

    def revoke(day):
        row = original(day)
        policy.deactivate()
        return row

    monkeypatch.setattr(condense, "_begin_deletion", revoke)
    before = Measurement.objects.count()
    assert policy.execute(now=NOW).state == "partial"
    assert Measurement.objects.count() == before


def test_values_for_deleted_days_are_not_stored_again(active, old_data):
    policy.execute(now=NOW)
    moment = condense.bounds(OLD)[0] + timedelta(minutes=15)
    counts = store(old_data, moment, 5)
    assert counts == {"condensed_skipped": 1, "created": 0, "corrected": 0}
    assert Measurement.objects.count() == 1


def test_technical_rows_and_kept_import_runs(active, source, administrator):
    old = NOW - timedelta(days=400)
    ImportRun.objects.all().delete()
    for offset in range(3):
        ImportRun.objects.create(
            source=source, job="current", status="succeeded", started_at=old + timedelta(offset)
        )
    AuditEvent.objects.create(at=old, action="alt", result="ok")
    AuditEvent.objects.create(at=NOW, action="neu", result="ok")
    policy.execute(now=NOW)
    assert ImportRun.objects.count() == 1  # letzter Erfolg bleibt als Nachweis
    assert set(AuditEvent.objects.values_list("action", flat=True)) >= {"neu"}
    assert not AuditEvent.objects.filter(action="alt").exists()


def test_activation_requires_matching_recent_dry_run(administrator, as_user, loaded):
    api = as_user(administrator)
    values = api.get("retention/").json()
    version, body = values["version"], {**values["values"], "raw_days": 60}
    run = api.post("retention/dry-run/", {"values": body}).json()
    activate = {"dry_run_id": run["id"], "backup_confirmed": True}
    # Probelauf mit anderen als den gespeicherten Fristen genügt nicht.
    assert api.post("retention/activate/", activate).status_code == 409
    saved = api.send("put", "retention/", {**body, "expected_version": version})
    assert saved.status_code == 200
    assert (
        api.post("retention/activate/", {**activate, "backup_confirmed": False}).status_code == 400
    )
    api.expire_confirmation()
    assert api.post("retention/activate/", activate).status_code == 403
    api = as_user(administrator)
    assert api.post("retention/activate/", activate).json()["active"] is True
    # Verkürzen nimmt die Freigabe zurück, Verlängern nicht.
    longer = {**body, "raw_days": 70, "expected_version": version + 1}
    assert api.send("put", "retention/", longer).json()["active"] is True
    shorter = {**body, "raw_days": 50, "expected_version": version + 2}
    assert api.send("put", "retention/", shorter).json()["active"] is False
    RetentionRun.objects.update(started_at=timezone.now() - timedelta(hours=25))
    assert api.post("retention/activate/", activate).status_code == 409


@pytest.mark.parametrize("change", [{"raw_days": 10}, {"hourly_days": 40}, {"daily_days": 100}])
def test_invalid_policy_is_rejected(administrator, as_user, change):
    api = as_user(administrator)
    data = api.get("retention/").json()
    body = {**data["values"], **change, "expected_version": data["version"]}
    assert api.send("put", "retention/", body).status_code == 400


def test_history_api_uses_condensed_values(active, old_data, client):
    policy.execute(now=NOW)
    start, end = condense.bounds(OLD)
    response = client.get(
        f"/api/v1/hydrology/timeseries/{old_data.pk}/aggregates/",
        {"start": start.isoformat(), "end": end.isoformat(), "resolution": "hour"},
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert len(body["results"]) == 24
    assert all(row["condensed"] for row in body["results"])
    assert body["results"][0]["count"] == 4


def test_foreign_keys_cover_deleted_tables():
    """Neue Verweise auf Messwerte müssen im Löschablauf berücksichtigt werden."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conrelid::regclass::text FROM pg_constraint WHERE contype = 'f'"
            " AND confrelid = 'hydrology_measurement'::regclass"
        )
        assert {row[0] for row in cursor.fetchall()} == {"hydrology_measurementrevision"}


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 1, 15, 2, 0, tzinfo=UTC), False),
        (datetime(2026, 1, 15, 2, 21, tzinfo=UTC), True),
    ],
)
def test_daily_time_is_local(now, expected):
    assert policy.due(now) is expected


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_import_and_deletion_of_a_day_exclude_each_other(old_data):
    """Der Import wartet auf eine begonnene Löschung, statt ihren alten Stand zu lesen."""
    condense.condense_day(OLD)
    moment = condense.bounds(OLD)[0]
    result = {}

    def importer():
        with transaction.atomic():
            result["closed"] = condense.note_changes([moment])
        connection.close()

    thread = threading.Thread(target=importer)
    with transaction.atomic():
        CondensedDay.objects.select_for_update().get(day=OLD)
        thread.start()
        thread.join(0.5)
        assert thread.is_alive()
        CondensedDay.objects.filter(day=OLD).update(deletion_started_at=NOW)
    thread.join(5)
    assert result["closed"] == {OLD}
