"""YouTube-Anbindung: echter Client gegen eine kontrollierte Gegenstelle."""

import json
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from django.utils import timezone

from apps.control.models import AuditEvent
from apps.streams.models import StreamOperation, StreamRun
from apps.streams.services import control
from apps.youtube.models import (
    QuotaUsage,
    YouTubeBroadcast,
    YouTubeConnection,
    YouTubeStream,
)
from apps.youtube.services import api as google
from apps.youtube.services import crypto, provider, sync
from apps.youtube.simulator import YouTubeSimulator

from .control_helpers import key

pytestmark = pytest.mark.django_db
WRITES = ("POST", "PUT", "DELETE")


class Upstream:
    """Simulator als httpx-Gegenstelle mit einspielbaren Störungen."""

    def __init__(self):
        self.receiving = set()
        self.simulator = YouTubeSimulator(receiving=lambda name: name in self.receiving)
        self.faults = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/v3/", 1)[-1]
        fault = self.faults.pop((request.method, name), None)
        before, after = fault if isinstance(fault, tuple) else (fault, None)
        if isinstance(before, Exception):
            raise before
        if before is not None:
            return before
        status, body = self.simulator.handle(
            request.method, str(request.url), dict(request.headers), request.content
        )
        if after:
            raise after  # Aufruf hat gewirkt, die Antwort geht verloren
        return httpx.Response(status, json=body)

    def writes(self, name=None):
        return [c for c in self.simulator.calls if c[0] in WRITES and name in (None, c[1])]


def refusal(status, reason):
    return httpx.Response(status, json={"error": {"errors": [{"reason": reason}]}})


@pytest.fixture
def google_api(monkeypatch):
    upstream = Upstream()
    original = google.GoogleClient.__init__
    monkeypatch.setattr(
        google.GoogleClient,
        "__init__",
        lambda self, **_: original(self, transport=httpx.MockTransport(upstream)),
    )
    return upstream


def authorize(api, google_api, **changes):
    url = api.post("youtube/connect/").json()["authorization_url"]
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    _, target = google_api.simulator.handle("GET", url, {}, b"")
    values = {k: v[0] for k, v in parse_qs(urlsplit(target).query).items()} | changes
    return query, api.get("youtube/callback/", query_params=values)


@pytest.fixture
def connection(administrator, google_api, as_user, profile):
    api = as_user(administrator)
    _, response = authorize(api, google_api)
    assert response["Location"] == "/control/youtube/?ergebnis=verbunden"
    row = YouTubeConnection.objects.get()
    YouTubeConnection.objects.update(writes_enabled=True)
    profile.target = row.target
    profile.save()
    row.refresh_from_db()
    return row


class Session:
    """Führt eine Sendung Schritt für Schritt, wie es Aufgabe und Runner im Betrieb tun."""

    def __init__(self, google_api, runner, profile):
        self.google, self.runner, self.profile = google_api, runner, profile
        self.now = timezone.now()

    def start(self, **broadcast):
        if broadcast:
            row = self.profile.revisions.first()
            row.overrides = {**row.overrides, "broadcast": broadcast}
            row.save()
        self.run = control.start(self.profile.pk, "broadcast", user=None, key=key()).run
        return self

    def tick(self, times=1, seconds=10):
        for _ in range(times):
            self.now += timedelta(seconds=seconds)
            sync.run_sync(now=self.now)
        self.run.refresh_from_db()
        self.row = YouTubeBroadcast.objects.filter(run=self.run).first()
        return self

    def encode(self):
        self.runner.sync()
        lease = self.runner.runs[str(self.run.pk)]["lease"]
        spec = self.runner.post(f"runs/{self.run.pk}/spec/", **{"X-Lease": lease}).json()
        self.key = spec["ingest"]["key"]
        self.google.receiving.add(self.key)
        self.runner.sync(self.runner.report(self.run.pk, "running"))
        return spec

    def stop(self):
        report = self.runner.report(self.run.pk, "stopped")
        control.stop(self.profile.pk, user=None, key=key())
        self.google.receiving.discard(self.key)
        self.runner.sync(report)

    def external(self):
        return self.google.simulator.broadcasts[self.row.broadcast_id]


