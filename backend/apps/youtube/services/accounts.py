"""Kanalverbindung: Autorisieren, Token erneuern, bestätigen, trennen."""

import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.streams.models import StreamingTarget, StreamRun

from ..models import YouTubeBroadcast, YouTubeConnection, YouTubeStream
from . import crypto
from .api import AuthorizationLost, GoogleClient, Rejected, Tokens

# Kleinster Umfang, der liveBroadcasts und liveStreams schreiben darf.
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
ATTEMPT_TTL = 600
VERIFY_EVERY = timedelta(days=7)
LIVE_RECHECK = timedelta(hours=1)
LIVE_REASONS = {
    "liveStreamingNotEnabled": YouTubeConnection.LiveAccess.NOT_ENABLED,
    "livePermissionBlocked": YouTubeConnection.LiveAccess.BLOCKED,
}


class NotConfigured(Exception):
    """OAuth-Zugang oder Verschlüsselungsschlüssel fehlt in der Serverkonfiguration."""


def missing_settings() -> list[str]:
    config = settings.YOUTUBE
    missing = [
        name
        for name, value in (
            ("GOOGLE_OAUTH_CLIENT_ID", config["CLIENT_ID"]),
            ("GOOGLE_OAUTH_CLIENT_SECRET", config["CLIENT_SECRET"]),
            ("CONTROL_BASE_URL", config["REDIRECT_URI"]),
        )
        if not value
    ]
    return missing if crypto.configured() else [*missing, "CREDENTIALS_KEYS"]


def authorization(session) -> str:
    """Startet eine Autorisierung; Zustand und PKCE-Prüfwert bleiben in der Serversitzung."""
    if missing := missing_settings():
        raise NotConfigured(f"Serverkonfiguration unvollständig: {', '.join(missing)}.")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    session["youtube_oauth"] = {
        "state": state,
        "verifier": crypto.encrypt(verifier),
        "expires": timezone.now().timestamp() + ATTEMPT_TTL,
    }
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    query = {
        "client_id": settings.YOUTUBE["CLIENT_ID"],
        "redirect_uri": settings.YOUTUBE["REDIRECT_URI"],
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        # Ohne erneute Zustimmung liefert Google bei Wiederverbindung kein Refresh-Token.
        "prompt": "consent select_account",
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
    }
    return f"{settings.YOUTUBE['AUTH_URL']}?{urlencode(query)}"


def redeem_state(session, state: str) -> str | None:
    """Prüfwert zu einem gültigen Zustand. Jeder Versuch ist danach verbraucht."""
    attempt = session.pop("youtube_oauth", None)
    if (
        not attempt
        or attempt["expires"] < timezone.now().timestamp()
        or not secrets.compare_digest(attempt["state"].encode(), state.encode())
    ):
        return None
    return crypto.decrypt(attempt["verifier"])


def _channel(client: GoogleClient, access: str) -> dict:
    items = client.call(
        "GET", "channels", access, params={"part": "id,snippet", "mine": "true"}
    ).get("items", [])
    if len(items) != 1:
        raise Rejected("Dem gewählten Google-Konto ist kein eindeutiger YouTube-Kanal zugeordnet.")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


def connect(code: str, verifier: str, *, user, client: GoogleClient) -> YouTubeConnection:
    tokens = client.exchange(code, verifier)
    if SCOPE not in tokens.scopes:
        client.revoke(tokens.access)
        raise Rejected("Die Berechtigung zum Verwalten von YouTube wurde nicht erteilt.")
    if not tokens.refresh:
        client.revoke(tokens.access)
        raise Rejected("Google hat keinen dauerhaften Zugriff erteilt. Bitte erneut verbinden.")
    channel = _channel(client, tokens.access)
    now = timezone.now()
    values = {
        "channel_title": channel["title"][:150],
        "scopes": tokens.scopes,
        "status": YouTubeConnection.Status.CONNECTED,
        "status_detail": "",
        "refresh_token": crypto.encrypt(tokens.refresh),
        "access_token": crypto.encrypt(tokens.access),
        "access_expires_at": now + timedelta(seconds=tokens.expires_in - 60),
        # Neue Zugangsdaten heben die Schreibsperre nie auf und lassen sie wieder greifen.
        "writes_enabled": False,
        "public_enabled": False,
        "connected_at": now,
        "connected_by": user,
        "verified_at": now,
    }
    with transaction.atomic():
        connection = (
            YouTubeConnection.objects.select_for_update().filter(channel_id=channel["id"]).first()
        )
        if connection is None:
            target = StreamingTarget.objects.create(
                kind=StreamingTarget.Kind.YOUTUBE, name=f"YouTube: {channel['title']}"[:150]
            )
            return YouTubeConnection.objects.create(
                target=target, channel_id=channel["id"], **values
            )
        for name, value in values.items():
            setattr(connection, name, value)
        connection.save()
        StreamingTarget.objects.filter(pk=connection.pk).update(
            active=True, name=f"YouTube: {channel['title']}"[:150]
        )
    return connection


