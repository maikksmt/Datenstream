"""Störungen, Benachrichtigungen und Sicherungen."""

import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from apps.operations import tasks
from apps.operations.models import Alert, BackupRun
from apps.operations.services import alerts, backup, conditions, notify
from apps.streams.models import StreamRun

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
State = BackupRun.State


def keys(now=None):
    return {item.key for item in conditions.current(now)}


# --- Störungen und Meldungen --------------------------------------------------------


@pytest.fixture
def outbox(monkeypatch):
    """Meldungen, die über einen eingerichteten Weg hinausgingen."""
    sent = []
    monkeypatch.setattr(notify, "channels", lambda: ["ntfy"])
    monkeypatch.setattr(
        notify, "send", lambda title, text, *, urgent=True: sent.append((title, text))
    )
    return sent


@pytest.fixture
def problems(monkeypatch):
    current = []
    monkeypatch.setattr(conditions, "current", lambda now: list(current))
    return current


def disk(text="Nur noch 5 % frei.", minutes=3):
    return conditions.Condition("disk", text, timedelta(minutes=minutes))


def test_alert_waits_then_notifies_once_repeats_daily_and_closes(outbox, problems):
    problems.append(disk())
    alerts.evaluate(NOW)
    assert outbox == []  # kurze Aussetzer melden nichts
    alerts.evaluate(NOW + timedelta(minutes=3))
    alerts.evaluate(NOW + timedelta(minutes=4))
    assert outbox == [("Datenstream: Störung", "Nur noch 5 % frei.")]
    alerts.evaluate(NOW + timedelta(hours=25))
    assert len(outbox) == 2
    problems.clear()
    alerts.evaluate(NOW + timedelta(hours=26))
    alerts.evaluate(NOW + timedelta(hours=26, minutes=1))
    assert outbox[2:] == [("Datenstream: behoben", "Nur noch 5 % frei.")]
    assert Alert.objects.get().resolved_at == NOW + timedelta(hours=26)


def test_escalation_is_reported_at_once_without_false_all_clear(outbox, problems):
    problems.append(disk("wenig", minutes=0))
    alerts.evaluate(NOW)
    problems[:] = [conditions.Condition("disk", "fast voll", timedelta(0), level=2)]
    alerts.evaluate(NOW + timedelta(minutes=1))
    problems[:] = [disk("wenig", minutes=0)]
    alerts.evaluate(NOW + timedelta(minutes=2))
    assert [text for _, text in outbox] == ["wenig", "fast voll"]
    assert all(title == "Datenstream: Störung" for title, _ in outbox)


def test_partial_delivery_is_visible(settings, monkeypatch):
    monkeypatch.setattr(notify, "channels", lambda: ["ntfy", "email"])
    monkeypatch.setattr(notify, "_email", lambda *args: None)

    def refuse(*args, **kwargs):
        raise notify.DeliveryFailed("ntfy antwortete mit HTTP 403.")

    monkeypatch.setattr(notify, "_ntfy", refuse)
    notify.test()
    assert "HTTP 403" in cache.get(notify.LAST_TEST)["error"]


def test_heartbeat_counts_only_when_accepted(settings, monkeypatch):
    settings.NOTIFY = settings.NOTIFY | {"HEARTBEAT_URL": "https://ping.example/geheim"}
    answer = httpx.Response(404, request=httpx.Request("GET", "https://ping.example"))
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: answer)
    notify.ping()
    assert cache.get(notify.LAST_PING) is None
    answer.status_code = 200
    notify.ping()
    assert cache.get(notify.LAST_PING)


def test_short_problem_is_never_reported(outbox, problems):
    problems.append(disk())
    alerts.evaluate(NOW)
    problems.clear()
    alerts.evaluate(NOW + timedelta(minutes=1))
    problems.append(disk())
    alerts.evaluate(NOW + timedelta(minutes=3))
    assert outbox == []