@pytest.fixture
def session(google_api, runner, profile, connection, with_data):
    return Session(google_api, runner, profile)


# --- OAuth ------------------------------------------------------------------------


def test_authorization_request_is_minimal_and_protected(administrator, google_api, as_user):
    query, response = authorize(as_user(administrator), google_api)
    assert query["scope"] == "https://www.googleapis.com/auth/youtube.force-ssl"
    assert query["code_challenge_method"] == "S256"
    assert query["access_type"] == "offline"
    assert query["redirect_uri"] == "https://testserver/api/control/youtube/callback/"
    assert response.status_code == 302


def test_tokens_are_encrypted_and_never_returned(connection, administrator, as_user):
    row = YouTubeConnection.objects.get()
    assert crypto.decrypt(row.refresh_token).startswith("refresh-")
    assert "refresh-" not in row.refresh_token
    text = as_user(administrator).get("youtube/").content.decode()
    for secret in (row.refresh_token, row.access_token, crypto.decrypt(row.refresh_token)):
        assert secret not in text
    assert "client-secret" not in text


def test_callback_with_foreign_or_reused_state_is_rejected(administrator, google_api, as_user):
    api = as_user(administrator)
    _, response = authorize(api, google_api, state="fremd")
    assert response["Location"].endswith("abgelaufen")
    api.post("youtube/connect/")
    assert api.get("youtube/callback/?state=x&code=y")["Location"].endswith("abgelaufen")
    assert not YouTubeConnection.objects.exists()


def test_callback_requires_permission(operator, google_api, as_user):
    assert as_user(operator).get("youtube/callback/?state=x&code=y").status_code == 403


