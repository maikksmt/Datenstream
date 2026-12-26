"""Gemeinsame Absicherung aller Ansichten des Control Centers."""

import time

from django.db import transaction
from django.http import Http404
from rest_framework import exceptions, serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.views import APIView

from apps.streams.models import StreamProfile
from apps.streams.services.configuration import RevisionConflict
from apps.streams.services.control import ControlError
from apps.streams.services.permissions import may

from .. import roles
from ..models import AuditEvent
from ..services import audit
from . import openapi  # noqa: F401 (registriert die Beschreibung der Anmeldung)

CONFIRM_SECONDS = 600


class Session(SessionAuthentication):
    """Django-Sitzung mit CSRF-Prüfung; 401 statt 403 ohne Anmeldung."""

    def authenticate_header(self, request):
        return "Session"


class ConfirmationRequired(exceptions.PermissionDenied):
    default_code = "confirmation_required"
    default_detail = "Bitte mit dem Passwort bestätigen."


class Conflict(exceptions.APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "Der Zustand hat sich geändert. Bitte neu laden."


class Refused(exceptions.APIException):
    """Fachlich abgelehnte Aktion mit verständlicher Begründung."""

    status_code = 409
    default_code = "refused"


class RolePermission(BasePermission):
    message = "Für diese Aktion fehlt die Berechtigung."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False
        needed = view.read_permission if request.method in SAFE_METHODS else view.write_permission
        # Eine Ansicht ohne ausdrückliches Schreibrecht nimmt keine Änderungen an.
        return needed is not None and user.has_perms([roles.VIEW, needed])


class ControlView(APIView):
    authentication_classes = [Session]
    permission_classes = [RolePermission]
    throttle_classes = []
    read_permission: str | None = roles.VIEW
    write_permission: str | None = None

    def permission_denied(self, request, message=None, code=None):
        if request.user is None or not request.user.is_authenticated:
            raise exceptions.NotAuthenticated("Bitte anmelden.")
        super().permission_denied(request, message, code)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response.setdefault("Cache-Control", "no-store")
        return response

    def handle_exception(self, exc):
        if isinstance(exc, ControlError):
            exc = Refused(str(exc))
        elif isinstance(exc, RevisionConflict):
            exc = Conflict("Die Konfiguration wurde inzwischen geändert. Bitte neu laden.")
        action = getattr(self, "audit_action", None)
        if (
            action
            and self.request.method not in SAFE_METHODS
            and isinstance(exc, exceptions.APIException)
            and getattr(self.request.user, "is_authenticated", False)
        ):
            detail = exc.default_code if isinstance(exc, exceptions.ValidationError) else exc.detail
            # Die Anfrage selbst wird zurückgerollt, das Protokoll nicht.
            with transaction.atomic():
                audit.log(
                    action,
                    request=self.request,
                    result=AuditEvent.Result.REJECTED,
                    label=str(self.kwargs.get("profile_id", "")),
                    detail=str(detail),
                )
        return super().handle_exception(exc)

    def data(self, serializer_class: type[serializers.Serializer], **kwargs) -> dict:
        serializer = serializer_class(data=self.request.data, **kwargs)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def require_confirmation(self) -> None:
        """Besonders wirksame Aktionen verlangen eine kürzliche Passworteingabe."""
        confirmed = self.request.session.get("confirmed_at", 0)
        if not 0 <= time.time() - confirmed < CONFIRM_SECONDS:
            raise ConfirmationRequired

    def require(self, permission: str) -> None:
        if not self.request.user.has_perm(permission):
            raise exceptions.PermissionDenied(RolePermission.message)


class ProfileView(ControlView):
    """Ansicht zu genau einem Profil mit Prüfung der Objektzugehörigkeit."""

    def profile(self, permission: str | None = None) -> StreamProfile:
        profile = (
            StreamProfile.objects.select_related("target")
            .filter(pk=self.kwargs["profile_id"])
            .first()
        )
        if profile is None:
            raise Http404
        needed = permission or (
            None if self.request.method in SAFE_METHODS else self.write_permission
        )
        if needed and not may(self.request.user, profile, needed):
            raise exceptions.PermissionDenied("Für dieses Profil fehlt die Freigabe.")
        return profile
