import logging
import os
import time
from pathlib import Path

from celery import Celery
from celery.signals import beat_init, before_task_publish, heartbeat_sent, worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

logger = logging.getLogger(__name__)
_last_beat = -60.0

app = Celery("datenstream")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Lebenszeichen für die Container-Healthchecks in compose.yaml. Der Worker meldet sich
# alle paar Sekunden, Beat beim Start und mit jedem Takt.
ALIVE = Path("/tmp/celery-alive")  # noqa: S108 - eigener Container, tmpfs in Produktion


@worker_ready.connect
@heartbeat_sent.connect
@beat_init.connect
@before_task_publish.connect
def mark_alive(**_kwargs):
    ALIVE.touch()


_in_beat = False


@beat_init.connect
def note_beat_start(**_kwargs):
    global _in_beat
    _in_beat = True


@before_task_publish.connect
def note_beat(**_kwargs):
    """Eigenes Lebenszeichen des Zeitgebers, unabhängig vom ausführenden Worker."""
    global _last_beat
    if not _in_beat or time.monotonic() - _last_beat < 30:
        return
    from django.db import DatabaseError
    from django.utils import timezone

    from apps.datasources.models import Heartbeat

    _last_beat = time.monotonic()
    try:
        Heartbeat.objects.update_or_create(name="beat", defaults={"beat_at": timezone.now()})
    except DatabaseError:
        # Der Takt selbst darf an der Anzeige nicht scheitern.
        logger.warning("Lebenszeichen von Beat konnte nicht gespeichert werden.")
