import logging

from django.core.cache import cache
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)


@require_safe
@never_cache
def live(request):
    """Prozess lebt. Bewusst ohne Datenbank- oder Quellenabruf."""
    return JsonResponse({"status": "ok"})


@require_safe
@never_cache
def ready(request):
    """Datenbank ist notwendig, der Cache nicht (dann: degraded)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM django_migrations LIMIT 1")
            cursor.fetchone()
    except DatabaseError as exc:
        logger.error("Readiness: Datenbankprüfung fehlgeschlagen (%s)", type(exc).__name__)
        return JsonResponse({"status": "unavailable", "database": "error"}, status=503)
    cache.set("health:ready", "ok", 10)
    cache_ok = cache.get("health:ready") == "ok"
    return JsonResponse(
        {
            "status": "ok" if cache_ok else "degraded",
            "database": "ok",
            "cache": "ok" if cache_ok else "error",
        }
    )