def test_display_only_condition_is_not_sent(outbox, problems):
    problems.append(conditions.Condition("schedules", "Alle Zeitpläne sind angehalten.", None))
    alerts.evaluate(NOW)
    alerts.evaluate(NOW + timedelta(days=1))
    assert outbox == []


def test_failed_delivery_is_retried(monkeypatch, problems):
    attempts = []

    def send(title, text, *, urgent=True):
        attempts.append(title)
        if len(attempts) == 1:
            raise notify.DeliveryFailed("ntfy: ConnectError")

    monkeypatch.setattr(notify, "channels", lambda: ["ntfy"])
    monkeypatch.setattr(notify, "send", send)
    problems.append(disk(minutes=0))
    alerts.evaluate(NOW)
    alert = Alert.objects.get()
    assert (alert.notified_at, alert.delivery_error) == (None, "ntfy: ConnectError")
    alerts.evaluate(NOW + timedelta(minutes=1))
    alert.refresh_from_db()
    assert (alert.notified_at, alert.delivery_error) == (NOW + timedelta(minutes=1), "")


def test_ntfy_and_email(settings, monkeypatch):
    settings.NOTIFY = {
        "NTFY_URL": "https://ntfy.example/geheim",
        "NTFY_TOKEN": "tk_geheim",
        "EMAIL_TO": ["a@example.invalid"],
        "HEARTBEAT_URL": "",
    }
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(200)

    monkeypatch.setattr(httpx, "post", post)
    notify.send("Titel mit Umlaut ö", "Text")
    url, kwargs = calls[0]
    assert url == "https://ntfy.example/"
    assert kwargs["json"]["topic"] == "geheim"
    assert kwargs["headers"] == {"Authorization": "Bearer tk_geheim"}
    assert mail.outbox[0].subject == "Titel mit Umlaut ö"


def test_delivery_error_never_contains_the_target(settings, monkeypatch, caplog):
    settings.NOTIFY = {
        "NTFY_URL": "https://ntfy.example/geheim",
        "NTFY_TOKEN": "tk_geheim",
        "EMAIL_TO": [],
        "HEARTBEAT_URL": "",
    }

    def post(url, **kwargs):
        raise httpx.ConnectError(f"{url} geheim tk_geheim")

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(notify.DeliveryFailed) as caught:
        notify.send("Titel", "Text")
    assert "geheim" not in str(caught.value) + caplog.text


def test_low_disk_space_is_a_condition(monkeypatch):
    from apps.control.services import telemetry

    values = telemetry.host() | {"disk_total": 100, "disk_free": 15}
    monkeypatch.setattr(telemetry, "host", lambda: values)
    levels = {item.key: item.level for item in conditions.current()}
    assert levels["disk"] == 1
    values["disk_free"] = 5
    levels = {item.key: item.level for item in conditions.current()}
    assert levels["disk"] == 2


def test_failed_broadcast_is_reported_but_failed_local_test_is_not(profile, second_profile):
    ended = {
        "state": StreamRun.State.FAILED,
        "error": "Encoder brach ab.",
        "config": {},
        "generation": 1,
        "start_revision": 1,
        "applied_revision": 1,
        "defaults_revision": 1,
        "created_at": NOW,
        "ended_at": NOW,
    }
    StreamRun.objects.create(profile=profile, kind=StreamRun.Kind.BROADCAST, **ended)
    StreamRun.objects.create(profile=second_profile, kind=StreamRun.Kind.LOCAL_TEST, **ended)
    found = keys()
    assert f"stream:{profile.pk}" in found
    assert f"stream:{second_profile.pk}" not in found


# --- Sicherungen ------------------------------------------------------------------


@pytest.fixture
def configured(settings, tmp_path):
    settings.BACKUP = settings.BACKUP | {
        "ENABLED": True,
        "DIR": str(tmp_path),
        "REPOSITORY": True,
        "TIME": "02:30",
        "KEEP_LOCAL": 2,
    }
    return tmp_path