def test_denied_consent(administrator, google_api, as_user):
    api = as_user(administrator)
    url = api.post("youtube/connect/").json()["authorization_url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    response = api.get("youtube/callback/", query_params={"state": state, "error": "access_denied"})
    assert response["Location"].endswith("abgelehnt")


def test_new_connection_is_locked_for_writes(
    administrator, google_api, as_user, profile, with_data
):
    api = as_user(administrator)
    authorize(api, google_api)
    row = YouTubeConnection.objects.get()
    assert row.writes_enabled is False
    api.send("patch", f"profiles/{profile.pk}/", {"target_id": row.pk})
    path = f"profiles/{profile.pk}/start/"
    assert api.post(path, {"kind": "broadcast", "key": key()}).status_code == 409
    assert api.post(f"youtube/connections/{row.pk}/writes/", {"enabled": True}).status_code == 200
    assert api.post(path, {"kind": "broadcast", "key": key()}).status_code == 202
    assert google_api.writes() == []  # der Start selbst greift nicht auf das Netz zu


def test_disconnect_revokes_and_deletes(connection, administrator, as_user, google_api):
    response = as_user(administrator).post(f"youtube/connections/{connection.pk}/disconnect/")
    assert response.json()["revoked"] is True
    assert not google_api.simulator.refresh_tokens
    assert not YouTubeConnection.objects.exists()


# --- Ablauf -----------------------------------------------------------------------


def test_complete_broadcast(session, google_api, viewer, as_user):
    session.start().tick()
    assert session.run.state == "queued"
    created = session.external()
    assert created["status"]["privacyStatus"] == "private"
    assert created["contentDetails"]["enableAutoStart"] is False
    assert created["contentDetails"]["enableAutoStop"] is False
    spec = session.encode()
    assert spec["ingest"]["kind"] == "youtube"
    assert spec["ingest"]["url"].startswith("rtmps://")

    session.tick(3)
    assert session.row.life_cycle == "testing"  # Vorschau, noch nicht live
    api, path = as_user(viewer), f"profiles/{session.profile.pk}/"
    assert api.get(path).json()["status"] == "preview"
    session.tick(3)
    assert session.row.life_cycle == "testing"

    operation = control.go_live(session.profile.pk, user=None, key=key())
    session.tick(3)
    assert session.row.life_cycle == "live"
    operation.refresh_from_db()
    assert operation.state == "succeeded"
    summary = api.get(path).json()
    assert (summary["status"], summary["run"]["youtube"]["viewers"]) == ("live", 3)
    assert spec["ingest"]["key"] not in json.dumps(summary)

    session.stop()
    session.tick(3)
    assert session.row.external == "closed"
    assert session.external()["status"]["lifeCycleStatus"] == "complete"
    assert len(google_api.writes("liveBroadcasts")) == 1


def test_live_is_not_claimed_without_received_video(session, google_api, viewer, as_user):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(6)
    path = f"profiles/{session.profile.pk}/"
    assert as_user(viewer).get(path).json()["status"] == "live"
    google_api.receiving.clear()
    session.tick(1, seconds=31)
    assert as_user(viewer).get(path).json()["status"] == "encoding"


def test_encoder_without_ingest_never_goes_live(session, google_api):
    session.start(auto_go_live=True).tick()
    session.encode()
    google_api.receiving.clear()
    session.tick(5)
    assert session.row.life_cycle == "ready"
    assert google_api.writes("liveBroadcasts/transition") == []


def test_lost_insert_response_does_not_create_a_second_broadcast(session, google_api):
    google_api.faults["POST", "liveBroadcasts"] = (None, httpx.ReadTimeout("weg"))
    session.start().tick(6, seconds=20)
    assert len(google_api.simulator.broadcasts) == 1
    assert session.run.state == "queued"


def test_unsent_insert_is_repeated(session, google_api):
    google_api.faults["POST", "liveBroadcasts"] = httpx.ConnectError("weg")
    session.start().tick(6, seconds=20)
    assert len(google_api.simulator.broadcasts) == 1
    assert session.run.state == "queued"


def test_lost_transition_response_is_reconciled(session, google_api):
    session.start(auto_go_live=True, monitor_stream=False).tick()
    session.encode()
    google_api.faults["POST", "liveBroadcasts/transition"] = (None, httpx.ReadTimeout("weg"))
    session.tick(4, seconds=20)
    assert session.row.life_cycle == "live"
    assert len(google_api.writes("liveBroadcasts/transition")) == 1


def test_channel_without_live_permission(session, google_api):
    google_api.faults["POST", "liveBroadcasts"] = refusal(403, "liveStreamingNotEnabled")
    session.start().tick()
    assert session.run.state == "failed"
    assert "freigeschaltet" in session.run.error
    assert session.row.external == "unused"
    assert YouTubeConnection.objects.get().live_access == "not_enabled"


def test_pending_activation_is_shown_and_blocks_only_broadcasts(
    administrator, google_api, as_user, profile
):
    google_api.simulator.live_enabled = False
    api = as_user(administrator)
    steps = {step["key"]: step for step in api.get("setup/").json()["steps"]}
    assert steps["youtube"]["detail"] == "Noch kein Kanal autorisiert."
    assert steps["youtube_live"]["state"] == "optional"

    authorize(api, google_api)
    row = YouTubeConnection.objects.get()
    assert (row.status, row.live_access) == ("connected", "not_enabled")
    profile.target = row.target
    profile.save()
    steps = {step["key"]: step for step in api.get("setup/").json()["steps"]}
    assert steps["youtube"]["state"] == "done"
    assert "24 Stunden" in steps["youtube_live"]["detail"]
    path = f"profiles/{profile.pk}/readiness/?kind="
    checks = {c["key"]: c for c in api.get(f"{path}broadcast").json()["checks"]}
    assert checks["youtube_enabled"]["ok"] is False
    local = api.get(f"{path}local_test").json()["checks"]
    assert not any(check["key"].startswith("youtube") for check in local)

    google_api.simulator.live_enabled = True
    sync.run_sync(now=timezone.now() + timedelta(minutes=30))
    row.refresh_from_db()
    assert row.live_access == "not_enabled"
    sync.run_sync(now=timezone.now() + timedelta(minutes=61))
    row.refresh_from_db()
    assert row.live_access == "available"
    assert google_api.writes() == []


def test_activation_can_be_checked_on_request(connection, google_api, administrator, as_user):
    google_api.simulator.live_enabled = False
    url = f"youtube/connections/{connection.pk}/live-access/"
    body = as_user(administrator).post(url).json()
    assert body["connections"][0]["live_access"] == "not_enabled"
    assert google_api.writes() == []


def test_revoked_authorization(session, google_api, viewer, as_user):
    session.start().tick()
    session.encode()
    google_api.simulator.refresh_tokens.clear()
    google_api.simulator.access_tokens.clear()
    session.tick()
    assert YouTubeConnection.objects.get().status == "reauth_required"
    session.stop()
    session.tick()
    assert session.row.external == "unknown"
    path = f"profiles/{session.profile.pk}/"
    assert as_user(viewer).get(path).json()["status"] == "authorization_required"


def test_expired_access_token_is_renewed_once(session, google_api):
    google_api.simulator.access_tokens.clear()
    session.start().tick()
    assert session.run.state == "queued"


def test_quota_exhaustion_is_reported(session, google_api, viewer, as_user):
    google_api.faults["POST", "liveBroadcasts"] = refusal(403, "quotaExceeded")
    session.start().tick()
    assert QuotaUsage.objects.get().exhausted_at
    data = as_user(viewer).get("youtube/").json()["quota"]
    assert (data["exhausted"], data["control_available"]) == (True, False)


def test_steady_polling_fits_quota(session, google_api):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(6)
    before = QuotaUsage.objects.get().units
    session.tick(60, seconds=10)  # zehn Minuten im Regelbetrieb
    per_day = (QuotaUsage.objects.get().units - before) * 144
    assert per_day < 10_000


def test_two_profiles_use_separate_ingests(session, second_profile, google_api, runner):
    second_profile.target = session.profile.target
    second_profile.save()
    other = Session(google_api, runner, second_profile)
    session.start()
    other.start()
    session.tick()
    other.tick()
    first, second = session.encode(), other.encode()
    assert first["ingest"]["key"] != second["ingest"]["key"]
    assert session.row.broadcast_id != other.row.broadcast_id
    session.stop()
    session.tick(2)
    other.tick(4)
    assert other.run.state == "running"
    assert other.row.life_cycle == "testing"


def test_ingest_is_reused_between_sessions(session, google_api):
    for _ in range(2):
        session.start().tick()
        session.encode()
        session.tick(2)
        session.stop()
        session.tick(3)
    assert YouTubeStream.objects.count() == 1
    assert len(google_api.simulator.streams) == 1
    assert len(google_api.simulator.broadcasts) == 2


def test_stop_during_preparation_cleans_up(session, google_api):
    session.start()
    control.stop(session.profile.pk, user=None, key=key())
    session.tick(2)
    assert google_api.simulator.broadcasts == {}
    assert session.row.external == "unused"


def test_lock_prevents_go_live(session, connection):
    session.start().tick()
    session.encode()
    session.tick(3)
    YouTubeConnection.objects.update(writes_enabled=False)
    with pytest.raises(control.ControlError, match="Sendesperre"):
        control.go_live(session.profile.pk, user=None, key=key())
    # Beenden bleibt trotz Sperre möglich.
    session.stop()
    session.tick(3)
    assert session.row.external == "closed"


def test_broadcast_ended_on_youtube_stops_encoder(session, google_api):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(5)
    session.external()["status"]["lifeCycleStatus"] = "complete"
    session.tick(1, seconds=31)
    assert session.run.state == "stopping"


def test_foreign_broadcast_is_never_touched(session, google_api):
    session.start().tick()
    session.encode()
    session.external()["snippet"]["channelId"] = "UCfremd"
    session.tick()
    assert session.row.external == "unknown"
    before = google_api.writes()
    session.stop()
    session.tick(3)
    assert google_api.writes() == before


def test_existing_broadcast_can_be_selected(session, google_api, operator, as_user, connection):
    session.start().tick()
    control.stop(session.profile.pk, user=None, key=key())
    session.tick(2)
    existing = session.row.broadcast_id
    api, path = as_user(operator), f"profiles/{session.profile.pk}/youtube/broadcasts/"
    assert [row["id"] for row in api.get(path).json()["results"]] == [existing]
    assert api.post(path, {"broadcast_id": "fremd"}).status_code == 409
    assert api.post(path, {"broadcast_id": existing}).json()["assigned"] == existing
    session.start().tick(2)
    assert session.row.broadcast_id == existing
    assert len(google_api.writes("liveBroadcasts")) == 1


def test_metadata_update_applies_to_own_broadcast(session, operator, as_user):
    session.start().tick()
    row = session.profile.revisions.first()
    row.overrides["broadcast"] = {"title": "Neuer Titel", "privacy": "unlisted"}
    row.save()
    api = as_user(operator)
    assert api.post(f"profiles/{session.profile.pk}/youtube/metadata/").status_code == 204
    assert session.external()["snippet"]["title"] == "Neuer Titel"
    assert session.external()["status"]["privacyStatus"] == "unlisted"


# --- Zusicherungen ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("rtmps://a.rtmps.youtube.com/live2", True),
        ("rtmps://a.rtmps.youtube.com:443/live2", True),
        ("rtmp://a.rtmp.youtube.com/live2", False),
        ("rtmps://youtube.com.example.org/live2", False),
        ("rtmps://user@a.rtmps.youtube.com/live2", False),
        ("file:///etc/passwd", False),
    ],
)
def test_ingest_allowlist(url, allowed):
    assert provider.allowed_ingest(url) is allowed


