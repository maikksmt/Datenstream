import uuid
from contextlib import contextmanager
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from ..models import JobLock


class LockHeld(Exception):
    """Ein anderer Prozess hält die Sperre."""


def try_acquire(name: str, ttl: timedelta) -> uuid.UUID | None:
    owner = uuid.uuid4()
    now = timezone.now()
    values = {"owner": owner, "acquired_at": now, "expires_at": now + ttl}
    with transaction.atomic():
        # Atomare Übernahme nur, wenn die bisherige Sperre abgelaufen ist.
        if JobLock.objects.filter(name=name, expires_at__lte=now).update(**values):
            return owner
        JobLock.objects.bulk_create([JobLock(name=name, **values)], ignore_conflicts=True)
        return owner if JobLock.objects.filter(name=name, owner=owner).exists() else None


def renew(name: str, owner: uuid.UUID, ttl: timedelta) -> bool:
    return bool(
        JobLock.objects.filter(name=name, owner=owner).update(expires_at=timezone.now() + ttl)
    )


def release(name: str, owner: uuid.UUID) -> None:
    JobLock.objects.filter(name=name, owner=owner).delete()


def is_held(name: str) -> bool:
    return JobLock.objects.filter(name=name, expires_at__gt=timezone.now()).exists()


@contextmanager
def job_lock(name: str, ttl: timedelta):
    """Liefert eine Funktion zum Verlängern; sie meldet False nach Verlust der Sperre."""
    owner = try_acquire(name, ttl)
    if owner is None:
        raise LockHeld(name)
    try:
        yield lambda: renew(name, owner, ttl)
    finally:
        release(name, owner)
