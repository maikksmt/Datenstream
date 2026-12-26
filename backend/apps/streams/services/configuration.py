"""Versionierte Konfiguration mit Prüfung, Übernahme in laufende Sitzungen und Rücknahme."""

from django.db import transaction
from django.db.models import Max
from rest_framework import serializers

from apps.dashboards.modules import DashboardModule, get_module

from .. import config as schema
from ..models import ConfigurationRevision, StreamProfile, StreamRun, StreamSchedule


class RevisionConflict(Exception):
    """Zwischenzeitlich hat jemand anderes gespeichert."""


def module_of(profile: StreamProfile) -> DashboardModule:
    module = get_module(profile.module)
    if module is None:
        raise serializers.ValidationError(
            {"module": [f"Fachmodul {profile.module!r} ist nicht installiert."]}
        )
    return module


def _latest(profile: StreamProfile | None) -> ConfigurationRevision | None:
    return ConfigurationRevision.objects.filter(profile=profile).order_by("-number").first()


def defaults() -> tuple[int, dict]:
    row = _latest(None)
    return (row.number, row.overrides) if row else (0, {})


def overrides(profile: StreamProfile) -> dict:
    row = ConfigurationRevision.objects.filter(profile=profile, number=profile.revision).first()
    return row.overrides if row else {}


def effective(profile: StreamProfile) -> dict:
    return schema.effective(module_of(profile), defaults()[1], overrides(profile))


def active_run(profile: StreamProfile) -> StreamRun | None:
    return profile.runs.filter(state__in=StreamRun.ACTIVE).first()


def pending_effects(run: StreamRun, wanted: dict) -> dict[str, str]:
    """Gruppen, in denen die laufende Sitzung von der gespeicherten Fassung abweicht."""
    return {name: schema.EFFECTS[name] for name in schema.changed_groups(run.config, wanted)}


def apply_to_run(run: StreamRun, wanted: dict, revision: int, effects: set[str]) -> None:
    """Übernimmt nur Gruppen mit den genannten Wirkungen in eine laufende Sitzung."""
    for name, effect in schema.EFFECTS.items():
        if effect in effects:
            run.config[name] = wanted[name]
    if not pending_effects(run, wanted):
        run.applied_revision = revision
    run.save(update_fields=["config", "applied_revision"])


def withdraw_approvals(profile: StreamProfile, reason: str) -> int:
    """Freigaben gelten nur für die Sendung, die beim Freigeben angezeigt wurde.

    Betrifft externe Zeitpläne und vorgemerkte Ersatzübertragungen.
    """
    StreamRun.objects.filter(profile=profile, replace_at__isnull=False).update(replace_at=None)
    return StreamSchedule.objects.filter(
        profile=profile, kind=StreamRun.Kind.BROADCAST, enabled=True
    ).update(
        enabled=False,
        approved_by=None,
        approved_at=None,
        notice=f"Freigabe aufgehoben: {reason}"[:200],
    )


BROADCAST_CHANGED = "Die Einstellungen der externen Sendung wurden geändert."


@transaction.atomic
def save(
    profile: StreamProfile, new: dict, *, user, note: str = "", expected: int | None = None
) -> tuple[ConfigurationRevision, dict, dict[str, str]]:
    """Speichert eine neue Version. Liefert Version, Änderungen und noch offene Wirkungen."""
    profile = StreamProfile.objects.select_for_update().get(pk=profile.pk)
    if expected is not None and expected != profile.revision:
        raise RevisionConflict
    module = module_of(profile)
    _, base = defaults()
    old = overrides(profile)
    cleaned = schema.clean(module, base, new)
    diff = schema.changes(old, cleaned)
    number = (
        ConfigurationRevision.objects.filter(profile=profile).aggregate(n=Max("number"))["n"] or 0
    ) + 1
    revision = ConfigurationRevision.objects.create(
        profile=profile, number=number, overrides=cleaned, note=note, created_by=user
    )
    profile.revision = number
    profile.save(update_fields=["revision", "updated_at"])
    wanted = schema.effective(module, base, cleaned)
    if schema.broadcast_of(base, old) != schema.broadcast_of(base, cleaned):
        withdraw_approvals(profile, BROADCAST_CHANGED)
    pending = {}
    if run := active_run(profile):
        run = StreamRun.objects.select_for_update().get(pk=run.pk)
        apply_to_run(run, wanted, number, {schema.IMMEDIATE})
        pending = pending_effects(run, wanted)
    return revision, diff, pending


@transaction.atomic
def save_defaults(new: dict, *, user, note: str = "", expected: int | None = None):
    """Globale Standardwerte. Ungültige Kombinationen mit Profilen werden abgelehnt."""
    # Die Sperre über alle Profile verhindert Speichern gegen veraltete Standardwerte.
    profiles = list(StreamProfile.objects.select_for_update().order_by("pk"))
    current, old = defaults()
    if expected is not None and expected != current:
        raise RevisionConflict
    cleaned = schema.clean(None, {}, new)
    errors = {}
    for profile in profiles:
        module = get_module(profile.module)
        if module is None:
            continue
        try:
            schema.effective(module, cleaned, overrides(profile))
        except serializers.ValidationError as exc:
            errors[profile.name] = exc.detail
    if errors:
        raise serializers.ValidationError({"profiles": errors})
    revision = ConfigurationRevision.objects.create(
        profile=None, number=current + 1, overrides=cleaned, note=note, created_by=user
    )
    for profile in profiles:
        own = overrides(profile)
        if schema.broadcast_of(old, own) != schema.broadcast_of(cleaned, own):
            withdraw_approvals(profile, BROADCAST_CHANGED)
        if run := active_run(profile):
            run = StreamRun.objects.select_for_update().get(pk=run.pk)
            apply_to_run(run, effective(profile), profile.revision, {schema.IMMEDIATE})
    return revision, schema.changes(old, cleaned)


@transaction.atomic
def create_profile(
    *, name, slug, module: str, user, description="", target=None, overrides=None, restricted=False
) -> StreamProfile:
    installed = get_module(module)
    if installed is None:
        raise serializers.ValidationError({"module": ["Dieses Fachmodul ist nicht installiert."]})
    cleaned = schema.clean(installed, defaults()[1], overrides or {})
    profile = StreamProfile.objects.create(
        name=name,
        slug=slug,
        module=module,
        description=description,
        target=target,
        restricted=restricted,
    )
    ConfigurationRevision.objects.create(
        profile=profile, number=1, overrides=cleaned, note="Angelegt", created_by=user
    )
    return profile