def test_no_secret_reaches_events_audit_or_errors(session, google_api, caplog):
    session.start().tick()
    spec = session.encode()
    google_api.faults["GET", "liveBroadcasts"] = httpx.ConnectError("x")
    session.tick(4)
    session.stop()
    session.tick(3)
    row = YouTubeConnection.objects.get()
    secrets = [spec["ingest"]["key"], crypto.decrypt(row.refresh_token)]
    text = caplog.text + "".join(
        str(list(model.objects.values()))
        for model in (StreamRun, StreamOperation, AuditEvent, YouTubeBroadcast)
    )
    text += str(list(session.run.events.values()))
    assert not [secret for secret in secrets if secret in text]


def test_missing_key_after_restore_requires_reconnect(session, settings, google_api):
    from cryptography.fernet import Fernet

    settings.CREDENTIALS_KEYS = [Fernet.generate_key().decode()]
    session.start().tick()
    assert session.run.state == "failed"
    assert YouTubeConnection.objects.get().status == "reauth_required"


def test_key_rotation_keeps_credentials_readable(connection, settings):
    from cryptography.fernet import Fernet
    from django.core.management import call_command

    before = crypto.decrypt(connection.refresh_token)
    settings.CREDENTIALS_KEYS = [Fernet.generate_key().decode(), *settings.CREDENTIALS_KEYS]
    call_command("rotate_credentials_key", verbosity=0)
    settings.CREDENTIALS_KEYS = settings.CREDENTIALS_KEYS[:1]
    connection.refresh_from_db()
    assert crypto.decrypt(connection.refresh_token) == before


