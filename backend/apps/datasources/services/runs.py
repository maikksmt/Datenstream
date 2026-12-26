"""Importprotokoll: ein Lauf endet immer mit einem erkennbaren Status."""

import logging
from contextlib import contextmanager
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from ..adapters.contracts import SourceError
from ..models import ImportRun

logger = logging.getLogger(__name__)
MAX_STORED_ERRORS = 25


class RunRecorder:
    def __init__(self, run: ImportRun):
        self.run = run
        self.counts: dict[str, int] = {}
        self.errors: list[dict] = []
        self.error_count = 0
        self.fatal = False

    def add(self, key: str, amount: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + amount

    def error(self, subject: str, message: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_STORED_ERRORS:
            self.errors.append({"subject": str(subject)[:100], "message": str(message)[:300]})

    def fail(self, subject: str, message: str) -> None:
        self.fatal = True
        self.error(subject, message)

    @contextmanager
    def unit(self):
        """Transaktion, deren Zähler bei einem Rollback ebenfalls verfallen."""
        saved = (dict(self.counts), list(self.errors), self.error_count)
        try:
            with transaction.atomic():
                yield
        except BaseException:
            self.counts, self.errors, self.error_count = saved
            raise

    def _status(self) -> str:
        if self.fatal:
            return ImportRun.Status.FAILED
        return ImportRun.Status.PARTIAL if self.error_count else ImportRun.Status.SUCCEEDED

    def finish(self) -> None:
        self.run.status = self._status()
        self.run.finished_at = timezone.now()
        self.run.counts = self.counts
        self.run.errors = self.errors
        self.run.error_count = self.error_count
        self.run.save()
        logger.info(
            "Import %s: %s %s Fehler=%d",
            self.run.job,
            self.run.status,
            self.counts,
            self.error_count,
        )


def mark_interrupted(source, job: str, *, older_than: timedelta = timedelta(0)) -> int:
    """Abgestürzte Läufe kenntlich machen. Nur mit gehaltener Jobsperre aufrufen.

    `older_than` schont Läufe, die ohne Jobsperre parallel arbeiten dürfen.
    """
    now = timezone.now()
    return ImportRun.objects.filter(
        source=source, job=job, status=ImportRun.Status.RUNNING, started_at__lte=now - older_than
    ).update(status=ImportRun.Status.INTERRUPTED, finished_at=now)


@contextmanager
def record_run(source, job: str, *, window_start=None, window_end=None):
    run = ImportRun.objects.create(
        source=source,
        job=job,
        started_at=timezone.now(),
        window_start=window_start,
        window_end=window_end,
    )
    recorder = RunRecorder(run)
    try:
        yield recorder
    except SourceError as exc:
        recorder.fail("quelle", str(exc))
    except BaseException as exc:
        recorder.fail("intern", type(exc).__name__)
        recorder.finish()
        raise
    recorder.finish()
