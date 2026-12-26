"""Abgleich der Sitzungen mit YouTube.

Je Durchlauf werden zuerst alle Zustände gesammelt gelesen und danach höchstens ein
nächster Schritt je Sitzung ausgeführt. Jede schreibende Aktion wird vor dem Aufruf
vermerkt. Bleibt ihr Ausgang unklar, entscheidet der nächste gelesene Zustand; es wird
nie blind ein zweites Mal angelegt.
"""

import logging
from datetime import datetime, timedelta
from itertools import batched

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.datasources.services import locks
from apps.streams.models import StreamRun
from apps.streams.services import control

from ..models import YouTubeAssignment, YouTubeBroadcast, YouTubeConnection, YouTubeStream
from . import accounts, crypto, quota
from .api import (
    AuthorizationLost,
    GoogleClient,
    QuotaExceeded,
    Rejected,
    Transient,
    Unclear,
    YouTubeError,
)

logger = logging.getLogger(__name__)
LOCK, LOCK_TTL = "youtube:sync", timedelta(minutes=3)
External, State = YouTubeBroadcast.External, StreamRun.State
MAX_ATTEMPTS = 12
# So lange kann eine angelegte Sendung in Listen noch fehlen. Vorher wird nie erneut angelegt.
INSERT_VISIBLE = timedelta(minutes=2)
TRANSITION_PATIENCE = timedelta(seconds=90)
STEADY_POLL = timedelta(seconds=30)
CONCLUDE_LIMIT = timedelta(minutes=30)
STATISTICS_EVERY = timedelta(minutes=2)
ON_AIR = ("testStarting", "testing", "liveStarting", "live")


PUBLIC_LOCKED = "Öffentliche Sendungen sind für diesen Kanal nicht freigegeben."
# Entscheidet die Steuerung nebenläufig; der Abgleich darf sie nie mit altem Stand überschreiben.
FOREIGN_FIELDS = {"run", "connection", "go_live", "scheduled_start"}


def _save(row) -> None:
    """Speichert die Beobachtungen des Abgleichs, ohne nebenläufige Aufträge zu überschreiben."""
    names = [f.name for f in row._meta.concrete_fields if f.name not in FOREIGN_FIELDS]
    with transaction.atomic():
        YouTubeBroadcast.objects.filter(pk=row.pk).update(**{n: getattr(row, n) for n in names})


