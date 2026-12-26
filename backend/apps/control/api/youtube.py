import contextlib

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.streams.models import StreamProfile
from apps.streams.services import configuration
from apps.youtube.models import YouTubeAssignment, YouTubeBroadcast, YouTubeConnection
from apps.youtube.services import accounts, quota, sync
from apps.youtube.services.api import GoogleClient, YouTubeError

from .. import roles
from ..models import AuditEvent
from ..services import audit
from . import serializers as s
from .base import ControlView, ProfileView, Refused


def _data() -> dict:
    missing = accounts.missing_settings()
    return {
        "test_provider": settings.YOUTUBE["TEST_PROVIDER"],
        "configured": not missing,
        "missing_settings": missing,
        "redirect_uri": settings.YOUTUBE["REDIRECT_URI"],
        "scope": accounts.SCOPE,
        "connections": YouTubeConnection.objects.order_by("channel_title"),
        "quota": quota.state(),
    }


def _external(function, *args, **kwargs):
    try:
        with GoogleClient() as client:
            return function(*args, client=client, **kwargs)
    except YouTubeError as exc:
        raise Refused(str(exc)) from exc


class YouTubeView(ControlView):
    @extend_schema(
        operation_id="control_youtube", summary="YouTube-Anbindung", responses=s.YouTubeSerializer
    )
    def get(self, request):
        return Response(s.YouTubeSerializer(_data()).data)


class ConnectView(ControlView):
    write_permission = roles.YOUTUBE
    audit_action = "youtube_verbinden"

    @extend_schema(
        operation_id="control_youtube_connect",
        summary="Autorisierung bei Google beginnen",
        request=None,
        responses=s.AuthorizationSerializer,
    )
    def post(self, request):
        self.require_confirmation()
        try:
            url = accounts.authorization(request.session)
        except accounts.NotConfigured as exc:
            raise Refused(str(exc)) from exc
        audit.log(self.audit_action, request=request, label="YouTube", detail="begonnen")
        return Response({"authorization_url": url})


class CallbackView(ControlView):
    """Rücksprung von Google.

    OAuth verlangt hier GET. Wirksam ist der Aufruf nur mit dem einmaligen Zustand aus der
    eigenen Sitzung, der zuvor per POST und CSRF-Prüfung entstanden ist.
    """

    read_permission = roles.YOUTUBE
    schema = None

    def get(self, request):
        def back(outcome: str):
            # Festes eigenes Ziel; kein Rücksprung aus Parametern.
            return HttpResponseRedirect(f"/control/youtube/?ergebnis={outcome}")

        def rejected(detail: str, outcome: str):
            audit.log(
                "youtube_verbinden",
                request=request,
                label="YouTube",
                result=AuditEvent.Result.REJECTED,
                detail=detail,
            )
            return back(outcome)

        verifier = accounts.redeem_state(request.session, request.query_params.get("state", ""))
        if verifier is None:
            return rejected("Ungültiger oder abgelaufener Zustand", "abgelaufen")
        code = request.query_params.get("code")
        if not code:
            return rejected("Bei Google abgelehnt", "abgelehnt")
        try:
            with GoogleClient() as client:
                connection = accounts.connect(code, verifier, user=request.user, client=client)
        except YouTubeError as exc:
            return rejected(str(exc), "fehler")
        audit.log("youtube_verbinden", request=request, target=connection, detail="verbunden")
        # Nur Auskunft: Ein Fehler hier ändert nichts an der gelungenen Verbindung.
        with contextlib.suppress(YouTubeError), GoogleClient() as client:
            accounts.check_live_access(connection, client)
        return back("verbunden")


class ConnectionView(ControlView):
    write_permission = roles.YOUTUBE

    def connection(self) -> YouTubeConnection:
        row = YouTubeConnection.objects.filter(pk=self.kwargs["connection_id"]).first()
        if row is None:
            raise Http404
        return row


class WritesView(ConnectionView):
    audit_action = "youtube_sendesperre"

    @extend_schema(
        operation_id="control_youtube_writes",
        summary="Externe Sendungen für einen Kanal freigeben oder sperren",
        request=s.WritesSerializer,
        responses=s.YouTubeSerializer,
    )
    def post(self, request, connection_id):
        row = self.connection()
        enabled = self.data(s.WritesSerializer)["enabled"]
        if enabled:
            self.require_confirmation()
            if row.status != YouTubeConnection.Status.CONNECTED:
                raise Refused("Für diesen Kanal ist zuerst eine neue Autorisierung nötig.")
        row.writes_enabled = enabled
        if not enabled:
            row.public_enabled = False
        row.save(update_fields=["writes_enabled", "public_enabled"])
        audit.log(
            self.audit_action,
            request=request,
            target=row,
            detail="freigegeben" if enabled else "gesperrt",
        )
        return Response(s.YouTubeSerializer(_data()).data)


class PublicView(ConnectionView):
    audit_action = "youtube_oeffentlich"

    @extend_schema(
        operation_id="control_youtube_public",
        summary="Öffentliche Sendungen eines Kanals freigeben oder sperren",
        description="Gilt zusätzlich zur Sendesperre. Neu verbundene Kanäle sind gesperrt.",
        request=s.WritesSerializer,
        responses=s.YouTubeSerializer,
    )
    def post(self, request, connection_id):
        row = self.connection()
        enabled = self.data(s.WritesSerializer)["enabled"]
        if enabled:
            self.require_confirmation()
            if not row.writes_enabled:
                raise Refused("Bitte zuerst externe Sendungen für diesen Kanal freigeben.")
        row.public_enabled = enabled
        row.save(update_fields=["public_enabled"])
        audit.log(
            self.audit_action,
            request=request,
            target=row,
            detail="freigegeben" if enabled else "gesperrt",
        )
        return Response(s.YouTubeSerializer(_data()).data)


