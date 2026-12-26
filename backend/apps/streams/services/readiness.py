"""Voraussetzungen eines Starts, getrennt nach blockierend und Hinweis."""

from datetime import timedelta

from django.utils import timezone

from apps.dashboards.modules import Check

from ..models import Runner, StreamControl, StreamProfile, StreamRun
from . import broadcasting, configuration

RUNNER_FRESH = timedelta(seconds=30)


def online_runners():
    return Runner.objects.filter(heartbeat_at__gte=timezone.now() - RUNNER_FRESH)


def capacity() -> dict:
    limit = StreamControl.load().max_parallel
    runners = list(online_runners())
    total = min(limit, sum(runner.capacity for runner in runners))
    used = StreamRun.objects.filter(state__in=StreamRun.LEASED).count()
    return {
        "runners_online": len(runners),
        "total": total,
        "used": used,
        "queued": StreamRun.objects.filter(state=StreamRun.State.QUEUED).count(),
        "limit": limit,
    }


def checks(profile: StreamProfile, kind: str) -> list[Check]:
    module = configuration.module_of(profile)
    usable = profile.enabled and profile.archived_at is None
    space = capacity()
    result = [
        Check(
            "profile_enabled",
            "Profil aktiviert",
            usable,
            "Das Profil ist aktiviert."
            if usable
            else "Das Profil ist deaktiviert oder archiviert.",
            blocking=True,
        ),
        *module.readiness(),
        Check(
            "runner_online",
            "Runner verbunden",
            space["runners_online"] > 0,
            f"{space['runners_online']} Runner verbunden."
            if space["runners_online"]
            else "Kein Runner verbunden. Der Start wartet, bis sich einer meldet.",
        ),
        Check(
            "runner_capacity",
            "Freie Runnerkapazität",
            space["used"] < space["total"],
            f"{space['used']} von {space['total']} Plätzen belegt.",
        ),
    ]
    if kind == StreamRun.Kind.BROADCAST:
        provider = broadcasting.provider_of(profile)
        if provider is None:
            result.append(
                Check(
                    "target",
                    "Externes Ziel zugeordnet",
                    False,
                    "Dem Profil ist kein Streamingziel zugeordnet.",
                    blocking=True,
                )
            )
        else:
            result += provider.checks(profile, configuration.effective(profile))
    return result
