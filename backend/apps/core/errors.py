"""Einheitliche Fehlerobjekte: code, detail, optional fields, request_id."""

import logging

from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import Http404, HttpResponse, JsonResponse
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class ServiceUnavailable(exceptions.APIException):
    status_code = 503
    default_detail = "Der Dienst ist vorübergehend nicht verfügbar."
    default_code = "service_unavailable"


def body(code, detail, request, fields=None):
    payload = {"code": code, "detail": detail}
    if fields:
        payload["fields"] = fields
    payload["request_id"] = getattr(request, "request_id", None)
    return payload


def exception_handler(exc, context):
    request = context["request"]._request
    if isinstance(exc, OperationalError):
        logger.error("Datenbank nicht verfügbar: %s", type(exc).__name__)
        exc = ServiceUnavailable()
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()
    if isinstance(exc, exceptions.ValidationError):
        fields = response.data if isinstance(response.data, dict) else {"non_field": response.data}
        payload = body("invalid_request", "Die Anfrage enthält ungültige Werte.", request, fields)
    else:
        payload = body(exc.get_codes(), str(exc.detail), request)
    return Response(payload, status=response.status_code, headers=response.headers)


def _wants_json(request):
    return request.path.startswith(("/api/", "/health/"))


def not_found(request, exception):
    if _wants_json(request):
        return JsonResponse(body("not_found", "Nicht gefunden.", request), status=404)
    return HttpResponse("Nicht gefunden.", status=404, content_type="text/plain; charset=utf-8")


def server_error(request):
    detail = "Interner Fehler."
    if _wants_json(request):
        return JsonResponse(body("internal_error", detail, request), status=500)
    return HttpResponse(detail, status=500, content_type="text/plain; charset=utf-8")


def csrf_failure(request, reason=""):
    detail = "Sicherheitsprüfung fehlgeschlagen. Bitte die Seite neu laden."
    if _wants_json(request):
        return JsonResponse(body("csrf_failed", detail, request), status=403)
    return HttpResponse(detail, status=403, content_type="text/plain; charset=utf-8")