def done(at, **values):
    row = BackupRun.objects.create(state=State.SUCCEEDED, started_at=at, finished_at=at, **values)
    BackupRun.objects.filter(pk=row.pk).update(requested_at=at)
    return row


def test_missing_and_overdue_backups_are_conditions(settings, configured):
    now = timezone.now()
    assert "backup" in keys(now)
    # Ein neuer Versuch nach einem Fehlschlag ist noch keine Entwarnung.
    BackupRun.objects.create(state=State.FAILED, started_at=now, finished_at=now, error="x")
    BackupRun.objects.create(state=State.RUNNING, started_at=now)
    assert "backup" in keys(now)
    BackupRun.objects.all().delete()
    done(now - timedelta(days=30), verified_at=now - timedelta(days=30))
    found = keys(now)
    assert {"backup", "backup_verify"} <= found
    done(now, verified_at=now)
    assert not {"backup", "backup_verify", "backup_local"} & keys(now)
    settings.BACKUP = settings.BACKUP | {"REPOSITORY": False}
    assert "backup_local" in keys(now)
    settings.BACKUP = settings.BACKUP | {"ENABLED": False}
    assert "backup_off" in keys(now)


def test_backup_is_due_once_per_day_in_local_time(configured):
    # 02:30 in Berlin ist im Winter 01:30 UTC.
    slot = datetime(2026, 12, 20, 1, 30, tzinfo=UTC)
    done(slot - timedelta(hours=20))
    assert not backup.due(slot - timedelta(minutes=1))
    assert backup.due(slot)
    done(slot + timedelta(minutes=1))
    assert not backup.due(slot + timedelta(hours=20))
    assert backup.due(slot + timedelta(hours=24))


def test_failed_backup_is_retried_hourly(configured):
    BackupRun.objects.create(state=State.FAILED, started_at=NOW)
    assert not backup.due(NOW + timedelta(minutes=59))
    assert backup.due(NOW + timedelta(minutes=61))


def test_interrupted_backup_is_closed_before_the_next(tools):
    row = BackupRun.objects.create(state=State.RUNNING, started_at=NOW)
    backup.step(NOW)
    row.refresh_from_db()
    assert row.state == State.FAILED and row.finished_at


@pytest.fixture
def tools(configured, monkeypatch):
    """pg_dump und restic ersetzt; der Ablauf selbst bleibt echt."""
    log = []

    def dump(row, now):
        row.file = f"datenstream-{now:%Y%m%dT%H%M%SZ}.dump"
        row.counts = {"hydrology_station": 3}
        row.size_bytes = 4
        path = Path(configured) / row.file
        path.write_bytes(b"dump")
        return path

    def run(args, **kwargs):
        log.append(" ".join(args[:2]))
        return subprocess.CompletedProcess(args, 0, b"", b"")

    monkeypatch.setattr(backup, "_dump", dump)
    monkeypatch.setattr(backup, "_run", run)
    monkeypatch.setattr(backup, "_verify", lambda *args: log.append("verify"))
    return log


def test_success_requires_external_copy_and_restore_check(tools):
    row = backup.step(NOW)
    assert row.state == State.SUCCEEDED
    assert row.external_at and row.verified_at and row.verified_from == "external"
    assert tools.index("restic backup") < tools.index("restic forget") < tools.index("verify")
    # Am Folgetag genügt die Kopie; die nächste Probe kommt nach dem eingestellten Abstand.
    row = backup.step(NOW + timedelta(days=1))
    assert row.external_at and row.verified_at is None


def test_local_restore_check_does_not_cover_a_new_external_copy(settings, tools):
    settings.BACKUP = settings.BACKUP | {"REPOSITORY": False}
    row = backup.step(NOW)
    assert (row.external_at, row.verified_from) == (None, "local")
    settings.BACKUP = settings.BACKUP | {"REPOSITORY": True}
    assert backup.step(NOW + timedelta(days=1)).verified_from == "external"


