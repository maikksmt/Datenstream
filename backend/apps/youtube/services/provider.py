"""YouTube als Sendeplattform der Streamsteuerung (Vertrag: streams.services.broadcasting).

Diese Funktionen laufen in Transaktionen der Steuerung und greifen nie auf das Netz zu.
Den Abgleich mit YouTube übernimmt services/sync.py.
"""

from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.utils import timezone

from apps.dashboards.modules import Check
from apps.streams.models import StreamProfile, StreamRun

from ..models import (
    YouTubeAssignment,
    YouTubeBroadcast,
    YouTubeConnection,
    YouTubeStream,
)
from . import accounts, crypto, quota

External = YouTubeBroadcast.External


Live = YouTubeConnection.LiveAccess
LIVE_OK = {Live.UNKNOWN: None, Live.AVAILABLE: True, Live.NOT_ENABLED: False, Live.BLOCKED: False}
LIVE_TEXT = {
    Live.UNKNOWN: "Noch nicht geprüft; das ist erst mit verbundenem Kanal möglich.",
    Live.AVAILABLE: "YouTube weist Livestreams dieses Kanals nicht ab.",
    Live.NOT_ENABLED: "YouTube hat Livestreams für diesen Kanal noch nicht freigeschaltet. "
    "Die erste Freischaltung dauert bis zu 24 Stunden; geprüft wird stündlich.",
    Live.BLOCKED: "YouTube hat Livestreams für diesen Kanal gesperrt. Näheres in YouTube Studio.",
}


def connection_of(profile: StreamProfile) -> YouTubeConnection | None:
    return YouTubeConnection.objects.filter(target_id=profile.target_id).first()


PRIVACY = {"private": "privat", "unlisted": "nicht gelistet", "public": "öffentlich"}


def _assignment(profile, connection) -> YouTubeAssignment | None:
    if connection is None:
        return None
    return YouTubeAssignment.objects.filter(profile=profile, connection=connection).first()


def plan(profile: StreamProfile, config: dict) -> dict:
    """Was der nächste Start tatsächlich täte; Grundlage der Bestätigung in der Oberfläche."""
    connection = connection_of(profile)
    assignment = _assignment(profile, connection)
    wanted = config["broadcast"]
    return {
        "channel": connection.channel_title if connection else None,
        "test_provider": settings.YOUTUBE["TEST_PROVIDER"],
        "existing": assignment is not None,
        "title": assignment.title if assignment else wanted["title"],
        "privacy": (assignment.privacy or None) if assignment else wanted["privacy"],
        "goes_live": wanted["auto_go_live"],
    }


def checks(profile: StreamProfile, config: dict) -> list[Check]:
    connection = connection_of(profile)
    missing = accounts.missing_settings()
    connected = connection is not None and connection.status == YouTubeConnection.Status.CONNECTED
    writes = connected and connection.writes_enabled
    live = connection.live_access if connected else Live.UNKNOWN
    budget = quota.state()
    wanted = plan(profile, config)
    visibility = PRIVACY.get(wanted["privacy"], "unbekannt")
    # Unbekannt zählt wie öffentlich.
    needs_release = wanted["privacy"] not in ("private", "unlisted")
    released = connected and connection.public_enabled
    return [
        Check(
            "youtube_configured",
            "Google-Zugang eingerichtet",
            not missing,
            "Die Serverkonfiguration ist vollständig."
            if not missing
            else f"Es fehlt: {', '.join(missing)}.",
            blocking=True,
        ),
        Check(
            "youtube_connected",
            "YouTube-Kanal verbunden",
            connected,
            f"Verbunden mit {connection.channel_title}."
            if connected
            else (connection.status_detail if connection else "") or "Kein Kanal verbunden.",
            blocking=True,
        ),
        Check(
            "youtube_writes",
            "Externe Sendungen freigegeben",
            writes,
            "Schreibzugriffe sind für diesen Kanal freigegeben."
            if writes
            else "Die Sendesperre für diesen Kanal ist aktiv.",
            blocking=True,
        ),
        Check(
            "youtube_quota",
            "YouTube-Kontingent",
            budget["control_available"],
            f"Heute geschätzt {budget['used']} von {budget['limit']} Einheiten verbraucht.",
            blocking=True,
        ),
        Check(
            "youtube_privacy",
            "Sichtbarkeit geprüft",
            released or not needs_release,
            (
                f"Die ausgewählte Sendung „{wanted['title']}“ ist „{visibility}“."
                if wanted["existing"]
                else f"Die Sendung wird „{visibility}“ angelegt."
            )
            + (
                ""
                if released or not needs_release
                else " Öffentliche Sendungen sind für diesen Kanal noch nicht freigegeben."
            ),
            blocking=True,
        ),
        Check(
            "youtube_enabled",
            "Livestreaming auf dem Kanal freigeschaltet",
            LIVE_OK[live],
            LIVE_TEXT[live],
            blocking=True,
        ),
    ]