# --- Schutz vor ungewollter Veröffentlichung ----------------------------------------


def existing_broadcast(session):
    """Eine geplante, noch unbenutzte Sendung im Kanal."""
    session.start().tick()
    control.stop(session.profile.pk, user=None, key=key())
    session.tick(2)
    return session.external()


def test_automatic_start_cannot_be_adopted(session, google_api, operator, as_user):
    item = existing_broadcast(session)
    api, path = as_user(operator), f"profiles/{session.profile.pk}/youtube/broadcasts/"
    item["contentDetails"]["enableAutoStart"] = True
    assert "automatisch" in api.get(path).json()["results"][0]["problem"]
    assert api.post(path, {"broadcast_id": item["id"]}).status_code == 409

    # Nach der Auswahl umgestellt: Auch dann wird nichts gebunden.
    item["contentDetails"]["enableAutoStart"] = False
    assert api.post(path, {"broadcast_id": item["id"]}).status_code == 200
    item["contentDetails"]["enableAutoStart"] = True
    before = len(google_api.writes("liveBroadcasts/bind"))
    session.start().tick()
    assert session.run.state == "failed"
    assert len(google_api.writes("liveBroadcasts/bind")) == before


def test_adopted_visibility_is_shown_and_must_not_change(session, operator, as_user):
    item = existing_broadcast(session)
    item["status"]["privacyStatus"] = "unlisted"
    api, path = as_user(operator), f"profiles/{session.profile.pk}/"
    api.post(f"{path}youtube/broadcasts/", {"broadcast_id": item["id"]})
    plan = api.get(f"{path}readiness/?kind=broadcast").json()["plan"]
    assert (plan["existing"], plan["privacy"], plan["goes_live"]) == (True, "unlisted", False)
    item["status"]["privacyStatus"] = "public"
    session.start().tick()
    assert session.run.state == "failed"
    assert "Sichtbarkeit" in session.run.error


