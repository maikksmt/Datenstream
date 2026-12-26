import time

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied, Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .. import roles
from ..services import audit, login_guard
from .base import CONFIRM_SECONDS, ControlView
from .serializers import ConfirmSerializer, LoginSerializer, SessionSerializer


def session_data(request) -> dict:
    user = request.user if request.user and request.user.is_authenticated else None
    confirmed = request.session.get("confirmed_at", 0)
    active = user and 0 <= time.time() - confirmed < CONFIRM_SECONDS
    return {
        "csrf_token": get_token(request._request),
        "csrf_header": "X-CSRFToken",
        "data_mode": settings.DATA_MODE,
        "version": settings.VERSION,
        "user": {
            "username": user.get_username(),
            "role": roles.role_of(user),
            "is_staff": user.is_staff,
            "permissions": [code for code in roles.ALL if user.has_perm(code)],
        }
        if user
        else None,
        "confirmed_until": timezone.datetime.fromtimestamp(
            confirmed + CONFIRM_SECONDS, tz=timezone.get_current_timezone()
        )
        if active
        else None,
    }


class SessionView(ControlView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="control_session",
        summary="Anmeldestand und CSRF-Token",
        responses=SessionSerializer,
    )
    def get(self, request):
        return Response(SessionSerializer(session_data(request)).data)


# DRF prüft CSRF nur für angemeldete Sitzungen; die Anmeldung selbst braucht es ebenso.
@method_decorator(csrf_protect, name="dispatch")
class LoginView(ControlView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="control_login",
        summary="Anmelden",
        request=LoginSerializer,
        responses=SessionSerializer,
    )
    def post(self, request):
        data = self.data(LoginSerializer)
        if login_guard.blocked(request._request, data["username"]):
            raise Throttled(detail="Zu viele Fehlversuche. Bitte in 15 Minuten erneut versuchen.")
        user = authenticate(request._request, **data)
        if user is None:
            raise PermissionDenied("Benutzername oder Passwort ist falsch.")
        if not user.has_perm(roles.VIEW):
            raise PermissionDenied("Dieses Konto hat keine Rolle für das Control Center.")
        login(request._request, user)
        request._request.session["confirmed_at"] = time.time()
        request.user = user
        return Response(SessionSerializer(session_data(request)).data)


class LogoutView(ControlView):
    write_permission = roles.VIEW

    @extend_schema(
        operation_id="control_logout", summary="Abmelden", request=None, responses={204: None}
    )
    def post(self, request):
        logout(request._request)
        return Response(status=204)


class ConfirmView(ControlView):
    write_permission = roles.VIEW

    @extend_schema(
        operation_id="control_confirm",
        summary="Passwort für besonders wirksame Aktionen bestätigen (gilt zehn Minuten)",
        request=ConfirmSerializer,
        responses=SessionSerializer,
    )
    def post(self, request):
        password = self.data(ConfirmSerializer)["password"]
        username = request.user.get_username()
        if login_guard.blocked(request._request, username):
            raise Throttled(detail="Zu viele Fehlversuche. Bitte in 15 Minuten erneut versuchen.")
        # authenticate statt check_password: Fehlversuche zählen in dieselbe Begrenzung.
        user = authenticate(request._request, username=username, password=password)
        if user is None or user.pk != request.user.pk:
            raise PermissionDenied("Das Passwort ist falsch.")
        login_guard.note_success(request._request, username)
        request.session["confirmed_at"] = time.time()
        audit.log("passwort_bestätigt", request=request)
        return Response(SessionSerializer(session_data(request)).data)
