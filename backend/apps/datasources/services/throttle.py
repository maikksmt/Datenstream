"""Prozessübergreifendes Abrufbudget auf Basis der Datenbank."""

import time
from contextlib import contextmanager
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from ..adapters.contracts import SourceRateLimited, SourceUnavailable
from ..models import DataSource, SourceThrottle
from . import locks

SLOT_TTL = timedelta(minutes=2)
MAX_SLOT_WAIT = 120.0


class DatabaseGate:
    """Verteilt Startzeiten gleichmäßig und begrenzt gleichzeitige Anfragen."""

    def __init__(self, source: DataSource, config: dict, *, sleep=time.sleep):
        self._source = source
        self._spacing = timedelta(seconds=60 / config["REQUESTS_PER_MINUTE"])
        self._concurrency = config["MAX_CONCURRENCY"]
        self._sleep = sleep
        SourceThrottle.objects.get_or_create(source=source)

    def _reserve(self) -> float:
        with transaction.atomic():
            row = SourceThrottle.objects.select_for_update().get(source=self._source)
            now = timezone.now()
            if row.paused_until and row.paused_until - now > timedelta(seconds=30):
                raise SourceRateLimited("Abrufpause der Quelle ist noch aktiv.")
            start = max(filter(None, (now, row.next_request_at, row.paused_until)))
            if (start - now).total_seconds() > MAX_SLOT_WAIT:
                raise SourceUnavailable("Abrufbudget ist ausgeschöpft.")
            row.next_request_at = start + self._spacing
            row.save(update_fields=["next_request_at"])
        return (start - now).total_seconds()

    @contextmanager
    def slot(self):
        name, owner = self._acquire_connection()
        try:
            wait = self._reserve()
            if wait > 0:
                self._sleep(wait)
            # Die Wartezeit darf die Lebensdauer des Verbindungsplatzes nicht aufzehren.
            locks.renew(name, owner, SLOT_TTL)
            yield
        finally:
            locks.release(name, owner)

    def _acquire_connection(self):
        waited = 0.0
        while True:
            for index in range(self._concurrency):
                name = f"{self._source.slug}:connection:{index}"
                if owner := locks.try_acquire(name, SLOT_TTL + timedelta(seconds=MAX_SLOT_WAIT)):
                    return name, owner
            if waited >= MAX_SLOT_WAIT:
                raise SourceUnavailable("Kein freier Verbindungsplatz zur Quelle.")
            self._sleep(0.25)
            waited += 0.25

    def pause(self, seconds: float) -> None:
        until = timezone.now() + timedelta(seconds=seconds)
        with transaction.atomic():
            row = SourceThrottle.objects.select_for_update().get(source=self._source)
            if row.paused_until is None or row.paused_until < until:
                row.paused_until = until
                row.save(update_fields=["paused_until"])
