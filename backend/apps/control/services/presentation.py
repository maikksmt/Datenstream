"""Zusammengefasster Zustand je Profil. Grün gibt es nur für tatsächlich Bestätigtes."""

from apps.dashboards.modules import get_module
from apps.streams.models import StreamOperation, StreamProfile, StreamRun
from apps.streams.services import broadcasting, configuration, schedules

from .. import roles
from .access import may

State = StreamRun.State
LABELS = {
    "configured": "konfiguriert",
    "ready": "bereit",
    "queued": "wartet auf Runner",
    "preparing": "wird vorbereitet",
    "starting": "startet",
    "local_test": "lokaler Test läuft",
    "encoding": "sendet Video, noch nicht live",
    "preview": "Vorschau auf YouTube",
    "live": "LIVE",
    "stopping": "stoppt",
    "failed": "gestört",
    "authorization_required": "Autorisierung erforderlich",
    "disabled": "deaktiviert",
}


def status_of(profile: StreamProfile, run: StreamRun | None, last: StreamRun | None) -> str:
    if run is None:
        if not profile.enabled or profile.archived_at:
            return "disabled"
        if profile.target and profile.target.kind == "youtube":
            connection = getattr(profile.target, "youtube", None)
            if connection is None or connection.status != "connected":
                return "authorization_required"
        if last and last.state in (State.FAILED, State.INTERRUPTED):
            return "failed"
        return "ready" if last or profile.target_id else "configured"
    simple = {
        State.PREPARING: "preparing",
        State.QUEUED: "queued",
        State.STARTING: "starting",
        State.STOPPING: "stopping",
    }
    if run.state in simple:
        return simple[run.state]
    if run.kind == StreamRun.Kind.LOCAL_TEST:
        return "local_test"
    external = (provider := broadcasting.provider_of(profile)) and provider.state(run)
    if not external:
        return "encoding"
    if external["external"] == "open" and external["stream_status"] == "active":
        # Ohne bestätigten Videoempfang ist auch eine laufende Sendung nicht „live“.
        if external["life_cycle"] == "live":
            return "live"
        if external["life_cycle"] == "testing":
            return "preview"
    return "encoding"


def summary(profile: StreamProfile, user) -> dict:
    module = get_module(profile.module)
    config = configuration.effective(profile) if module else None
    run = configuration.active_run(profile)
    last = profile.runs.exclude(state__in=StreamRun.ACTIVE).first()
    status = status_of(profile, run, last) if module else "failed"
    source = module.source() if module else None
    planned = [
        moment
        for schedule in profile.schedules.filter(enabled=True)
        for moment in schedules.upcoming(schedule, limit=1)
    ]
    return {
        "id": profile.pk,
        "slug": profile.slug,
        "name": profile.name,
        "description": profile.description,
        "module": profile.module,
        "module_title": module.title if module else "nicht installiert",
        "component": module.component if module else "",
        "source": source["name"] if source else None,
        "title": config["display"]["title"] if config else profile.name,
        "target": profile.target,
        "enabled": profile.enabled,
        "archived": profile.archived_at is not None,
        "restricted": profile.restricted,
        "desired_state": profile.desired_state,
        "status": status,
        "status_label": LABELS[status],
        "maintenance": profile.maintenance,
        "rotation_paused": profile.rotation_paused,
        "revision": profile.revision,
        "data": module.freshness(config["module"])
        if module
        else {
            "stations": 0,
            "fresh": 0,
            "newest_measured_at": None,
            "age_seconds": None,
            "last_import_at": None,
        },
        "run": run,
        "last_run": last,
        "pending_operation": profile.operations.filter(state=StreamOperation.State.PENDING).first(),
        "pending_effects": configuration.pending_effects(run, config) if run and config else {},
        "next_start_at": min(planned, default=None),
        "allowed": {
            "configure": may(user, profile, roles.CONFIGURE),
            "operate": may(user, profile, roles.OPERATE),
            "broadcast": may(user, profile, roles.BROADCAST),
        },
    }
