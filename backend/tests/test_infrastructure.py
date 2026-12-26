"""Sperren, Abrufbudget und Importprotokoll."""

import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.datasources.adapters.contracts import SourceRateLimited
from apps.datasources.models import ImportRun, JobLock, SourceThrottle
from apps.datasources.services import locks, runs
from apps.datasources.services.throttle import DatabaseGate

TTL = timedelta(minutes=1)
BUDGET = {"REQUESTS_PER_MINUTE": 30, "MAX_CONCURRENCY": 2}


@pytest.mark.django_db
def test_lock_is_exclusive_and_released():
    with locks.job_lock("job", TTL) as renew:
        assert renew()
        with pytest.raises(locks.LockHeld), locks.job_lock("job", TTL):
            pass
    assert not locks.is_held("job")


@pytest.mark.django_db
def test_expired_lock_is_taken_over_and_old_owner_cannot_release():
    old = locks.try_acquire("job", TTL)
    JobLock.objects.update(expires_at=timezone.now() - TTL)
    new = locks.try_acquire("job", TTL)
    assert new and new != old
    locks.release("job", old)
    assert locks.is_held("job")
    assert not locks.renew("job", old, TTL)


@pytest.mark.django_db
def test_lock_released_after_error():
    with pytest.raises(RuntimeError), locks.job_lock("job", TTL):
        raise RuntimeError
    assert not locks.is_held("job")


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_only_one_thread_gets_the_lock():
    barrier, owners = threading.Barrier(8), []

    def work():
        barrier.wait()
        owners.append(locks.try_acquire("job", TTL))
        connection.close()

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len([owner for owner in owners if owner]) == 1


def test_budget_spaces_requests(source):
    waits = []
    gate = DatabaseGate(source, BUDGET, sleep=waits.append)
    for _ in range(4):
        with gate.slot():
            pass
    # 30 je Minute bedeutet mindestens zwei Sekunden Abstand; die Uhr läuft im Test kaum weiter.
    assert [round(w) for w in waits] == [2, 4, 6]


def test_connection_slots_limit_concurrency(source):
    gate = DatabaseGate(source, BUDGET, sleep=lambda _: None)
    with gate.slot(), gate.slot():
        assert JobLock.objects.filter(name__startswith="pegelonline:connection").count() == 2
        from apps.datasources.adapters.contracts import SourceUnavailable

        with pytest.raises(SourceUnavailable), gate.slot():
            pass
    assert not JobLock.objects.exists()


def test_pause_applies_to_all_processes_and_is_never_shortened(source):
    DatabaseGate(source, BUDGET).pause(600)
    before = SourceThrottle.objects.get().paused_until
    other = DatabaseGate(source, BUDGET, sleep=lambda _: None)
    other.pause(5)
    assert SourceThrottle.objects.get().paused_until == before
    with pytest.raises(SourceRateLimited), other.slot():
        pass
    assert not JobLock.objects.exists()


def test_run_records_unexpected_errors_and_limits_details(source):
    with pytest.raises(RuntimeError), runs.record_run(source, "current") as run:
        for index in range(100):
            run.error(index, "x" * 1000)
        raise RuntimeError("geheime Einzelheit")
    stored = ImportRun.objects.get()
    assert stored.status == "failed"
    assert stored.error_count == 101
    assert len(stored.errors) == runs.MAX_STORED_ERRORS
    assert "geheim" not in str(stored.errors)


def test_crashed_runs_are_marked(source):
    ImportRun.objects.create(source=source, job="current", started_at=timezone.now())
    assert runs.mark_interrupted(source, "current") == 1
    assert ImportRun.objects.get().status == "interrupted"
