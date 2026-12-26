import logging

from celery import shared_task
from django.utils import timezone

from apps.datasources.services.locks import LockHeld

from .services import jobs
from .services.sources import ImportsDisabled

logger = logging.getLogger(__name__)


def _run(name, function, **kwargs):
    try:
        run = function(**kwargs)
    except LockHeld:
        logger.info("%s läuft bereits und wird übersprungen.", name)
        return None
    except ImportsDisabled as exc:
        logger.info("%s übersprungen: %s", name, exc)
        return None
    return run.status


@shared_task
def sync_catalog():
    return _run("Kataloglauf", jobs.sync_catalog)


@shared_task
def fetch_current():
    return _run("Aktuelle Werte", jobs.fetch_current)


@shared_task
def reconcile_history():
    return _run("Historienabgleich", jobs.reconcile, max_seconds=jobs.HISTORY_TIME_BUDGET)


TASKS = {"catalog": sync_catalog, "current": fetch_current, "history": reconcile_history}


@shared_task
def tick():
    """Minütlicher Takt: Herzschlag schreiben und fällige Importe einreihen."""
    for name in jobs.due_jobs(timezone.now()):
        # Verfällt vor dem nächsten Takt; so entsteht kein Rückstau doppelter Aufträge.
        TASKS[name].apply_async(expires=55)
