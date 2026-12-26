"""Protokoll zwischen Steuerung und Streaming-Runner.

Der Runner meldet sich alle paar Sekunden mit seinem Istzustand und erhält die
vollständige Liste der Sitzungen, die er ausführen soll. Was nicht in der Liste steht,
muss er beenden. Damit sind verlorene oder doppelte Nachrichten unschädlich.
"""

import uuid
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from ..models import Runner, StreamControl, StreamOperation, StreamRun
from . import broadcasting, control

State = StreamRun.State
IMAGE_TTL = 90


class Superseded(Exception):
    """Eine jüngere Instanz desselben Runners ist aktiv; diese muss alles beenden."""


def lease_ttl() -> timedelta:
    return timedelta(seconds=settings.STREAMING["LEASE_SECONDS"])


def _grace() -> timedelta:
    """Vorsprung, damit der Runner sicher vor der Neuvergabe abgeschaltet hat."""
    return timedelta(seconds=settings.STREAMING["LEASE_GRACE_SECONDS"])


def _register(data: dict, now) -> tuple[Runner, list]:
    with transaction.atomic():
        runner = Runner.objects.select_for_update().filter(name=data["name"]).first()
        fresh = {
            "version": data["version"],
            "capacity": data["capacity"],
            "heartbeat_at": now,
            "metrics": data["metrics"],
        }
        if runner is None:
            runner = Runner.objects.create(
                name=data["name"], instance=data["instance"], started_at=data["started_at"], **fresh
            )
            return runner, []
        orphans = []
        if runner.instance != data["instance"]:
            if data["started_at"] <= runner.started_at:
                raise Superseded
            orphans = list(
                runner.runs.filter(state__in=StreamRun.LEASED).values_list("pk", flat=True)
            )
            runner.instance, runner.started_at = data["instance"], data["started_at"]
        for name, value in fresh.items():
            setattr(runner, name, value)
        runner.save()
    return runner, orphans


@transaction.atomic
def _report(runner: Runner, data: dict, now) -> None:
    profile_id = (
        StreamRun.objects.filter(pk=data["id"]).values_list("profile_id", flat=True).first()
    )
    if profile_id is None:
        return
    control.lock_profile(profile_id)
    run = StreamRun.objects.select_for_update().get(pk=data["id"])
    # Fencing: Meldungen einer abgelösten Ausführung verändern nichts mehr.
    if (
        run.lease != data["lease"]
        or run.runner_id != runner.pk
        or run.state not in StreamRun.LEASED
    ):
        return
    run.lease_expires_at = now + lease_ttl() + _grace()
    run.metrics = data["metrics"]
    run.encoder_restarts = data["restarts"]
    if data["probe"]:
        run.probe = data["probe"]
    for event in data["events"]:
        control.record(run, event["message"], level=event["level"], source=event["source"])

    phase = data["phase"]
    if phase in ("stopped", "failed"):
        run.save()
        if phase == "failed" and run.state != State.STOPPING:
            control.finish(run, State.FAILED, data["error"] or "Encoder ausgefallen.")
        else:
            control.finish(run, State.ENDED, run.end_reason or "Vom Runner beendet")
        return
    if phase == "running":
        if run.started_at is None:
            run.started_at = now
        if run.state == State.STARTING:
            run.state = State.RUNNING
            control._close_open(
                run,
                [StreamOperation.Kind.START],
                StreamOperation.State.SUCCEEDED,
                "Encoder liefert Bilder.",
            )
            control.record(run, "Encoder liefert Bilder")
        if data["epoch"] >= run.encoder_epoch and run.observed_epoch < data["epoch"]:
            run.observed_epoch = data["epoch"]
            control._close_open(
                run,
                [StreamOperation.Kind.RESTART, StreamOperation.Kind.CONTINUE],
                StreamOperation.State.SUCCEEDED,
                "Encoder läuft wieder.",
            )
    elif phase in ("starting", "paused") and run.state == State.RUNNING:
        run.state = State.STARTING
    if phase == "paused" and run.encoder_paused:
        control._close_open(
            run, [StreamOperation.Kind.PAUSE], StreamOperation.State.SUCCEEDED, "Encoder steht."
        )
    run.error = (data["error"] or "")[:500]
    run.save()


@transaction.atomic
def _claim(runner: Runner, now) -> bool:
    """Übernimmt die älteste wartende Sitzung, sofern Platz ist."""
    StreamControl.load()
    # Diese Zeile serialisiert die Vergabe über alle Runner.
    limit = StreamControl.objects.select_for_update().get(id=1).max_parallel
    leased = StreamRun.objects.filter(state__in=StreamRun.LEASED)
    if leased.count() >= limit or leased.filter(runner=runner).count() >= runner.capacity:
        return False
    candidate = (
        StreamRun.objects.select_for_update(skip_locked=True)
        .filter(state=State.QUEUED)
        .order_by("queued_at", "pk")
        .first()
    )
    if candidate is None:
        return False
    candidate.state = State.STARTING
    candidate.runner = runner
    candidate.lease = uuid.uuid4()
    candidate.lease_expires_at = now + lease_ttl() + _grace()
    candidate.save(update_fields=["state", "runner", "lease", "lease_expires_at"])
    control.record(candidate, f"Runner {runner.name} übernimmt die Sitzung")
    return True


def sync(data: dict) -> dict:
    now = timezone.now()
    runner, orphans = _register(data, now)
    for run_id in orphans:
        control.orphan(run_id, "Der Runner wurde neu gestartet.")
    for report in data["runs"]:
        _report(runner, report, now)
    control.housekeeping(now)
    if data["accepting"]:
        while _claim(runner, now):
            pass
    wanted = StreamRun.objects.filter(
        runner=runner, state__in=(State.STARTING, State.RUNNING), lease__isnull=False
    )
    return {
        "runs": [
            {
                "id": str(run.pk),
                "lease": str(run.lease),
                "epoch": run.encoder_epoch,
                "paused": run.encoder_paused,
            }
            for run in wanted
        ],
        "lease_seconds": settings.STREAMING["LEASE_SECONDS"],
        "artifact_days": artifact_days(),
    }


def artifact_days() -> int:
    from apps.retention.models import RetentionPolicy

    return RetentionPolicy.load().artifact_days


def leased_run(run_id, lease) -> StreamRun | None:
    return (
        StreamRun.objects.select_related("profile__target", "runner")
        .filter(pk=run_id, lease=lease, state__in=StreamRun.LEASED)
        .first()
    )


def spec(run: StreamRun) -> dict:
    """Startauftrag. Enthält bei externen Zielen den Streamschlüssel; nie protokollieren."""
    if run.kind == StreamRun.Kind.LOCAL_TEST:
        ingest = {"kind": "test", "url": "", "key": str(run.pk)}
    else:
        ingest = broadcasting.provider_of_run(run).ingest(run)
    return {
        "id": str(run.pk),
        "epoch": run.encoder_epoch,
        "video": run.config["video"],
        "max_restarts": run.config["recovery"]["encoder_restarts"],
        "record": run.kind == StreamRun.Kind.LOCAL_TEST,
        "ingest": ingest,
    }


def _image_key(run_id) -> str:
    return f"streams:image:{run_id}"


def store_image(run: StreamRun, content: bytes) -> None:
    cache.set(_image_key(run.pk), (timezone.now(), content), IMAGE_TTL)


def load_image(run_id):
    return cache.get(_image_key(run_id))