def _allow(row, connection, *, live: bool = False) -> None:
    """Letzte Prüfung gegen den aktuellen Stand unmittelbar vor einem Schreibzugriff."""
    current = YouTubeConnection.objects.filter(pk=connection.pk).first()
    if current is None or not current.writes_enabled:
        raise Rejected("Die Sendesperre für diesen Kanal ist aktiv.")
    state = StreamRun.objects.values_list("state", flat=True).get(pk=row.run_id)
    if state not in StreamRun.ACTIVE or state == State.STOPPING:
        raise Rejected("Die Sitzung wurde inzwischen gestoppt.")
    if live and row.privacy not in ("private", "unlisted") and not current.public_enabled:
        raise Rejected(PUBLIC_LOCKED)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(text: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None


def open_rows():
    """Sitzungen, die extern noch etwas benötigen."""
    return YouTubeBroadcast.objects.filter(
        Q(run__state__in=StreamRun.ACTIVE) | Q(external__in=(External.OPEN, External.PENDING))
    ).select_related("run__profile", "connection")


def run_sync(client: GoogleClient | None = None, now: datetime | None = None) -> None:
    """Ein Durchlauf über alle Kanäle; höchstens einer gleichzeitig."""
    now = now or timezone.now()
    if not (
        open_rows().exists() or _verification_due(now).exists() or _live_check_due(now).exists()
    ):
        return
    try:
        with locks.job_lock(LOCK, LOCK_TTL) as renew, client or GoogleClient() as session:
            rows = [row for row in open_rows() if row.connection_id]
            _close_orphans()
            by_connection: dict = {}
            for row in rows:
                by_connection.setdefault(row.connection_id, []).append(row)
            for group in by_connection.values():
                if not renew():
                    return
                try:
                    _sync_connection(group[0].connection, group, session, now)
                except Exception:  # Ein Kanal darf den Abgleich der übrigen nicht aufhalten.
                    logger.exception("YouTube-Abgleich eines Kanals abgebrochen")
            for connection in _verification_due(now):
                _guarded(lambda c=connection: accounts.verify(c, session))
            for connection in _live_check_due(now):
                _guarded(lambda c=connection: accounts.check_live_access(c, session))
    except locks.LockHeld:
        logger.debug("YouTube-Abgleich läuft bereits.")


def _verification_due(now):
    return YouTubeConnection.objects.filter(
        status=YouTubeConnection.Status.CONNECTED, verified_at__lt=now - accounts.VERIFY_EVERY
    )


def _live_check_due(now):
    """Solange die Freischaltung aussteht, genügt eine lesende Nachfrage je Stunde."""
    return YouTubeConnection.objects.filter(
        status=YouTubeConnection.Status.CONNECTED,
        live_access=YouTubeConnection.LiveAccess.NOT_ENABLED,
        live_checked_at__lt=now - accounts.LIVE_RECHECK,
    )


def _guarded(action) -> None:
    try:
        action()
    except YouTubeError as exc:
        logger.warning("YouTube-Kanalprüfung: %s", exc)


def _close_orphans() -> None:
    """Sitzungen ohne Kanal können extern nicht mehr abgeglichen werden."""
    for row in open_rows().filter(connection__isnull=True):
        row.external = External.UNKNOWN
        row.save(update_fields=["external"])


def _sync_connection(connection, rows, client, now) -> None:
    try:
        if quota.state()["polling_available"] or any(_needs_control(row) for row in rows):
            _read_states(connection, rows, client, now)
        for row in rows:
            _step(row, connection, client, now)
        if quota.state()["statistics_available"]:
            _read_viewers(connection, rows, client, now)
    except AuthorizationLost as exc:
        for row in rows:
            _authorization_lost(row, str(exc))
    except (crypto.CannotDecrypt, crypto.KeyMissing) as exc:
        accounts.lose_authorization(connection, str(exc))
        for row in rows:
            _authorization_lost(row, str(exc))
    except QuotaExceeded as exc:
        for row in rows:
            _note(row, str(exc))
    except (Transient, Unclear, Rejected) as exc:
        # Sammelabfrage gescheitert: Der letzte bekannte Stand bleibt mit seinem Alter stehen.
        for row in rows:
            _note(row, str(exc))


def _needs_control(row) -> bool:
    return (
        row.run.state == State.PREPARING
        or not row.run.active
        or (row.go_live and row.life_cycle != "live")
    )


def _note(row, text: str) -> None:
    row.error = text[:300]
    YouTubeBroadcast.objects.filter(pk=row.pk).update(error=row.error)


def _authorization_lost(row, text: str) -> None:
    _note(row, text)
    if row.run.state == State.PREPARING:
        control.fail(row.run_id, f"Autorisierung erforderlich: {text}")
    if not row.run.active:
        _give_up(row, "Der Zustand auf YouTube ist ohne Autorisierung nicht feststellbar.")


def _give_up(row, text: str) -> None:
    row.external, row.error = External.UNKNOWN, text[:300]
    row.save(update_fields=["external", "error"])
    control.record(row.run, text, level="warning", source="youtube")


# --- Lesen ------------------------------------------------------------------------


def _read_states(connection, rows, client, now) -> None:
    known = {
        row.broadcast_id: row
        for row in rows
        if row.broadcast_id and (row.checked_at is None or _poll_due(row, now))
    }
    for ids in batched(known, 50, strict=False):
        items = accounts.authorized_call(
            connection,
            client,
            "GET",
            "liveBroadcasts",
            params={
                "part": "id,snippet,status,contentDetails",
                "id": ",".join(ids),
                "maxResults": 50,
            },
        ).get("items", [])
        found = {item["id"]: item for item in items}
        for broadcast_id in ids:
            _apply_broadcast(known[broadcast_id], found.get(broadcast_id), connection, now)
    streams = {row.stream_id: row for row in known.values() if row.stream_id and row.run.active}
    for ids in batched(streams, 50, strict=False):
        items = accounts.authorized_call(
            connection,
            client,
            "GET",
            "liveStreams",
            params={"part": "id,status", "id": ",".join(ids), "maxResults": 50},
        ).get("items", [])
        for item in items:
            _apply_stream(streams[item["id"]], item)


def _poll_due(row, now) -> bool:
    """Dicht nur während eines Wechsels; sonst alle 30 s, damit das Kontingent reicht."""
    changing = (
        not row.run.active
        or row.run.state in (State.PREPARING, State.STOPPING)
        or row.requested_transition
        or (row.go_live and row.life_cycle != "live" and row.attempts < 3)
        or (row.stream_status != "active" and now - row.run.created_at < timedelta(minutes=10))
    )
    return changing or now - row.checked_at >= STEADY_POLL


def _apply_broadcast(row, item: dict | None, connection, now) -> None:
    if item is None and row.insert_started_at and now - row.insert_started_at < INSERT_VISIBLE:
        return  # Frisch angelegte Sendungen können in Abfragen kurz fehlen.
    row.checked_at = now
    if item is None:
        row.external, row.life_cycle = External.CLOSED, ""
        row.error = "Die Sendung existiert auf YouTube nicht mehr."
        _save(row)
        if row.run.active:
            control.fail(row.run_id, row.error)
        return
    if item["snippet"].get("channelId") != connection.channel_id:
        # Niemals fremde Sendungen verändern.
        row.external, row.error = External.UNKNOWN, "Die Sendung gehört zu einem anderen Kanal."
        _save(row)
        if row.run.active:
            control.fail(row.run_id, row.error)
        return
    before, expected = row.life_cycle, row.privacy
    row.life_cycle = item["status"].get("lifeCycleStatus", "")
    row.privacy = item["status"].get("privacyStatus", "")
    row.bound = item["contentDetails"].get("boundStreamId") == row.stream_id != ""
    row.external = External.OPEN
    row.error = ""
    if row.requested_transition == {
        "testing": "testing",
        "live": "live",
        "complete": "complete",
    }.get(row.life_cycle):
        row.requested_transition, row.attempts, row.next_attempt_at = "", 0, None
    if row.life_cycle in ("complete", "revoked"):
        row.external = External.CLOSED
    try:
        _save(row)
    except IntegrityError:
        row.external, row.error = (
            External.UNKNOWN,
            "Diese Sendung verwendet bereits eine andere Sitzung.",
        )
        _save(row)
        control.fail(row.run_id, row.error)
        return
    if row.adopted and row.run.state == State.PREPARING:
        # Vor der ersten Bindung muss gelten, was beim Start angezeigt wurde.
        problem = _automatic(item)
        if not problem and expected and row.privacy != expected:
            problem = "Die Sichtbarkeit der ausgewählten Sendung wurde inzwischen geändert."
        if problem:
            _note(row, problem)
            control.fail(row.run_id, problem)
            return
    if before != row.life_cycle:
        control.record(row.run, f"YouTube-Sendung: {row.life_cycle}", source="youtube")
        if row.life_cycle == "live":
            control.confirm_live(row.run)
        if row.external == External.CLOSED and row.run.active:
            control.fail(row.run_id, "Die Sendung wurde auf YouTube beendet.")


def _automatic(item: dict) -> str:
    """Solche Sendungen gingen beim ersten Videobild ohne Freigabe auf Sendung."""
    details = item.get("contentDetails", {})
    if details.get("enableAutoStart") or details.get("enableAutoStop"):
        return (
            "Die Sendung startet oder endet laut YouTube automatisch. Bitte in YouTube Studio "
            "„Automatisch starten“ und „Automatisch beenden“ ausschalten."
        )
    return ""


def _apply_stream(row, item: dict) -> None:
    status = item.get("status", {})
    health = status.get("healthStatus", {})
    row.stream_status = status.get("streamStatus", "")
    row.health = health.get("status", "")
    row.health_issues = [
        {
            "severity": str(issue.get("severity", ""))[:20],
            "reason": str(issue.get("reason", ""))[:120],
        }
        for issue in health.get("configurationIssues", [])[:5]
    ]
    row.save(update_fields=["stream_status", "health", "health_issues"])


def _read_viewers(connection, rows, client, now) -> None:
    live = {
        row.broadcast_id: row
        for row in rows
        if row.life_cycle == "live"
        and row.run.active
        and (row.viewers_at is None or now - row.viewers_at >= STATISTICS_EVERY)
    }
    if not live:
        return
    items = accounts.authorized_call(
        connection,
        client,
        "GET",
        "videos",
        params={"part": "id,liveStreamingDetails", "id": ",".join(live)},
    ).get("items", [])
    numbers = {
        item["id"]: item.get("liveStreamingDetails", {}).get("concurrentViewers") for item in items
    }
    for broadcast_id, row in live.items():
        value = numbers.get(broadcast_id)
        # YouTube lässt das Feld weg, wenn die Zahl verborgen oder unbekannt ist.
        row.viewers = int(value) if value is not None else None
        row.viewers_at = now
        row.save(update_fields=["viewers", "viewers_at"])


# --- Schreiben --------------------------------------------------------------------


def _step(row, connection, client, now) -> None:
    run = StreamRun.objects.select_related("profile").get(pk=row.run_id)
    row.run = run
    row.go_live = YouTubeBroadcast.objects.values_list("go_live", flat=True).get(pk=row.pk)
    connection.writes_enabled = YouTubeConnection.objects.values_list(
        "writes_enabled", flat=True
    ).get(pk=connection.pk)
    if row.external in (External.CLOSED, External.UNKNOWN, External.UNUSED):
        return
    if row.next_attempt_at and row.next_attempt_at > now:
        return
    try:
        if not run.active or run.state == State.STOPPING:
            _conclude(row, connection, client, now)
        elif not connection.writes_enabled:
            if run.state == State.PREPARING:
                control.fail(run.pk, "Die Sendesperre für diesen Kanal ist aktiv.")
        elif run.state == State.PREPARING:
            _prepare(row, connection, client, now)
        else:
            _advance(row, connection, client, now)
    except (AuthorizationLost, QuotaExceeded):
        raise
    except Rejected as exc:
        _rejected(row, exc, now)
    except (Transient, Unclear) as exc:
        _retry_later(row, str(exc), now)
    except (IntegrityError, KeyError, ValueError) as exc:
        # Unerwartete Antwort: Die übrigen Sitzungen werden trotzdem abgeglichen.
        logger.exception("YouTube-Schritt fehlgeschlagen")
        _retry_later(row, f"Unerwartete Antwort ({type(exc).__name__}).", now)


def _retry_later(row, text: str, now) -> None:
    row.attempts += 1
    row.error = text[:300]
    row.next_attempt_at = now + timedelta(seconds=min(600, 10 * 2 ** min(row.attempts, 6)))
    row.save(update_fields=["attempts", "error", "next_attempt_at"])
    if row.attempts >= MAX_ATTEMPTS:
        if row.run.state == State.PREPARING:
            control.fail(row.run_id, text)
        elif not row.run.active:
            _give_up(row, f"Zustand auf YouTube ungeklärt: {text}")


def _rejected(row, exc: Rejected, now) -> None:
    if exc.reason in ("redundantTransition", "errorStreamInactive"):
        # Beides klärt der nächste gelesene Zustand.
        row.requested_transition = ""
        _retry_later(row, str(exc), now)
        return
    control.record(row.run, str(exc), level="error", source="youtube")
    if exc.reason in accounts.LIVE_REASONS:
        accounts.note_live_access(row.connection, exc.reason)
    if row.run.state == State.PREPARING:
        _note(row, str(exc))
        if row.external == External.PENDING:
            # Eindeutig abgelehnt: Extern existiert nichts.
            row.external = External.UNUSED
            row.save(update_fields=["external"])
        control.fail(row.run_id, str(exc))
        return
    row.requested_transition = ""
    _retry_later(row, str(exc), now)


def _prepare(row, connection, client, now) -> None:
    """Sendung, Ingest und Bindung herstellen. Jeder Schritt ist einzeln wiederholbar."""
    if not row.broadcast_id:
        _create_broadcast(row, connection, client, now)
        if not row.broadcast_id:
            return
    elif row.adopted and row.life_cycle not in ("created", "ready"):
        if row.life_cycle:
            raise Rejected("Die ausgewählte Sendung läuft bereits oder ist beendet.")
        return  # Zustand noch nicht gelesen
    if not row.stream_id:
        row.stream_id = _ensure_stream(row, connection, client).stream_id
        row.save(update_fields=["stream_id"])
    if not row.bound:
        _allow(row, connection)
        accounts.authorized_call(
            connection,
            client,
            "POST",
            "liveBroadcasts/bind",
            params={"part": "id,contentDetails", "id": row.broadcast_id, "streamId": row.stream_id},
        )
        row.bound = True
    row.attempts, row.next_attempt_at, row.error = 0, None, ""
    _save(row)
    control.mark_prepared(row.run_id)


def _create_broadcast(row, connection, client, now) -> None:
    if row.insert_started_at:
        # Früherer Versuch mit unklarem Ausgang: zuerst suchen.
        if found := _find_broadcast(row, connection, client):
            _created(row, found)
            return
        if now - row.insert_started_at < INSERT_VISIBLE:
            _retry_later(row, "Prüfe, ob YouTube die Sendung bereits angelegt hat.", now)
            return
    config = row.run.config["broadcast"]
    _allow(row, connection)
    row.insert_started_at = now
    row.save(update_fields=["insert_started_at"])
    try:
        item = accounts.authorized_call(
            connection,
            client,
            "POST",
            "liveBroadcasts",
            params={"part": "id,snippet,status,contentDetails"},
            body={
                "snippet": {
                    "title": config["title"],
                    "description": config["description"],
                    "scheduledStartTime": _iso(row.scheduled_start),
                },
                "status": {
                    "privacyStatus": config["privacy"],
                    "selfDeclaredMadeForKids": config["made_for_kids"],
                },
                "contentDetails": {
                    "enableAutoStart": False,
                    "enableAutoStop": False,
                    "enableDvr": config["dvr"],
                    "latencyPreference": config["latency"],
                    "monitorStream": {
                        "enableMonitorStream": config["monitor_stream"],
                        "broadcastStreamDelayMs": 0,
                    },
                },
            },
        )
    except (Rejected, Transient, QuotaExceeded, AuthorizationLost):
        # Sicher nicht angelegt; ein späterer Versuch darf direkt anlegen.
        row.insert_started_at = None
        row.save(update_fields=["insert_started_at"])
        raise
    _created(row, item)


def _created(row, item: dict) -> None:
    row.broadcast_id = item["id"]
    row.life_cycle = item["status"].get("lifeCycleStatus", "")
    row.privacy = item["status"].get("privacyStatus", "")
    row.external = External.OPEN
    _save(row)
    control.record(row.run, f"YouTube-Sendung {row.broadcast_id} angelegt", source="youtube")


def _find_broadcast(row, connection, client) -> dict | None:
    title = row.run.config["broadcast"]["title"]
    page = None
    for _ in range(4):
        params = {
            "part": "id,snippet,status,contentDetails",
            "broadcastStatus": "upcoming",
            "broadcastType": "all",
            "maxResults": 50,
        }
        data = accounts.authorized_call(
            connection,
            client,
            "GET",
            "liveBroadcasts",
            params={**params, **({"pageToken": page} if page else {})},
        )
        for item in data.get("items", []):
            snippet = item["snippet"]
            if (
                snippet.get("channelId") == connection.channel_id
                and snippet.get("title") == title
                and _parse(snippet.get("scheduledStartTime")) == row.scheduled_start
                and not YouTubeBroadcast.objects.filter(broadcast_id=item["id"])
                .exclude(pk=row.pk)
                .exists()
            ):
                return item
        page = data.get("nextPageToken")
        if not page:
            return None
    return None


def _stream_title(profile) -> str:
    return f"Datenstream {profile.pk}"


def _ensure_stream(row, connection, client) -> YouTubeStream:
    """Ein wiederverwendbarer Ingest je Profil; vorhandene werden am Titel erkannt."""
    profile = row.run.profile
    stored = YouTubeStream.objects.filter(connection=connection, profile=profile).first()
    if stored:
        items = accounts.authorized_call(
            connection, client, "GET", "liveStreams", params={"part": "id", "id": stored.stream_id}
        ).get("items", [])
        if items:
            return stored
        stored.delete()
    item = None
    page = None
    for _ in range(4):
        data = accounts.authorized_call(
            connection,
            client,
            "GET",
            "liveStreams",
            params={
                "part": "id,snippet,cdn",
                "mine": "true",
                "maxResults": 50,
                **({"pageToken": page} if page else {}),
            },
        )
        item = next(
            (i for i in data.get("items", []) if i["snippet"]["title"] == _stream_title(profile)),
            None,
        )
        page = data.get("nextPageToken")
        if item or not page:
            break
    if item is None:
        item = accounts.authorized_call(
            connection,
            client,
            "POST",
            "liveStreams",
            params={"part": "id,snippet,cdn,contentDetails"},
            body={
                "snippet": {"title": _stream_title(profile)},
                # Variabel, damit Änderungen der Auflösung keinen neuen Ingest erfordern.
                "cdn": {"ingestionType": "rtmp", "resolution": "variable", "frameRate": "variable"},
                "contentDetails": {"isReusable": True},
            },
        )
    info = item["cdn"]["ingestionInfo"]
    return YouTubeStream.objects.create(
        connection=connection,
        profile=profile,
        stream_id=item["id"],
        ingest_url=info.get("rtmpsIngestionAddress") or info["ingestionAddress"],
        stream_key=crypto.encrypt(info["streamName"]),
    )


def _transition(row, connection, client, target: str, now) -> None:
    if row.requested_transition == target and now - row.transition_at < TRANSITION_PATIENCE:
        return  # YouTube arbeitet noch; der nächste Abgleich zeigt das Ergebnis.
    if target != "complete":  # Beenden bleibt immer möglich.
        _allow(row, connection, live=target == "live")
    row.requested_transition, row.transition_at = target, now
    row.save(update_fields=["requested_transition", "transition_at"])
    item = accounts.authorized_call(
        connection,
        client,
        "POST",
        "liveBroadcasts/transition",
        params={"part": "id,status", "id": row.broadcast_id, "broadcastStatus": target},
    )
    control.record(row.run, f"YouTube-Wechsel angefordert: {target}", source="youtube")
    row.error = ""
    row.save(update_fields=["error"])
    logger.info("YouTube %s: %s", target, item.get("status", {}).get("lifeCycleStatus"))


def _advance(row, connection, client, now) -> None:
    """Vom Ingest über die Vorschau bis live. Nie ohne bestätigten Videoempfang."""
    if row.stream_status != "active" or row.life_cycle in ("live", "liveStarting", "testStarting"):
        return
    monitor = row.run.config["broadcast"]["monitor_stream"] and not row.adopted
    if row.life_cycle == "ready" and (monitor or _adopted_monitor(row, connection, client)):
        _transition(row, connection, client, "testing", now)
    elif row.life_cycle in ("ready", "testing") and row.go_live:
        _transition(row, connection, client, "live", now)


def _adopted_monitor(row, connection, client) -> bool:
    """Bei übernommenen Sendungen gilt deren eigene Einstellung zum Monitorstream."""
    if not row.adopted:
        return False
    items = accounts.authorized_call(
        connection,
        client,
        "GET",
        "liveBroadcasts",
        params={"part": "id,contentDetails", "id": row.broadcast_id},
    ).get("items", [])
    return bool(
        items and items[0]["contentDetails"].get("monitorStream", {}).get("enableMonitorStream")
    )


def _conclude(row, connection, client, now) -> None:
    """Sitzung ist lokal beendet: Sendung schließen und das Ergebnis bestätigen lassen."""
    if not row.broadcast_id:
        if row.insert_started_at and (found := _find_broadcast(row, connection, client)):
            _created(row, found)
        elif row.insert_started_at and now - row.insert_started_at < INSERT_VISIBLE:
            _retry_later(row, "Prüfe, ob YouTube die Sendung noch angelegt hat.", now)
            return
        else:
            row.external = External.UNUSED
            row.save(update_fields=["external"])
            return
    if row.life_cycle in ON_AIR:
        # Gezählt ab dem ersten Versuch: Auch nach langem Ausfall wird noch beendet.
        if row.conclude_started_at is None:
            row.conclude_started_at = now
            row.save(update_fields=["conclude_started_at"])
        elif row.conclude_started_at < now - CONCLUDE_LIMIT and row.checked_at:
            _give_up(row, "YouTube hat das Ende der Sendung nicht bestätigt.")
            return
        _transition(row, connection, client, "complete", now)
    elif row.life_cycle in ("created", "ready"):
        # Nie auf Sendung gewesen. Löschen wäre eine eigene, nicht beauftragte Aktion.
        row.external = External.UNUSED
        row.save(update_fields=["external"])
        control.record(
            row.run,
            "Die Sendung war nie live und bleibt als geplante Sendung im Kanal stehen.",
            source="youtube",
        )


# --- Aktionen aus der Oberfläche --------------------------------------------------


@transaction.atomic
def recheck(row: YouTubeBroadcast) -> None:
    """Erneuter begrenzter Abgleich einer ungeklärten Sendung."""
    row.external = External.OPEN if row.broadcast_id else External.PENDING
    row.attempts, row.next_attempt_at, row.checked_at, row.error = 0, None, None, ""
    row.requested_transition, row.transition_at = "", None
    row.conclude_started_at = None
    _save(row)


def upcoming(connection, client: GoogleClient, profile=None) -> list[dict]:
    """Vorhandene geplante Sendungen zur ausdrücklichen Auswahl für ein Profil."""
    data = accounts.authorized_call(
        connection,
        client,
        "GET",
        "liveBroadcasts",
        params={
            "part": "id,snippet,status,contentDetails",
            "broadcastStatus": "upcoming",
            "broadcastType": "all",
            "maxResults": 50,
        },
    )
    used = set(
        YouTubeBroadcast.objects.filter(
            Q(external__in=(External.OPEN, External.PENDING)) | Q(run__state__in=StreamRun.ACTIVE)
        ).values_list("broadcast_id", flat=True)
    ) | set(
        YouTubeAssignment.objects.exclude(profile=profile).values_list("broadcast_id", flat=True)
    )
    return [
        {
            "id": item["id"],
            "title": item["snippet"]["title"],
            "scheduled_start": item["snippet"].get("scheduledStartTime"),
            "privacy": item["status"].get("privacyStatus"),
            "life_cycle": item["status"].get("lifeCycleStatus"),
            "problem": _automatic(item) or None,
        }
        for item in data.get("items", [])
        if item["snippet"].get("channelId") == connection.channel_id and item["id"] not in used
    ]


def assign(profile, connection, broadcast_id: str, client: GoogleClient) -> YouTubeAssignment:
    match = next(
        (item for item in upcoming(connection, client, profile) if item["id"] == broadcast_id), None
    )
    if match is None:
        raise Rejected("Diese Sendung steht auf dem verbundenen Kanal nicht zur Auswahl.")
    if match["problem"]:
        raise Rejected(match["problem"])
    try:
        with transaction.atomic():
            return YouTubeAssignment.objects.update_or_create(
                profile=profile,
                defaults={
                    "connection": connection,
                    "broadcast_id": broadcast_id,
                    "title": match["title"][:150],
                    "privacy": match["privacy"] or "",
                },
            )[0]
    except IntegrityError as exc:
        raise Rejected("Diese Sendung wurde gerade einem anderen Profil zugeordnet.") from exc


def update_metadata(row: YouTubeBroadcast, config: dict, client: GoogleClient) -> None:
    """Überträgt Titel, Beschreibung und Sichtbarkeit in die laufende Sendung."""
    connection = row.connection
    if row.external != External.OPEN or connection is None:
        raise Rejected("Es gibt keine offene Sendung auf YouTube.")
    if not connection.writes_enabled:
        raise Rejected("Die Sendesperre für diesen Kanal ist aktiv.")
    if config["privacy"] == "public" and not connection.public_enabled:
        raise Rejected(PUBLIC_LOCKED)
    items = accounts.authorized_call(
        connection,
        client,
        "GET",
        "liveBroadcasts",
        params={"part": "id,snippet,status", "id": row.broadcast_id},
    ).get("items", [])
    if not items or items[0]["snippet"].get("channelId") != connection.channel_id:
        raise Rejected("Die Sendung gehört nicht zum verbundenen Kanal.")
    accounts.authorized_call(
        connection,
        client,
        "PUT",
        "liveBroadcasts",
        params={"part": "id,snippet,status"},
        body={
            "id": row.broadcast_id,
            "snippet": {
                "title": config["title"],
                "description": config["description"],
                "scheduledStartTime": items[0]["snippet"]["scheduledStartTime"],
            },
            "status": {"privacyStatus": config["privacy"]},
        },
    )
    row.checked_at = None
    row.save(update_fields=["checked_at"])
