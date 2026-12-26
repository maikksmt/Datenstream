"""Betriebszustand als Liste einzelner Störungen; Grundlage für Anzeige und Meldungen."""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.core import clock
from apps.hydrology.services import status
from apps.hydrology.services.states import water_level_series
from apps.streams.models import StreamControl, StreamProfile, StreamRun
from apps.streams.services import readiness
from apps.youtube.models import YouTubeConnection

from ..models import BackupRun

BACKUP_OVERDUE = timedelta(hours=36)
VERIFY_OVERDUE = timedelta(days=3)  # zusätzlich zum eingestellten Abstand der Restore-Probe


@dataclass(frozen=True)
class Condition:
    key: str
    text: str
    # So lange muss die Störung anhalten, bevor sie gemeldet wird; None: nur Anzeige.
    after: timedelta | None = timedelta(minutes=3)
    # Verschärfung derselben Sache; der Schlüssel bleibt dabei gleich.
    level: int = 1


def _host(now) -> list[Condition]:
    from apps.control.services import telemetry

    result = []
    values = telemetry.host()
    if values["disk_total"]:
        share = values["disk_free"] / values["disk_total"]
        if share < 0.2:
            result.append(
                Condition(
                    "disk",
                    f"Auf dem Server sind nur noch {share:.0%} Speicherplatz frei.",
                    level=2 if share < 0.1 else 1,
                )
            )
    if values["memory_total"] and values["memory_available"] is not None:
        share = values["memory_available"] / values["memory_total"]
        if share < 0.07:
            result.append(
                Condition(
                    "memory",
                    f"Auf dem Server sind nur noch {share:.0%} Arbeitsspeicher verfügbar.",
                    timedelta(minutes=5),
                )
            )
    beats = telemetry.heartbeats(now)
    for name, text in (
        ("beat", "Der Zeitgeber (Beat) meldet sich nicht."),
        ("worker", "Der Import-Worker meldet sich nicht."),
        (
            "control_worker",
            "Der Steuerungs-Worker meldet sich nicht. Zeitpläne, YouTube-Abgleich und Meldungen "
            "ruhen; Start und Stop lokaler Ausgaben funktionieren weiter.",
        ),
    ):
        if not beats[name]["ok"]:
            result.append(Condition(name, text))
    return result


def _data() -> list[Condition]:
    now = clock.now()
    if status.job_states(now)["current"]["state"] != "ok":
        return [
            Condition(
                "data",
                "Der Abruf der Wasserstände ist überfällig oder scheitert.",
                timedelta(minutes=15),
                level=2,
            )
        ]
    freshness = Counter(row.freshness for row in water_level_series(now))
    total = sum(freshness.values())
    if total and freshness["fresh"] * 2 < total:
        return [
            Condition(
                "data",
                f"Nur {freshness['fresh']} von {total} Messreihen sind aktuell.",
                timedelta(minutes=30),
            )
        ]
    return []


def _streams(now) -> list[Condition]:
    from apps.control.services import presentation

    result = []
    if not readiness.online_runners().exists():
        result.append(
            Condition("runner", "Kein Runner verbunden. Streams können nicht starten oder laufen.")
        )
    if StreamControl.load().schedules_paused:
        result.append(Condition("schedules", "Alle Zeitpläne sind angehalten.", None))
    for profile in StreamProfile.objects.filter(archived_at__isnull=True).select_related("target"):
        run = profile.runs.filter(state__in=StreamRun.ACTIVE).first()
        last = profile.runs.exclude(state__in=StreamRun.ACTIVE).first()
        state = presentation.status_of(profile, run, last)
        key = f"stream:{profile.pk}"
        if run is None and last and last.kind == StreamRun.Kind.BROADCAST:
            external = getattr(last, "youtube", None)
            if state == "failed":
                reason = last.error or last.end_reason
                text = f"{profile.name}: Sendung beendet. {reason}"
                result.append(Condition(key, text[:300], timedelta(0), level=2))
            elif external and external.external == "unknown":
                result.append(
                    Condition(key, f"{profile.name}: Das Ende der Sendung auf YouTube ist unklar.")
                )
        elif run and run.kind == StreamRun.Kind.BROADCAST and not run.encoder_paused:
            was_live = run.live_at is not None
            if state == "unconfirmed":
                result.append(
                    Condition(
                        key,
                        f"{profile.name}: YouTube bestätigt den Zustand der Sendung nicht.",
                        timedelta(minutes=5),
                    )
                )
            elif was_live and state in ("starting", "queued", "encoding"):
                result.append(
                    Condition(key, f"{profile.name}: Bei YouTube kommt kein Video mehr an.")
                )
    for connection in YouTubeConnection.objects.filter(status="reauth_required"):
        result.append(
            Condition(
                f"youtube:{connection.pk}",
                f"YouTube-Kanal „{connection.channel_title}“ muss neu verbunden werden.",
                timedelta(0),
            )
        )
    return result


def _backups(now) -> list[Condition]:
    if not settings.BACKUP["ENABLED"]:
        return [Condition("backup_off", "Automatische Sicherungen sind nicht eingerichtet.", None)]
    done = BackupRun.objects.filter(state=BackupRun.State.SUCCEEDED)
    first = BackupRun.objects.order_by("requested_at").first()
    result = []
    if not done.filter(finished_at__gt=now - BACKUP_OVERDUE).exists():
        # Vor der ersten geplanten Sicherung ist noch nichts überfällig.
        if first and first.requested_at < now - BACKUP_OVERDUE:
            result.append(
                Condition("backup", "Seit über 36 Stunden gelang keine Sicherung.", timedelta(0))
            )
        else:
            # Der letzte abgeschlossene Lauf zählt: Ein neuer Versuch ist noch keine Entwarnung.
            latest = BackupRun.objects.exclude(finished_at=None).first()
            if latest and latest.state == BackupRun.State.FAILED:
                result.append(
                    Condition("backup", f"Sicherung fehlgeschlagen: {latest.error}"[:300])
                )
            elif latest is None:
                # Läuft der Sicherungsdienst nie an, muss das irgendwann gemeldet werden.
                result.append(Condition("backup", "Es gibt noch keine Sicherung.", BACKUP_OVERDUE))
    if not settings.BACKUP["REPOSITORY"]:
        result.append(
            Condition(
                "backup_local",
                "Sicherungen liegen nur auf diesem Server. Es fehlt ein externes Ziel.",
                None,
            )
        )
    limit = timedelta(days=settings.BACKUP["VERIFY_DAYS"]) + VERIFY_OVERDUE
    unverified = not done.filter(verified_at__gt=now - limit).exists()
    if first and first.requested_at < now - limit and unverified:
        result.append(
            Condition("backup_verify", "Die Restore-Probe der Sicherungen ist überfällig.")
        )
    return result


def current(now=None) -> list[Condition]:
    now = now or timezone.now()
    return [*_host(now), *_data(), *_streams(now), *_backups(now)]