class LiveAccessView(ConnectionView):
    audit_action = "youtube_freischaltung_pruefen"

    @extend_schema(
        operation_id="control_youtube_live_access",
        summary="Livestream-Freischaltung des Kanals lesend prüfen",
        description="Legt keine Sendung an und startet nichts.",
        request=None,
        responses=s.YouTubeSerializer,
    )
    def post(self, request, connection_id):
        row = self.connection()
        _external(accounts.check_live_access, row)
        audit.log(self.audit_action, request=request, target=row, detail=row.live_access)
        return Response(s.YouTubeSerializer(_data()).data)


class DisconnectView(ConnectionView):
    audit_action = "youtube_trennen"

    @extend_schema(
        operation_id="control_youtube_disconnect",
        summary="Zugriff widerrufen und lokale YouTube-Daten löschen",
        description="Videos und Sendungen auf YouTube bleiben unverändert.",
        request=None,
        responses=s.DisconnectSerializer,
    )
    def post(self, request, connection_id):
        self.require_confirmation()
        row = self.connection()
        label = str(row)
        revoked = _external(accounts.disconnect, row)
        audit.log(
            self.audit_action,
            request=request,
            label=label,
            detail="widerrufen" if revoked else "lokal gelöscht, Widerruf unbestätigt",
        )
        detail = (
            "Zugriff widerrufen und lokale Daten gelöscht."
            if revoked
            else "Lokale Daten gelöscht. Google hat den Widerruf nicht bestätigt; bitte den "
            "Zugriff zusätzlich unter https://myaccount.google.com/permissions entfernen."
        )
        return Response({"revoked": revoked, "detail": detail})


def _connection_of(profile: StreamProfile) -> YouTubeConnection:
    row = YouTubeConnection.objects.filter(target_id=profile.target_id).first()
    if row is None:
        raise Refused("Dem Profil ist kein YouTube-Kanal zugeordnet.")
    return row


class UpcomingView(ProfileView):
    write_permission = roles.BROADCAST
    audit_action = "youtube_sendung_zuordnen"

    def _assigned(self, profile):
        return (
            YouTubeAssignment.objects.filter(profile=profile)
            .values_list("broadcast_id", flat=True)
            .first()
        )

    @extend_schema(
        operation_id="control_youtube_upcoming",
        summary="Vorhandene geplante Sendungen des Kanals",
        responses=s.UpcomingListSerializer,
    )
    def get(self, request, profile_id):
        profile = self.profile(roles.BROADCAST)
        rows = _external(sync.upcoming, _connection_of(profile), profile=profile)
        return Response({"assigned": self._assigned(profile), "results": rows})

    @extend_schema(
        operation_id="control_youtube_assign",
        summary="Vorhandene Sendung für den nächsten Start auswählen oder abwählen",
        request=s.AssignSerializer,
        responses=s.UpcomingListSerializer,
    )
    def post(self, request, profile_id):
        profile = self.profile()
        broadcast_id = self.data(s.AssignSerializer)["broadcast_id"]
        connection = _connection_of(profile)
        if broadcast_id is None:
            YouTubeAssignment.objects.filter(profile=profile).delete()
        else:
            _external(sync.assign, profile, connection, broadcast_id)
        audit.log(self.audit_action, request=request, target=profile, detail=broadcast_id or "–")
        rows = _external(sync.upcoming, connection, profile=profile)
        return Response({"assigned": self._assigned(profile), "results": rows})


class MetadataView(ProfileView):
    write_permission = roles.BROADCAST
    audit_action = "youtube_metadaten"

    @extend_schema(
        operation_id="control_youtube_metadata",
        summary="Gespeicherte Metadaten in die laufende Sendung übertragen",
        request=None,
        responses={204: None},
    )
    def post(self, request, profile_id):
        profile = self.profile()
        self.require_confirmation()
        run = configuration.active_run(profile)
        row = YouTubeBroadcast.objects.select_related("connection").filter(run=run).first()
        if run is None or row is None:
            raise Refused("Es läuft keine YouTube-Sendung dieses Profils.")
        config = configuration.effective(profile)["broadcast"]
        _external(sync.update_metadata, row, config)
        for key in ("title", "description", "privacy"):
            run.config["broadcast"][key] = config[key]
        run.save(update_fields=["config"])
        audit.log(
            self.audit_action,
            request=request,
            target=profile,
            changes={"title": config["title"], "privacy": config["privacy"]},
        )
        return Response(status=204)


class RecheckView(ProfileView):
    write_permission = roles.OPERATE
    audit_action = "youtube_abgleichen"

    @extend_schema(
        operation_id="control_youtube_recheck",
        summary="Ungeklärten Zustand der letzten Sendung erneut abgleichen",
        request=None,
        responses={204: None},
    )
    def post(self, request, profile_id):
        profile = self.profile()
        row = (
            YouTubeBroadcast.objects.filter(run__profile=profile, external="unknown")
            .order_by("-run__created_at")
            .first()
        )
        if row is None or row.connection_id is None:
            raise Refused("Es gibt keine ungeklärte Sendung.")
        sync.recheck(row)
        audit.log(self.audit_action, request=request, target=profile)
        return Response(status=204)