def _store(connection: YouTubeConnection, tokens: Tokens) -> None:
    connection.access_token = crypto.encrypt(tokens.access)
    connection.access_expires_at = timezone.now() + timedelta(seconds=tokens.expires_in - 60)
    fields = ["access_token", "access_expires_at"]
    if tokens.refresh:
        connection.refresh_token = crypto.encrypt(tokens.refresh)
        fields.append("refresh_token")
    connection.save(update_fields=fields)


def lose_authorization(connection: YouTubeConnection, detail: str) -> None:
    connection.status = YouTubeConnection.Status.REAUTH
    connection.status_detail = detail[:300]
    connection.access_token, connection.access_expires_at = "", None
    connection.writes_enabled = connection.public_enabled = False
    connection.save(
        update_fields=[
            "status",
            "status_detail",
            "access_token",
            "access_expires_at",
            "writes_enabled",
            "public_enabled",
        ]
    )


def access_token(connection: YouTubeConnection, client: GoogleClient) -> str:
    """Gültiges Zugriffstoken; erneuert es bei Bedarf."""
    if connection.status != YouTubeConnection.Status.CONNECTED:
        raise AuthorizationLost("Für diesen Kanal ist eine neue Autorisierung nötig.")
    if (
        connection.access_token
        and connection.access_expires_at
        and connection.access_expires_at > timezone.now()
    ):
        return crypto.decrypt(connection.access_token)
    try:
        tokens = client.refresh(crypto.decrypt(connection.refresh_token))
    except AuthorizationLost as exc:
        lose_authorization(connection, str(exc))
        raise
    _store(connection, tokens)
    return tokens.access


def authorized_call(connection, client, method, path, *, params, body=None):
    """Aufruf mit höchstens einer Tokenerneuerung nach 401."""
    access = access_token(connection, client)
    try:
        return client.call(method, path, access, params=params, body=body)
    except AuthorizationLost:
        # 401 bedeutet: nicht ausgeführt. Eine Wiederholung ist deshalb unbedenklich.
        connection.access_token, connection.access_expires_at = "", None
        access = access_token(connection, client)
    try:
        return client.call(method, path, access, params=params, body=body)
    except AuthorizationLost as exc:
        lose_authorization(connection, str(exc))
        raise


def verify(connection: YouTubeConnection, client: GoogleClient) -> None:
    """Bestätigt die Berechtigung und aktualisiert die gespeicherten Kanalangaben."""
    items = authorized_call(
        connection, client, "GET", "channels", params={"part": "id,snippet", "mine": "true"}
    ).get("items", [])
    if not items or items[0]["id"] != connection.channel_id:
        lose_authorization(connection, "Die Berechtigung gehört nicht mehr zu diesem Kanal.")
        return
    connection.channel_title = items[0]["snippet"]["title"][:150]
    connection.verified_at = timezone.now()
    connection.save(update_fields=["channel_title", "verified_at"])


def note_live_access(connection: YouTubeConnection, reason: str = "") -> None:
    """Merkt sich, was YouTube zur Freischaltung geantwortet hat; leer bedeutet angenommen."""
    state = LIVE_REASONS.get(reason) if reason else YouTubeConnection.LiveAccess.AVAILABLE
    if state is None:
        return
    connection.live_access, connection.live_checked_at = state, timezone.now()
    connection.save(update_fields=["live_access", "live_checked_at"])


def check_live_access(connection: YouTubeConnection, client: GoogleClient) -> None:
    """Fragt lesend, ob der Kanal live senden darf. Legt nichts an."""
    try:
        authorized_call(
            connection,
            client,
            "GET",
            "liveBroadcasts",
            params={"part": "id", "broadcastStatus": "upcoming", "maxResults": 1},
        )
    except Rejected as exc:
        if exc.reason not in LIVE_REASONS:
            raise
        note_live_access(connection, exc.reason)
    else:
        note_live_access(connection)


def disconnect(connection: YouTubeConnection, client: GoogleClient) -> bool:
    """Widerruft bei Google und löscht alle lokalen YouTube-Daten des Kanals.

    Sendungen und Videos auf YouTube bleiben unverändert.
    """
    if YouTubeBroadcast.objects.filter(
        connection=connection, run__state__in=StreamRun.ACTIVE
    ).exists():
        raise Rejected("Über diesen Kanal läuft noch eine Sitzung. Bitte zuerst stoppen.")
    if YouTubeBroadcast.objects.filter(
        connection=connection,
        external=YouTubeBroadcast.External.OPEN,
        life_cycle__in=("testStarting", "testing", "liveStarting", "live"),
    ).exists():
        raise Rejected(
            "Eine Sendung ist auf YouTube noch nicht beendet. Ohne Verbindung ließe sie sich "
            "von hier nicht mehr beenden. Bitte das Ende abwarten."
        )
    try:
        revoked = client.revoke(crypto.decrypt(connection.refresh_token))
    except (crypto.CannotDecrypt, crypto.KeyMissing):
        revoked = False
    with transaction.atomic():
        YouTubeStream.objects.filter(connection=connection).delete()
        # Die Sitzung selbst ist ein eigener Betriebsnachweis; YouTube-Angaben entfallen.
        YouTubeBroadcast.objects.filter(connection=connection).delete()
        StreamingTarget.objects.filter(pk=connection.pk).delete()
    return revoked
