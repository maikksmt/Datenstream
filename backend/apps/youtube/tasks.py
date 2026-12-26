from celery import shared_task

from .services import sync


@shared_task
def tick():
    sync.run_sync()
