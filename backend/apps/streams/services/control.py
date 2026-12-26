"""Zustandsmaschine der Sendesitzungen.

Jede Änderung läuft unter der Zeilensperre des Profils. Diese Funktionen führen keine
Netzwerkzugriffe aus: Der Runner holt sich Sollzustände, externe Plattformen gleicht
eine eigene Aufgabe ab. Start und Stop funktionieren deshalb auch ohne Redis.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ..models import StreamControl, StreamEvent, StreamOperation, StreamProfile, StreamRun
from . import broadcasting, configuration, readiness
from .permissions import may_start

QUEUE_TIMEOUT = timedelta(minutes=10)
PREPARE_TIMEOUT = timedelta(minutes=10)
# Fortsetzungen je 24 Stunden; ein Dauerbetrieb über Monate braucht sein Kontingent nicht auf.
MAX_RESUMES = 5
WINDOW = timedelta(hours=24)
# Wartezeit vor der ersten, zweiten und dritten Ersatzübertragung innerhalb von 24 Stunden.
REPLACEMENT_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
REPLACEMENT_RETRY = timedelta(minutes=15)
REPLACEMENT_LIMIT = timedelta(hours=6)
Op = StreamOperation.State
State = StreamRun.State


class ControlError(Exception):
    """Fachlich abgelehnter Steuerauftrag; der Text ist für die Oberfläche bestimmt."""


def record(run: StreamRun, message: str, *, level="info", source="steuerung") -> None:
    StreamEvent.objects.create(
        run=run, at=timezone.now(), level=level, source=source, message=message[:500]
    )


def lock_profile(profile_id) -> StreamProfile:
    return (
        StreamProfile.objects.select_for_update(of=("self",))
        .select_related("target")
        .get(pk=profile_id)
    )


def _lock_active(profile: StreamProfile) -> StreamRun | None:
    return (
        StreamRun.objects.select_for_update()
        .filter(profile=profile, state__in=StreamRun.ACTIVE)
        .first()
    )


def _operation(profile, kind, user, key) -> tuple[StreamOperation, bool]:
    operation, created = StreamOperation.objects.get_or_create(
        profile=profile, key=key, defaults={"kind": kind, "requested_by": user}
    )
    if not created and operation.kind != kind:
        raise ControlError("Dieser Auftragsschlüssel wurde bereits für etwas anderes verwendet.")
    return operation, created


def _close(operation: StreamOperation, state: str, detail: str = "") -> None:
    operation.state, operation.detail = state, detail[:300]
    operation.finished_at = timezone.now()
    operation.save(update_fields=["state", "detail", "finished_at", "run"])


def _close_open(run: StreamRun, kinds, state: str, detail: str = "") -> None:
    StreamOperation.objects.filter(run=run, kind__in=kinds, state=Op.PENDING).update(
        state=state, detail=detail[:300], finished_at=timezone.now()
    )


@transaction.atomic
def start(
    profile_id,
    kind: str,
    *,
    user,
    key: str,
    trigger: str = "manual",
    ends_at=None,
    replacement: int = 0,
) -> StreamOperation:
    """Fordert eine Sitzung an. Wiederholungen mit gleichem Schlüssel ändern nichts."""
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.START, user, key)
    if not created:
        return operation
    if current := _lock_active(profile):
        if current.state == State.STOPPING:
            raise ControlError("Die vorherige Sitzung wird noch beendet. Bitte kurz warten.")
        if current.kind != kind:
            raise ControlError(
                f"Es läuft bereits eine Sitzung dieses Profils ({current.get_kind_display()})."
            )
        operation.run = current
        _close(
            operation, Op.SUCCEEDED, "Die Sitzung läuft bereits; es wurde keine zweite angelegt."
        )
        return operation

    failed = [c for c in readiness.checks(profile, kind) if c.blocking and c.ok is not True]
    if failed:
        raise ControlError(" ".join(check.detail for check in failed))

    config = configuration.effective(profile)
    now = timezone.now()
    limits = config["limits"]
    if kind == StreamRun.Kind.LOCAL_TEST:
        limit = now + timedelta(minutes=limits["test_minutes"])
    else:
        limit = now + timedelta(hours=limits["max_hours"]) if limits["max_hours"] else None
    ends_at = min(filter(None, (ends_at, limit)), default=None)

    profile.generation += 1
    profile.desired_state = StreamProfile.Desired.RUNNING
    profile.save(update_fields=["generation", "desired_state", "updated_at"])
    external = kind == StreamRun.Kind.BROADCAST
    run = StreamRun.objects.create(
        profile=profile,
        kind=kind,
        state=State.PREPARING if external else State.QUEUED,
        trigger=trigger,
        generation=profile.generation,
        requested_by=user,
        start_revision=profile.revision,
        applied_revision=profile.revision,
        defaults_revision=configuration.defaults()[0],
        config=config,
        created_at=now,
        queued_at=None if external else now,
        ends_at=ends_at,
        replacement=replacement,
    )
    cancel_replacement(profile)
    if external:
        provider = broadcasting.provider_of(profile)
        provider.begin(run)
        if replacement:
            # Ersetzt eine Livesendung; die Wiederanlaufregel umfasst das Live-Schalten.
            provider.go_live(run)
    operation.run = run
    operation.save(update_fields=["run"])
    record(run, f"{run.get_kind_display()} angefordert, Konfiguration v{profile.revision}")
    return operation


@transaction.atomic
def stop(profile_id, *, user, key: str, reason: str = "Manuell gestoppt") -> StreamOperation:
    """Dauerhafter Stop. Frühere Starts, Neustarts und Fortsetzungen verlieren ihre Gültigkeit."""
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.STOP, user, key)
    if not created:
        return operation
    profile.generation += 1
    profile.desired_state = StreamProfile.Desired.STOPPED
    profile.save(update_fields=["generation", "desired_state", "updated_at"])
    cancel_replacement(profile)
    run = _lock_active(profile)
    if run is None:
        _close(operation, Op.SUCCEEDED, "Es lief keine Sitzung.")
        return operation
    operation.run = run
    operation.save(update_fields=["run"])
    _request_stop(run, reason)
    return operation


def _request_stop(run: StreamRun, reason: str) -> None:
    _close_open(
        run,
        [
            StreamOperation.Kind.RESTART,
            StreamOperation.Kind.GO_LIVE,
            StreamOperation.Kind.START,
            StreamOperation.Kind.PAUSE,
            StreamOperation.Kind.CONTINUE,
        ],
        Op.SUPERSEDED,
        "Durch Stop überholt.",
    )
    if run.state in (State.PREPARING, State.QUEUED):
        finish(run, State.ENDED, reason)
        return
    if run.state != State.STOPPING:
        run.state = State.STOPPING
        run.stop_requested_at = timezone.now()
        run.end_reason = reason[:300]
        run.save(update_fields=["state", "stop_requested_at", "end_reason"])
        record(run, f"Stop angefordert: {reason}")


def finish(run: StreamRun, state: str, reason: str = "") -> None:
    """Endzustand einer Sitzung. Aufrufer hält die Profilsperre."""
    run.state = state
    run.ended_at = timezone.now()
    run.end_reason = (run.end_reason or reason)[:300]
    if state != State.ENDED:
        run.error = reason[:500]
    run.lease = run.lease_expires_at = None
    if state != State.ENDED:
        _plan_replacement(run)
    run.save()
    StreamProfile.objects.filter(pk=run.profile_id).update(
        desired_state=StreamProfile.Desired.STOPPED, generation=F("generation") + 1
    )
    ok = state == State.ENDED
    _close_open(run, [StreamOperation.Kind.STOP], Op.SUCCEEDED, "Lokale Ausgabe ist beendet.")
    _close_open(
        run,
        [
            StreamOperation.Kind.START,
            StreamOperation.Kind.RESTART,
            StreamOperation.Kind.GO_LIVE,
            StreamOperation.Kind.PAUSE,
            StreamOperation.Kind.CONTINUE,
        ],
        Op.SUPERSEDED if ok else Op.FAILED,
        run.end_reason,
    )
    record(
        run,
        f"Sitzung {run.get_state_display()}: {run.end_reason or 'ohne Angabe'}",
        level="info" if ok else "error",
    )


@transaction.atomic
def restart_encoder(profile_id, *, user, key: str) -> StreamOperation:
    """Startet Browser und Encoder neu. Sitzung und externe Sendung bleiben dieselben."""
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.RESTART, user, key)
    if not created:
        return operation
    run = _lock_active(profile)
    if run is None or run.state not in (State.STARTING, State.RUNNING):
        raise ControlError("Es läuft kein Encoder, der neu gestartet werden könnte.")
    if run.encoder_paused:
        raise ControlError("Der Encoder ist angehalten. Bitte zuerst fortsetzen.")
    wanted = configuration.effective(profile)
    configuration.apply_to_run(
        run,
        wanted,
        profile.revision,
        {configuration.schema.IMMEDIATE, configuration.schema.RENDERER_RESTART},
    )
    run.encoder_epoch += 1
    run.save(update_fields=["encoder_epoch"])
    operation.run = run
    operation.save(update_fields=["run"])
    record(run, "Encoder-Neustart angefordert; die Sendung selbst bleibt bestehen")
    return operation


@transaction.atomic
def pause_encoder(profile_id, *, user, key: str) -> StreamOperation:
    """Beendet nur Browser und Encoder. Die externe Sendung bleibt bestehen, ohne Video."""
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.PAUSE, user, key)
    if not created:
        return operation
    run = _lock_active(profile)
    if run is None or run.kind != StreamRun.Kind.BROADCAST or run.state == State.STOPPING:
        raise ControlError("Anhalten ist nur während einer externen Sendung möglich.")
    if run.encoder_paused:
        raise ControlError("Der Encoder ist bereits angehalten.")
    run.encoder_paused = True
    run.save(update_fields=["encoder_paused"])
    operation.run = run
    operation.save(update_fields=["run"])
    _close_open(
        run,
        [StreamOperation.Kind.RESTART, StreamOperation.Kind.CONTINUE],
        Op.SUPERSEDED,
        "Durch Anhalten überholt.",
    )
    record(run, "Encoder wird angehalten; die externe Sendung bleibt bestehen")
    return operation


@transaction.atomic
def continue_encoder(profile_id, *, user, key: str) -> StreamOperation:
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.CONTINUE, user, key)
    if not created:
        return operation
    run = _lock_active(profile)
    if run is None or not run.encoder_paused or run.state == State.STOPPING:
        raise ControlError("Es gibt keinen angehaltenen Encoder.")
    run.encoder_paused = False
    run.encoder_epoch += 1
    run.save(update_fields=["encoder_paused", "encoder_epoch"])
    operation.run = run
    operation.save(update_fields=["run"])
    _close_open(run, [StreamOperation.Kind.PAUSE], Op.SUPERSEDED, "Durch Fortsetzen überholt.")
    record(run, "Encoder wird fortgesetzt")
    return operation


@transaction.atomic
def go_live(profile_id, *, user, key: str) -> StreamOperation:
    profile = lock_profile(profile_id)
    operation, created = _operation(profile, StreamOperation.Kind.GO_LIVE, user, key)
    if not created:
        return operation
    run = _lock_active(profile)
    if run is None or run.kind != StreamRun.Kind.BROADCAST or run.state == State.STOPPING:
        raise ControlError("Es läuft keine externe Sendung, die live geschaltet werden könnte.")
    try:
        broadcasting.provider_of(profile).go_live(run)
    except ValueError as exc:
        raise ControlError(str(exc)) from exc
    operation.run = run
    operation.save(update_fields=["run"])
    record(run, "Live-Schaltung angefordert")
    return operation


def confirm_live(run: StreamRun) -> None:
    """Die Plattform hat den Livezustand bestätigt."""
    StreamRun.objects.filter(pk=run.pk, live_at__isnull=True).update(live_at=timezone.now())
    _close_open(run, [StreamOperation.Kind.GO_LIVE], Op.SUCCEEDED, "Von YouTube bestätigt.")


def emergency_stop(*, user, key: str) -> dict:
    """Beendet nur Sitzungen dieses Systems und hält alle Zeitpläne an."""
    StreamControl.load()
    StreamControl.objects.filter(id=1).update(schedules_paused=True)
    stopped = []
    ids = StreamRun.objects.filter(state__in=StreamRun.ACTIVE).values_list("profile_id", flat=True)
    for profile_id in list(ids):
        stop(profile_id, user=user, key=key, reason="Not-Aus")
        stopped.append(str(profile_id))
    StreamRun.objects.filter(replace_at__isnull=False).update(replace_at=None)
    return {"stopped": stopped, "schedules_paused": True}


@transaction.atomic
def mark_prepared(run_id) -> bool:
    """Externe Ressourcen stehen bereit; die Sitzung darf auf einen Runner warten."""
    profile_id = StreamRun.objects.values_list("profile_id", flat=True).get(pk=run_id)
    profile = lock_profile(profile_id)
    run = _lock_active(profile)
    if run is None or run.pk != run_id or run.state != State.PREPARING:
        return False
    run.state = State.QUEUED
    run.queued_at = timezone.now()
    run.save(update_fields=["state", "queued_at"])
    record(run, "Externe Sendung vorbereitet, warte auf Runner")
    return True


@transaction.atomic
def fail(run_id, reason: str) -> None:
    """Abbruch durch eine Vorbereitung oder Prüfung außerhalb des Runners."""
    profile_id = StreamRun.objects.values_list("profile_id", flat=True).get(pk=run_id)
    run = _lock_active(lock_profile(profile_id))
    if run is None or run.pk != run_id:
        return
    if run.state in (State.PREPARING, State.QUEUED):
        finish(run, State.FAILED, reason)
    else:
        run.error = reason[:500]
        if run.state != State.STOPPING:
            _plan_replacement(run)
        run.save(update_fields=["error", "replace_at"])
        _request_stop(run, reason)


# --- Ersatzübertragungen ----------------------------------------------------------


def cancel_replacement(profile: StreamProfile) -> None:
    StreamRun.objects.filter(profile=profile, replace_at__isnull=False).update(replace_at=None)


def _plan_replacement(run: StreamRun) -> None:
    """Nur nach ausdrücklicher Regel und nur für Sendungen, die bestätigt live waren."""
    if (
        run.kind != StreamRun.Kind.BROADCAST
        or run.live_at is None
        or not run.config["recovery"].get("replace_lost_broadcast")
    ):
        return
    now = timezone.now()
    recent = StreamRun.objects.filter(
        profile_id=run.profile_id, trigger="replacement", created_at__gt=now - WINDOW
    ).count()
    if recent >= len(REPLACEMENT_DELAYS):
        record(run, "Grenze der Ersatzübertragungen in 24 Stunden erreicht.", level="error")
        return
    run.replace_at = now + REPLACEMENT_DELAYS[recent]
    record(run, "Ersatzübertragung laut Wiederanlaufregel vorgemerkt", level="warning")


def replace_due(now=None) -> int:
    """Startet vorgemerkte Ersatzübertragungen. Aufruf im Takt der Zeitpläne."""
    now = now or timezone.now()
    rows = StreamRun.objects.filter(replace_at__lte=now).exclude(state__in=StreamRun.ACTIVE)
    return sum(_replace(run_id, now) for run_id in rows.values_list("pk", flat=True))


@transaction.atomic
def _replace(run_id, now) -> int:
    paused = lock_control().schedules_paused
    profile_id = StreamRun.objects.values_list("profile_id", flat=True).get(pk=run_id)
    profile = lock_profile(profile_id)
    run = StreamRun.objects.select_for_update().get(pk=run_id)
    if run.replace_at is None:
        return 0
    run.replace_at = None
    refusal = ""
    wanted = configuration.effective(profile)
    if paused:
        refusal = "Zeitpläne sind angehalten."
    elif _lock_active(profile):
        refusal = "Es läuft bereits eine andere Sitzung."
    elif run.ends_at and run.ends_at <= now:
        refusal = "Das vorgesehene Ende ist erreicht."
    elif not wanted["recovery"]["replace_lost_broadcast"]:
        refusal = "Die Wiederanlaufregel ist ausgeschaltet."
    elif wanted["broadcast"] != run.config["broadcast"]:
        refusal = configuration.BROADCAST_CHANGED
    elif not may_start(run.requested_by, profile, run.kind):
        refusal = "Das freigebende Konto ist nicht mehr berechtigt."
    started = 0
    if not refusal:
        try:
            with transaction.atomic():
                start(
                    profile_id,
                    run.kind,
                    user=run.requested_by,
                    key=f"replace:{run.pk}:{now:%Y%m%dT%H%M%S}",
                    trigger="replacement",
                    ends_at=run.ends_at,
                    replacement=run.replacement + 1,
                )
            started = 1
        except (ControlError, ValueError) as exc:
            refusal = str(exc)
            if run.ended_at and now - run.ended_at < REPLACEMENT_LIMIT:
                run.replace_at = now + REPLACEMENT_RETRY
    run.save(update_fields=["replace_at"])
    if refusal:
        later = " Nächster Versuch in 15 Minuten." if run.replace_at else ""
        record(run, f"Keine Ersatzübertragung: {refusal}{later}", level="warning")
    return started


def lock_control() -> StreamControl:
    """Serialisiert automatische Starts mit Not-Aus und Pause. Immer vor der Profilsperre."""
    StreamControl.load()
    return StreamControl.objects.select_for_update().get(id=1)


@transaction.atomic
def orphan(run_id, reason: str, *, expired_before=None) -> None:
    """Der ausführende Runner ist weg. Fortsetzen nur, wenn das Profil es ausdrücklich erlaubt."""
    profile_id = StreamRun.objects.values_list("profile_id", flat=True).get(pk=run_id)
    profile = lock_profile(profile_id)
    run = _lock_active(profile)
    if run is None or run.pk != run_id or run.state not in StreamRun.LEASED:
        return
    if expired_before is not None and (run.lease_expires_at or expired_before) >= expired_before:
        return  # Lebenszeichen kam kurz vor der Sperre doch noch an.
    if run.state == State.STOPPING:
        finish(run, State.ENDED, reason)
        return
    now = timezone.now()
    if run.resume_window_at is None or now - run.resume_window_at > WINDOW:
        run.resume_window_at, run.resumes_in_window = now, 0
    if run.config["recovery"]["resume_after_interruption"] and run.resumes_in_window < MAX_RESUMES:
        run.resumes += 1
        run.resumes_in_window += 1
        run.state, run.lease, run.lease_expires_at, run.runner = State.QUEUED, None, None, None
        run.queued_at = timezone.now()
        run.save()
        record(run, f"{reason} Sitzung wird laut Profil fortgesetzt.", level="warning")
        return
    finish(run, State.INTERRUPTED, reason)


def housekeeping(now=None) -> None:
    """Zeitlimits, abgelaufene Leases und hängende Vorbereitungen. Beliebig oft aufrufbar."""
    now = now or timezone.now()
    for run_id in StreamRun.objects.filter(
        state__in=StreamRun.LEASED, lease_expires_at__lt=now
    ).values_list("pk", flat=True):
        orphan(run_id, "Der Runner meldet sich nicht mehr.", expired_before=now)
    for run in StreamRun.objects.filter(state__in=StreamRun.ACTIVE, ends_at__lte=now).exclude(
        state=State.STOPPING
    ):
        # Der Schlüssel macht den automatischen Stop trotz mehrfacher Aufrufe einmalig.
        stop(run.profile_id, user=None, key=f"limit:{run.pk}", reason="Zeitlimit erreicht")
    for state, field, limit, text in (
        (State.QUEUED, "queued_at", QUEUE_TIMEOUT, "Kein freier Runner innerhalb der Wartezeit."),
        (
            State.PREPARING,
            "created_at",
            PREPARE_TIMEOUT,
            "Die externe Sendung ließ sich nicht vorbereiten.",
        ),
    ):
        waiting = StreamRun.objects.filter(state=state, **{f"{field}__lt": now - limit})
        for run_id in waiting.values_list("pk", flat=True):
            _expire_waiting(run_id, state, field, now - limit, text)


@transaction.atomic
def _expire_waiting(run_id, state, field, before, text) -> None:
    profile_id = StreamRun.objects.values_list("profile_id", flat=True).get(pk=run_id)
    run = _lock_active(lock_profile(profile_id))
    if run and run.pk == run_id and run.state == state and getattr(run, field) < before:
        finish(run, State.FAILED, text)
