from celery import shared_task

from .services import alerts, notify


@shared_task
def tick():
    alerts.evaluate()
    # Erst nach der Auswertung: Bleibt sie hängen, fällt das der externen Überwachung auf.
    notify.ping()


@shared_task
def notify_test():
    notify.test()
