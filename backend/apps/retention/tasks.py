import logging

from celery import shared_task
from django.utils import timezone

from apps.datasources.services.locks import LockHeld

from .services import policy

logger = logging.getLogger(__name__)


@shared_task
def tick():
    if policy.due(timezone.now()):
        run.apply_async(expires=300)


@shared_task
def run():
    try:
        return policy.execute().state
    except LockHeld:
        logger.info("Aufbewahrungslauf ist bereits aktiv.")
        return None