def begin(run: StreamRun) -> None:
    connection = connection_of(run.profile)
    # Volle Sekunde, die auf diesem Kanal noch keine andere Sitzung verwendet.
    moment = (timezone.now() + timedelta(seconds=30)).replace(microsecond=0)
    while YouTubeBroadcast.objects.filter(connection=connection, scheduled_start=moment).exists():
        moment += timedelta(seconds=1)
    assignment = _assignment(run.profile, connection)
    YouTubeBroadcast.objects.create(
        run=run,
        connection=connection,
        scheduled_start=moment,
        adopted=assignment is not None,
        broadcast_id=assignment.broadcast_id if assignment else "",
        privacy=assignment.privacy if assignment else run.config["broadcast"]["privacy"],
        go_live=run.config["broadcast"]["auto_go_live"],
    )
    if assignment:
        assignment.delete()


def go_live(run: StreamRun) -> None:
    row = YouTubeBroadcast.objects.select_for_update().get(run=run)
    if row.life_cycle in ("complete", "revoked"):
        raise ValueError("Die Sendung ist auf YouTube bereits beendet.")
    if row.connection is None or not row.connection.writes_enabled:
        raise ValueError("Die Sendesperre für diesen Kanal ist aktiv.")
    if row.go_live:
        return
    row.go_live, row.attempts, row.next_attempt_at, row.error = True, 0, None, ""
    row.save(update_fields=["go_live", "attempts", "next_attempt_at", "error"])


def allowed_ingest(url: str) -> bool:
    """Nur verschlüsselte Ingest-Adressen von YouTube, auch wenn die API anderes meldet."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    return (
        parts.scheme == "rtmps"
        and (host.endswith(".youtube.com") or host.endswith(".rtmps.youtube.com"))
        and parts.username is None
        and not parts.query
    )


def ingest(run: StreamRun) -> dict:
    row = YouTubeBroadcast.objects.select_related("connection").get(run=run)
    stream = YouTubeStream.objects.filter(
        connection=row.connection, profile=run.profile, stream_id=row.stream_id
    ).first()
    if stream is None:
        raise ValueError("Für diese Sitzung gibt es keinen YouTube-Ingest.")
    try:
        key = crypto.decrypt(stream.stream_key)
    except (crypto.CannotDecrypt, crypto.KeyMissing) as exc:
        raise ValueError("Der Streamschlüssel ist nicht entschlüsselbar.") from exc
    if settings.YOUTUBE["TEST_PROVIDER"]:
        # Der Testprovider sendet ausschließlich an das lokale Testziel des Runners.
        return {"kind": "test", "url": "", "key": key}
    if not allowed_ingest(stream.ingest_url):
        raise ValueError("Die Ingest-Adresse gehört nicht zu YouTube.")
    return {"kind": "youtube", "url": stream.ingest_url, "key": key}


def state(run: StreamRun) -> dict | None:
    row = YouTubeBroadcast.objects.select_related("connection").filter(run=run).first()
    if row is None:
        return None
    return {
        "test_provider": settings.YOUTUBE["TEST_PROVIDER"],
        "channel": row.connection.channel_title if row.connection else None,
        "broadcast_id": row.broadcast_id or None,
        "watch_url": f"https://www.youtube.com/watch?v={row.broadcast_id}"
        if row.broadcast_id and not settings.YOUTUBE["TEST_PROVIDER"]
        else None,
        "studio_url": f"https://studio.youtube.com/video/{row.broadcast_id}/livestreaming"
        if row.broadcast_id and not settings.YOUTUBE["TEST_PROVIDER"]
        else None,
        "adopted": row.adopted,
        "external": row.external,
        "life_cycle": row.life_cycle or None,
        "privacy": row.privacy or None,
        "stream_status": row.stream_status or None,
        "health": row.health or None,
        "health_issues": row.health_issues,
        "viewers": row.viewers,
        "viewers_at": row.viewers_at,
        "checked_at": row.checked_at,
        "go_live_requested": row.go_live,
        "error": row.error or None,
    }
