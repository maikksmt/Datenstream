"""Zeitpläne: Berliner Zeit, Zeitumstellung, Freigabe, einmalige Ausführung."""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.streams.models import (
    ScheduleOccurrence,
    StreamControl,
    StreamingTarget,
    StreamProfile,
    StreamRun,
    StreamSchedule,
)
from apps.streams.services import configuration, control, schedules

from .control_helpers import key, make_user

pytestmark = pytest.mark.django_db
MONDAY = datetime(2026, 1, 12, 9, 0, tzinfo=UTC)  # 10:00 in Berlin


def make(profile, **values):
    if "approved_by" not in values:
        values["approved_by"] = get_user_model().objects.filter(username="freigabe").first() or (
            make_user("Operator", "freigabe")
        )
    data = {
        "name": "Morgens",
        "kind": "local_test",
        "weekdays": [0],
        "start_time": time(10, 0),
        "duration_minutes": 30,
        "enabled": True,
        "approved_at": MONDAY - timedelta(days=30),
        **values,
    }
    return StreamSchedule.objects.create(profile=profile, **data)


@pytest.mark.parametrize(
    ("day", "clock", "expected"),
    [
        (date(2026, 1, 5), time(8), datetime(2026, 1, 5, 7, tzinfo=UTC)),
        (date(2026, 7, 6), time(8), datetime(2026, 7, 6, 6, tzinfo=UTC)),
        # 29. März 2026: 2:30 Uhr gibt es nicht, der Termin rückt auf 3:30 Uhr.
        (date(2026, 3, 29), time(2, 30), datetime(2026, 3, 29, 1, 30, tzinfo=UTC)),
        # 25. Oktober 2026: 2:30 Uhr gibt es zweimal, gemeint ist die erste.
        (date(2026, 10, 25), time(2, 30), datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
    ],
)
def test_local_time_across_dst(day, clock, expected):
    assert schedules.to_utc(day, clock) == expected


def test_doubled_hour_runs_once(profile):
    row = StreamSchedule(profile=profile, weekdays=[6], start_time=time(2, 30))
    found = schedules.between(
        row, datetime(2026, 10, 24, 22, tzinfo=UTC), datetime(2026, 10, 25, 23, tzinfo=UTC)
    )
    assert found == [datetime(2026, 10, 25, 0, 30, tzinfo=UTC)]


def test_due_schedule_starts_exactly_once(profile, with_data):
    row = make(profile)
    assert schedules.run_due(MONDAY) == 1
    assert schedules.run_due(MONDAY + timedelta(minutes=1)) == 0
    run = StreamRun.objects.get()
    assert (run.trigger, run.kind) == ("schedule", "local_test")
    assert row.occurrences.get().run == run


def test_end_comes_from_schedule_and_limit(profile, with_data):
    now = timezone.now().replace(second=0, microsecond=0)
    local = now.astimezone(schedules.ZONE)
    make(profile, weekdays=[local.weekday()], start_time=local.time(), duration_minutes=5)
    schedules.run_due(now)
    assert StreamRun.objects.get().ends_at == now + timedelta(minutes=5)


def test_missed_schedule_is_not_caught_up(profile, with_data):
    make(profile)
    assert schedules.run_due(MONDAY + timedelta(minutes=6)) == 0
    assert ScheduleOccurrence.objects.get().state == "missed"
    assert not StreamRun.objects.exists()


def test_disabled_paused_and_unapproved_do_not_start(profile, second_profile, with_data):
    make(profile, enabled=False)
    make(second_profile, approved_at=MONDAY + timedelta(seconds=1))
    assert schedules.run_due(MONDAY) == 0
    StreamSchedule.objects.all().delete()
    make(profile)
    StreamControl.load()
    StreamControl.objects.update(schedules_paused=True)
    assert schedules.run_due(MONDAY) == 0
    assert ScheduleOccurrence.objects.get().state == "skipped"


def test_running_session_is_not_replaced(profile, with_data):
    control.start(profile.pk, "local_test", user=None, key=key())
    make(profile)
    assert schedules.run_due(MONDAY) == 0
    assert StreamRun.objects.count() == 1
    assert "bereits" in ScheduleOccurrence.objects.get().detail


def test_manual_stop_is_not_undone_by_same_occurrence(profile, with_data):
    make(profile)
    schedules.run_due(MONDAY)
    control.stop(profile.pk, user=None, key=key())
    assert schedules.run_due(MONDAY + timedelta(minutes=2)) == 0
    profile.refresh_from_db()
    assert profile.desired_state == "stopped"


def test_external_start_without_target_is_skipped_with_reason(profile, with_data):
    make(profile, kind="broadcast")
    assert schedules.run_due(MONDAY) == 0
    assert "Streamingziel" in ScheduleOccurrence.objects.get().detail


def test_api_lifecycle(operator, profile, as_user):
    api, path = as_user(operator), f"profiles/{profile.pk}/schedules/"
    body = {
        "name": "Abends",
        "kind": "broadcast",
        "weekdays": [4, 1, 1],
        "start_time": "18:00",
        "duration_minutes": 60,
    }
    assert api.post(path, {**body, "date": "2027-01-01"}).status_code == 400
    created = api.post(path, body)
    assert created.status_code == 201
    row = created.json()
    assert (row["enabled"], row["weekdays"], row["start_time"]) == (False, [1, 4], "18:00")
    assert len(row["upcoming"]) == 3

    enable = f"{path}{row['id']}/enable/"
    api.expire_confirmation()
    assert api.post(enable, {"enabled": True}).status_code == 403
    api = as_user(operator)
    assert api.post(enable, {"enabled": True}).json()["approved_by"] == "operator"
    # Jede inhaltliche Änderung verlangt eine neue Freigabe.
    changed = api.send("put", f"{path}{row['id']}/", {**body, "duration_minutes": 90})
    assert changed.json()["enabled"] is False
    assert api.send("delete", f"{path}{row['id']}/").status_code == 204


def test_archived_profile_has_no_active_schedules(operator, profile, as_user):
    make(profile)
    as_user(operator).post(f"profiles/{profile.pk}/archive/", {"archived": True})
    assert not StreamSchedule.objects.filter(enabled=True).exists()
    assert StreamProfile.objects.get(pk=profile.pk).archived_at


@pytest.mark.parametrize("change", ["profile", "defaults", "target"])
def test_approval_covers_only_the_broadcast_that_was_shown(profile, administrator, as_user, change):
    external, local = make(profile, kind="broadcast"), make(profile, name="Test")
    if change == "profile":
        configuration.save(profile, {"broadcast": {"privacy": "public"}}, user=None)
    elif change == "defaults":
        configuration.save_defaults({"broadcast": {"auto_go_live": True}}, user=None)
    else:
        target = StreamingTarget.objects.create(name="Kanal", kind="youtube")
        api = as_user(administrator)
        assert api.send("patch", f"profiles/{profile.pk}/", {"target_id": target.pk})
    external.refresh_from_db()
    local.refresh_from_db()
    assert (external.enabled, external.approved_by) == (False, None)
    assert "aufgehoben" in external.notice
    assert local.enabled


def test_unrelated_change_keeps_approval(profile):
    row = make(profile, kind="broadcast")
    values = {**configuration.overrides(profile), "display": {"title": "Anders"}}
    configuration.save(profile, values, user=None)
    row.refresh_from_db()
    assert row.enabled


def test_approver_must_still_be_entitled(profile, with_data):
    row = make(profile)
    row.approved_by.groups.clear()
    assert schedules.run_due(MONDAY) == 0
    assert "berechtigt" in ScheduleOccurrence.objects.get().detail


def test_emergency_stop_wins_against_a_due_schedule(profile, with_data, monkeypatch):
    """Der Not-Aus trifft genau zwischen Terminprüfung und Start ein."""
    make(profile)
    original = schedules._decide

    def stopped_meanwhile(*args):
        result = original(*args)
        control.emergency_stop(user=None, key=key())
        return result

    monkeypatch.setattr(schedules, "_decide", stopped_meanwhile)
    assert schedules.run_due(MONDAY) == 0
    assert not StreamRun.objects.exists()
