import os
from pathlib import Path

from celery import Celery
from celery.signals import beat_init, before_task_publish, heartbeat_sent, worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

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
