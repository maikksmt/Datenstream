"""Auditprotokoll ohne Geheimnisse."""

import re

from django.utils import timezone

from ..models import AuditEvent

SECRET = re.compile(
    r"token|secret|passw|streamkey|stream_key|stream_name|credential|verifier", re.I
)


def redact(value):
    """Zweite Sicherung: Geheimnisse gehören gar nicht erst in Änderungen."""
    if isinstance(value, dict):
        return {
            key: "[entfernt]" if SECRET.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def log(
    action: str,
    *,
    request=None,
    user=None,
    target=None,
    label: str = "",
    result: str = AuditEvent.Result.OK,
    detail: str = "",
    changes: dict | None = None,
) -> AuditEvent:
    user = user or getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    raw = getattr(request, "_request", request)
    return AuditEvent.objects.create(
        at=timezone.now(),
        user=user,
        username=user.get_username() if user else "",
        action=action,
        object_label=(label or (str(target) if target is not None else ""))[:200],
        object_id=str(target.pk)[:64] if target is not None else "",
        result=result,
        detail=detail[:300],
        changes=redact(changes or {}),
        request_id=getattr(raw, "request_id", "") or "",
    )
