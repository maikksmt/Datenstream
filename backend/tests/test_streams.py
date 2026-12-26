"""Zustandsmaschine, Runnerprotokoll, Fencing und Nebenläufigkeit."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.db import connections
from django.utils import timezone

from apps.datasources.models import DataSource
from apps.streams.models import StreamControl, StreamOperation, StreamProfile, StreamRun
from apps.streams.services import configuration, control
from apps.streams.services.control import ControlError

from .control_helpers import FakeRunner, expire_lease, key

pytestmark = pytest.mark.django_db
TEST = "local_test"
JPEG = b"\xff\xd8\xff\xe0testbild"


def start(profile, user=None, **kwargs):
    return control.start(profile.pk, TEST, user=user, key=kwargs.pop("key", key()), **kwargs).run


@pytest.fixture
def seeded(transactional_db):
    """Transaktionstests leeren die Datenbank; die Startdaten der Migrationen fehlen danach."""
    if not StreamProfile.objects.exists():
        import_module("apps.streams.migrations.0002_initial_profiles").create(apps, None)
    DataSource.objects.get_or_create(slug="pegelonline", defaults={"name": "PEGELONLINE"})


@pytest.fixture
def running(profile, runner, with_data):
    run = start(profile)
    runner.sync()
    runner.sync(runner.report(run.pk, "running"))
    run.refresh_from_db()
    assert run.state == "running"
    return run


def test_full_local_test_over_http(operator, profile, runner, as_user, with_data):
    api, path = as_user(operator), f"profiles/{profile.pk}/"
    response = api.post(f"{path}start/", {"kind": TEST, "key": key()})
    assert response.status_code == 202
    assert response.json()["state"] == "pending"
    assert api.get(path).json()["status"] == "queued"

    run_id = response.json()["run_id"]
    assert list(runner.sync()["runs"][0]) == ["id", "lease", "epoch", "paused"]
    assert api.get(path).json()["status"] == "starting"
    lease = runner.runs[run_id]["lease"]
    spec = runner.post(f"runs/{run_id}/spec/", **{"X-Lease": lease}).json()
    assert spec["ingest"] == {"kind": "test", "url": "", "key": run_id}

    runner.sync(runner.report(run_id, "running", metrics={"fps": 30.0}))
    summary = api.get(path).json()
    assert summary["status"] == "local_test"  # ausdrücklich nicht „live“
    assert summary["run"]["metrics"] == {"fps": 30.0}
    assert summary["pending_operation"] is None

    api.client.raise_request_exception = True
    image = runner.client.post(
        f"/internal/runner/runs/{run_id}/image/",
        JPEG,
        content_type="image/jpeg",
        headers={"Authorization": "Bearer runner-token-nur-fuer-tests-0000001", "X-Lease": lease},
    )
    assert image.status_code == 204
    assert api.get(f"runs/{run_id}/image/").content == JPEG

    stop = api.post(f"{path}stop/", {"key": key()})
    assert api.get(path).json()["status"] == "stopping"
    kept = dict(runner.runs)
    assert runner.sync(runner.report(run_id, "running"))["runs"] == []
    runner.runs = kept
    runner.sync(runner.report(run_id, "stopped", probe={"ok": True, "width": 1920}))
    run = StreamRun.objects.get(pk=run_id)
    assert (run.state, run.end_reason, run.probe["ok"]) == ("ended", "Manuell gestoppt", True)
    assert StreamOperation.objects.get(pk=stop.json()["id"]).state == "succeeded"
    detail = api.get(f"runs/{run_id}/").json()
    assert detail["config"]["video"]["fps"] == 30
    assert detail["events"]


def test_same_key_starts_once(profile, with_data):
    same = key()
    first, second = start(profile, key=same), start(profile, key=same)
    assert first == second
    assert start(profile) == first  # anderer Schlüssel, Sitzung läuft bereits
    assert StreamRun.objects.count() == 1


def test_key_cannot_change_meaning(profile, with_data):
    same = key()
    start(profile, key=same)
    with pytest.raises(ControlError):
        control.stop(profile.pk, user=None, key=same)


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_parallel_starts_create_one_run(seeded, profile, with_data):
    def attempt(_):
        try:
            return start(profile).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(8) as pool:
        ids = set(pool.map(attempt, range(8)))
    assert len(ids) == 1
    assert StreamRun.objects.count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_parallel_runners_claim_once(seeded, profile, with_data):
    start(profile)
    runners = [FakeRunner(f"runner-{n}") for n in range(4)]

    def attempt(item):
        try:
            return len(item.sync()["runs"])
        finally:
            connections.close_all()

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(attempt, runners)) == 1


def test_start_requires_data(profile):
    with pytest.raises(ControlError, match="Import"):
        start(profile)
    assert not StreamRun.objects.exists()
    assert not StreamOperation.objects.exists()  # derselbe Schlüssel bleibt nutzbar


def test_two_profiles_run_and_stop_independently(profile, second_profile, runner, with_data):
    first, second = start(profile), start(second_profile)
    runner.sync()
    assert set(runner.runs) == {str(first.pk), str(second.pk)}
    runner.sync(runner.report(first.pk, "running"), runner.report(second.pk, "running"))
    control.stop(profile.pk, user=None, key=key())
    assert [row["id"] for row in runner.sync()["runs"]] == [str(second.pk)]
    second.refresh_from_db()
    assert second.state == "running"


def test_capacity_limits_and_queue(profile, second_profile, runner, with_data):
    StreamControl.load()
    StreamControl.objects.update(max_parallel=1)
    first, second = start(profile), start(second_profile)
    assert [row["id"] for row in runner.sync()["runs"]] == [str(first.pk)]
    control.stop(profile.pk, user=None, key=key())
    done = runner.report(first.pk, "stopped")
    runner.sync(done)
    assert list(runner.runs) == [str(second.pk)]


def test_draining_runner_takes_nothing(profile, runner, with_data):
    start(profile)
    assert runner.sync(accepting=False)["runs"] == []


def test_stop_beats_late_running_report(running, runner, profile):
    late = runner.report(running.pk, "running")
    control.stop(profile.pk, user=None, key=key())
    assert runner.sync(late)["runs"] == []
    running.refresh_from_db()
    assert running.state == "stopping"


def test_stop_before_claim_ends_immediately(profile, runner, with_data):
    run = start(profile)
    control.stop(profile.pk, user=None, key=key())
    run.refresh_from_db()
    assert run.state == "ended"
    assert runner.sync()["runs"] == []


def test_lost_runner_interrupts_and_is_fenced(running, runner, profile):
    stale = runner.report(running.pk, "running")
    expire_lease(running)
    control.housekeeping()
    running.refresh_from_db()
    assert running.state == "interrupted"
    assert runner.sync(stale)["runs"] == []
    running.refresh_from_db()
    assert running.state == "interrupted"
    profile.refresh_from_db()
    assert profile.desired_state == "stopped"


def test_resume_only_when_configured(running, runner, profile):
    old = runner.report(running.pk, "running")
    running.config["recovery"]["resume_after_interruption"] = True
    running.save()
    expire_lease(running)
    control.housekeeping()
    other = FakeRunner("runner-2")
    other.sync()
    assert str(running.pk) in other.runs
    assert other.runs[str(running.pk)]["lease"] != old["lease"]
    assert runner.sync(old)["runs"] == []
    assert StreamRun.objects.count() == 1


def test_manual_stop_wins_over_resume(running, profile):
    running.config["recovery"]["resume_after_interruption"] = True
    running.save()
    control.stop(profile.pk, user=None, key=key())
    expire_lease(running)
    control.housekeeping()
    running.refresh_from_db()
    assert running.state == "ended"


def test_restarted_runner_releases_old_run(running, runner):
    runner.restart()
    assert runner.sync()["runs"] == []
    running.refresh_from_db()
    assert running.state == "interrupted"


def test_older_instance_is_told_to_stop(running, runner):
    old = (runner.instance, runner.started_at)
    runner.restart()
    runner.sync()
    runner.instance, runner.started_at = old
    runner.sync(expect=409)


def test_failed_encoder_ends_run_with_reason(running, runner, viewer, as_user):
    runner.sync(runner.report(running.pk, "failed", error="Zu viele Neustarts"))
    summary = as_user(viewer).get(f"profiles/{running.profile_id}/").json()
    assert summary["status"] == "failed"
    assert summary["last_run"]["error"] == "Zu viele Neustarts"


def test_encoder_restart_keeps_run(running, runner, profile, operator):
    configuration.save(profile, {"video": {"fps": 25}}, user=operator)
    running.refresh_from_db()
    assert running.config["video"]["fps"] == 30
    control.restart_encoder(profile.pk, user=operator, key=key())
    assert runner.sync(runner.report(running.pk, "running"))["runs"][0]["epoch"] == 2
    operation = StreamOperation.objects.get(kind="restart")
    assert operation.state == "pending"
    runner.sync(runner.report(running.pk, "running"))
    operation.refresh_from_db()
    running.refresh_from_db()
    assert (operation.state, running.config["video"]["fps"]) == ("succeeded", 25)


def test_configuration_effects(running, profile, operator, as_user):
    api = as_user(operator)
    response = api.send(
        "put",
        f"profiles/{profile.pk}/configuration/",
        {
            "expected_revision": 1,
            "overrides": {
                "display": {"title": "Sofort"},
                "video": {"fps": 25},
                "broadcast": {"title": "Später"},
            },
        },
    )
    assert response.json()["pending_effects"] == {
        "video": "renderer_restart",
        "broadcast": "new_broadcast",
    }
    stage = api.client.get(f"/internal/stage/{running.pk}/state/").json()
    assert stage["display"]["title"] == "Sofort"


def test_stage_shows_only_active_runs_and_no_control_data(running, runner, profile):
    path = f"/internal/stage/{running.pk}/"
    state = runner.client.get(f"{path}state/").json()
    assert not {"lease", "runner", "ingest", "broadcast"} & set(state)
    assert runner.client.get(f"{path}dashboard/").json()["counts"]["total"] == 2
    StreamProfile.objects.filter(pk=profile.pk).update(maintenance=True)
    assert runner.client.get(f"{path}state/").json()["maintenance"]["active"] is True
    control.stop(profile.pk, user=None, key=key())
    runner.sync(runner.report(running.pk, "stopped"))
    assert runner.client.get(f"{path}state/").status_code == 404


def test_time_limit_stops_once(running):
    StreamRun.objects.update(ends_at=timezone.now() - timedelta(seconds=1))
    control.housekeeping()
    control.housekeeping()
    running.refresh_from_db()
    assert (running.state, running.end_reason) == ("stopping", "Zeitlimit erreicht")
    assert StreamOperation.objects.filter(kind="stop").count() == 1


def test_queue_times_out(profile, with_data):
    run = start(profile)
    StreamRun.objects.update(queued_at=timezone.now() - timedelta(minutes=11))
    control.housekeeping()
    run.refresh_from_db()
    assert run.state == "failed"


def test_emergency_stop(operator, running, second_profile, as_user):
    waiting = start(second_profile)
    api = as_user(operator)
    api.expire_confirmation()  # Not-Aus verlangt keine Bestätigung
    response = api.post("emergency-stop/", {"key": key()})
    assert response.status_code == 200
    assert len(response.json()["stopped"]) == 2
    running.refresh_from_db()
    waiting.refresh_from_db()
    assert (running.state, waiting.state) == ("stopping", "ended")
    assert StreamControl.load().schedules_paused


def test_target_cannot_change_while_disabled_profile_runs(operator, running, profile, as_user):
    response = as_user(operator).send("patch", f"profiles/{profile.pk}/", {"enabled": False})
    assert response.status_code == 409


def test_wrong_lease_gets_no_spec(running, runner):
    assert runner.post(f"runs/{running.pk}/spec/", **{"X-Lease": key()}).status_code == 404


@pytest.mark.parametrize("content", [b"<svg/>", JPEG + b"0" * 400_001])
def test_only_small_jpeg_is_accepted(running, runner, content):
    response = runner.client.post(
        f"/internal/runner/runs/{running.pk}/image/",
        content,
        content_type="image/jpeg",
        headers={
            "Authorization": "Bearer runner-token-nur-fuer-tests-0000001",
            "X-Lease": runner.runs[str(running.pk)]["lease"],
        },
    )
    assert response.status_code == 400