def test_public_broadcast_needs_separate_release(session, administrator, as_user, connection):
    with pytest.raises(control.ControlError, match="noch nicht freigegeben"):
        session.start(privacy="public")
    api = as_user(administrator)
    url = f"youtube/connections/{connection.pk}"
    api.expire_confirmation()
    assert api.post(f"{url}/public/", {"enabled": True}).status_code == 403
    api = as_user(administrator)
    assert api.post(f"{url}/public/", {"enabled": True}).status_code == 200
    session.start(privacy="public").tick()
    assert session.external()["status"]["privacyStatus"] == "public"
    # Zurückgenommen, bevor sie live ist: Die Sendung bleibt in der Vorschau.
    api.post(f"{url}/public/", {"enabled": False})
    session.encode()
    session.tick(3)
    control.go_live(session.profile.pk, user=None, key=key())
    session.tick(3)
    assert session.row.life_cycle == "testing"
    assert "nicht freigegeben" in session.row.error


def test_running_broadcast_cannot_be_made_public_without_release(session, operator, as_user):
    session.start().tick()
    row = session.profile.revisions.first()
    row.overrides["broadcast"] = {"privacy": "public"}
    row.save()
    api = as_user(operator)
    assert api.post(f"profiles/{session.profile.pk}/youtube/metadata/").status_code == 409
    assert session.external()["status"]["privacyStatus"] == "private"


def test_one_broadcast_serves_one_profile(session, second_profile, operator, as_user):
    item = existing_broadcast(session)
    second_profile.target = session.profile.target
    second_profile.save()
    api = as_user(operator)
    first = f"profiles/{session.profile.pk}/youtube/broadcasts/"
    second = f"profiles/{second_profile.pk}/youtube/broadcasts/"
    assert api.post(first, {"broadcast_id": item["id"]}).status_code == 200
    assert api.get(second).json()["results"] == []
    assert api.post(second, {"broadcast_id": item["id"]}).status_code == 409


def test_delayed_listing_does_not_create_a_second_broadcast(session, google_api, monkeypatch):
    google_api.faults["POST", "liveBroadcasts"] = (None, httpx.ReadTimeout("weg"))
    original, visible_after = sync._find_broadcast, session.now + timedelta(seconds=100)
    monkeypatch.setattr(
        sync,
        "_find_broadcast",
        lambda *args: original(*args) if session.now >= visible_after else None,
    )
    session.start().tick(16, seconds=20)
    assert len(google_api.simulator.broadcasts) == 1
    assert session.run.state == "queued"


def test_go_live_during_sync_is_not_lost(session, google_api):
    session.start().tick()
    session.encode()
    session.tick(3)
    stale = YouTubeBroadcast.objects.select_related("run", "connection").get(run=session.run)
    control.go_live(session.profile.pk, user=None, key=key())
    sync._save(stale)
    session.tick(3)
    assert session.row.life_cycle == "live"


def test_lock_set_during_sync_stops_the_insert(session, google_api, monkeypatch):
    original = sync._create_broadcast

    def locked_meanwhile(*args):
        YouTubeConnection.objects.update(writes_enabled=False)
        return original(*args)

    monkeypatch.setattr(sync, "_create_broadcast", locked_meanwhile)
    session.start().tick()
    assert google_api.writes("liveBroadcasts") == []
    assert session.run.state == "failed"


def test_broadcast_is_completed_even_after_long_outage(session, google_api):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(5)
    session.stop()
    session.tick(3, seconds=3600)
    assert session.external()["status"]["lifeCycleStatus"] == "complete"
    assert session.row.external == "closed"