def test_failed_restore_check_fails_the_backup(tools, monkeypatch):
    def refuse(*args):
        raise backup.BackupFailed("Die Restore-Probe weicht vom gesicherten Stand ab.")

    monkeypatch.setattr(backup, "_verify", refuse)
    row = backup.step(NOW)
    assert row.state == State.FAILED and "weicht" in row.error
    assert row.external_at and row.verified_at is None


def test_rotation_only_touches_own_older_archives(tools, configured):
    (configured / "fremd.dump").write_bytes(b"x")
    for day in range(4):
        backup.step(NOW + timedelta(days=day))
    names = sorted(path.name for path in configured.iterdir())
    assert names == [
        "datenstream-20261222T120000Z.dump",
        "datenstream-20261223T120000Z.dump",
        "fremd.dump",
    ]


def test_unreachable_target_never_fills_the_disk(tools, configured, monkeypatch):
    def refuse(path):
        raise backup.BackupFailed("restic: nicht erreichbar")

    monkeypatch.setattr(backup, "_upload", refuse)
    for hour in range(6):
        assert backup.step(NOW + timedelta(hours=2 * hour)).state == State.FAILED
    assert len(list(configured.glob("*.dump"))) == 2


def test_restore_check_needs_enough_space(configured, monkeypatch):
    path = configured / "x.dump"
    path.write_bytes(b"dump")
    usage = shutil.disk_usage(configured)._replace(free=backup.SPARE_BYTES)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: usage)
    monkeypatch.setattr(backup, "_connect", lambda *args, **kwargs: pytest.fail("zu früh"))
    with pytest.raises(backup.BackupFailed, match="Restore-Probe"):
        backup._verify(BackupRun(pk=1), path, external=False)


def test_command_errors_are_sanitized(configured, monkeypatch):
    monkeypatch.setenv("RESTIC_PASSWORD", "streng-geheim")

    def run(args, **kwargs):
        error = b"Fatal: https://user:pw@host/ streng-geheim"
        return subprocess.CompletedProcess(args, 1, b"", error)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(backup.BackupFailed) as caught:
        backup._run(["restic", "init"])
    text = str(caught.value)
    assert "Fatal" in text and "geheim" not in text and "pw" not in text


def test_only_check_databases_can_be_dropped():
    with pytest.raises(backup.BackupFailed):
        backup._drop(None, "datenstream")


# --- API --------------------------------------------------------------------------


def test_backup_request_needs_administrator(configured, operator, administrator, as_user):
    assert as_user(operator).post("system/backup/").status_code == 403
    api = as_user(administrator)
    assert api.post("system/backup/").status_code == 202
    assert api.post("system/backup/").status_code == 409
    row = BackupRun.objects.get()
    assert row.state == State.REQUESTED and row.requested_by == administrator
    system = api.get("system/").json()
    assert system["backups"]["runs"][0]["requested_by"] == administrator.username


def test_backup_request_is_refused_without_service(administrator, as_user):
    assert as_user(administrator).post("system/backup/").status_code == 409


def test_notify_test_runs_in_the_worker_and_shows_its_result(administrator, as_user, monkeypatch):
    queued = []
    monkeypatch.setattr(notify, "channels", lambda: ["email"])
    monkeypatch.setattr(tasks.notify_test, "apply_async", lambda **options: queued.append(options))
    api = as_user(administrator)
    assert api.post("system/notify-test/").status_code == 202
    assert len(queued) == 1 and mail.outbox == []

    def refuse(*args):
        raise OSError("smtp.example")

    monkeypatch.setattr(notify, "_email", refuse)
    tasks.notify_test()
    assert api.get("system/").json()["notifications"]["last_test"]["error"] == "email: OSError"


def test_notify_test_reports_missing_channel(administrator, operator, as_user):
    assert as_user(operator).post("system/notify-test/").status_code == 403
    response = as_user(administrator).post("system/notify-test/")
    assert response.status_code == 409
    assert "kein Benachrichtigungsweg" in response.json()["detail"]
