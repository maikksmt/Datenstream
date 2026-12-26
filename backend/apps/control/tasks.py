from celery import shared_task
from django.utils import timezone

from apps.datasources.models import Heartbeat

from .services import telemetry


@shared_task
def tick():
    now = timezone.now()
    Heartbeat.objects.update_or_create(name="control_worker", defaults={"beat_at": now})
    telemetry.sample(now)