def test_channel_with_open_broadcast_cannot_be_disconnected(
    session, connection, administrator, as_user
):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(5)
    session.stop()
    url = f"youtube/connections/{connection.pk}/disconnect/"
    assert as_user(administrator).post(url).status_code == 409
    session.tick(3)
    assert as_user(administrator).post(url).status_code == 200


def test_old_confirmation_does_not_count_as_live(session, viewer, as_user):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(5)
    path = f"profiles/{session.profile.pk}/"
    assert as_user(viewer).get(path).json()["status"] == "live"
    YouTubeBroadcast.objects.update(checked_at=timezone.now() - timedelta(minutes=3))
    assert as_user(viewer).get(path).json()["status"] == "unconfirmed"


# --- Dauerbetrieb -----------------------------------------------------------------


def go_live_with_rule(session, administrator, **recovery):
    row = session.profile.revisions.first()
    row.overrides["recovery"] = {"replace_lost_broadcast": True, **recovery}
    row.overrides["broadcast"] = {"auto_go_live": True}
    row.save()
    session.run = control.start(session.profile.pk, "broadcast", user=administrator, key=key()).run
    session.tick()
    session.encode()
    session.tick(5)
    assert session.row.life_cycle == "live"


def end_on_youtube(session):
    session.external()["status"]["lifeCycleStatus"] = "complete"
    report = session.runner.report(session.run.pk, "stopped")
    session.tick(1, seconds=31)
    session.runner.sync(report)


def test_lost_live_broadcast_is_replaced_only_by_rule(session, administrator, google_api):
    go_live_with_rule(session, administrator)
    first = session.run
    end_on_youtube(session)
    assert control.replace_due(timezone.now()) == 0  # erst nach der Wartezeit
    assert control.replace_due(timezone.now() + timedelta(minutes=2)) == 1
    assert control.replace_due(timezone.now() + timedelta(minutes=2)) == 0
    new = StreamRun.objects.exclude(pk=first.pk).get()
    assert (new.trigger, new.replacement) == ("replacement", 1)
    session.run = new
    session.tick()
    session.encode()
    session.tick(5)
    assert session.row.life_cycle == "live"
    assert len(google_api.simulator.broadcasts) == 2


@pytest.mark.parametrize("reason", ["rule", "stop", "emergency", "config", "account"])
def test_no_replacement_without_valid_approval(session, administrator, reason):
    go_live_with_rule(session, administrator)
    if reason == "rule":
        StreamRun.objects.update(config={**session.run.config, "recovery": {}})
    end_on_youtube(session)
    if reason == "stop":
        control.stop(session.profile.pk, user=None, key=key())
    elif reason == "emergency":
        control.emergency_stop(user=None, key=key())
    elif reason == "config":
        control.configuration.save(
            session.profile, {"broadcast": {"privacy": "unlisted"}}, user=None
        )
    elif reason == "account":
        administrator.is_active = False
        administrator.save()
    assert control.replace_due(timezone.now() + timedelta(minutes=2)) == 0
    assert StreamRun.objects.count() == 1


def test_encoder_can_pause_without_ending_the_broadcast(session, operator, as_user, google_api):
    session.start(auto_go_live=True).tick()
    session.encode()
    session.tick(5)
    api, path = as_user(operator), f"profiles/{session.profile.pk}/"
    assert api.post(f"{path}pause/", {"key": key()}).status_code == 202
    session.runner.sync()
    assert session.runner.runs[str(session.run.pk)]["paused"] is True
    google_api.receiving.clear()
    session.runner.sync(session.runner.report(session.run.pk, "paused"))
    session.tick(2, seconds=31)
    summary = api.get(path).json()
    assert (summary["status"], summary["pending_operation"]) == ("paused", None)
    assert session.external()["status"]["lifeCycleStatus"] == "live"
    assert api.post(f"{path}restart/", {"key": key()}).status_code == 409

    assert api.post(f"{path}continue/", {"key": key()}).status_code == 202
    session.encode()
    session.tick(2, seconds=31)
    assert api.get(path).json()["status"] == "live"
    assert len(google_api.simulator.broadcasts) == 1
