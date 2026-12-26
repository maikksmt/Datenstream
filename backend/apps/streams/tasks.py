from celery import shared_task

from .services import control, schedules


@shared_task
def tick():
    """Zeitpläne und Aufräumen. Steuerbefehle selbst benötigen diesen Takt nicht."""
    control.housekeeping()
    schedules.run_due()
    control.replace_due()
