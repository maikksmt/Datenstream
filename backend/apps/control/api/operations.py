from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError
from django.db.models import Count, Max, Min, Q
from django.http import Http404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from kombu.exceptions import OperationalError as BrokerError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core import clock
from apps.dashboards.modules import all_modules
from apps.datasources.models import DataSource, ImportRun, SourceThrottle
from apps.hydrology import tasks as hydrology_tasks
from apps.hydrology.models import CondensedDay, HistoryGap, Station, TimeSeries, WaterBody
from apps.hydrology.services import condense, status
from apps.hydrology.services.sources import (
    WATER_LEVEL,
    ImportsDisabled,
    job_is_running,
    live_source,
    visible_source_slug,
)
from apps.hydrology.services.states import water_level_series
from apps.operations import tasks as operations_tasks
from apps.operations.models import Alert, BackupRun
from apps.operations.services import backup, conditions, notify
from apps.retention.models import RetentionPolicy, RetentionRun
from apps.retention.services import policy
from apps.streams.models import Runner, StreamControl, StreamingTarget, StreamProfile, StreamRun
from apps.streams.services import configuration, control, readiness

from .. import roles
from ..models import AuditEvent, MetricSample
from ..services import audit, presentation, telemetry
from . import serializers as s
from .base import ControlView, Refused


def _all_warnings(now) -> list[dict]:
    return [{"key": item.key, "text": item.text} for item in conditions.current(now)]


def _backups() -> dict:
    return {
        "enabled": settings.BACKUP["ENABLED"],
        "external": settings.BACKUP["REPOSITORY"],
        "time": settings.BACKUP["TIME"],
        "verify_days": settings.BACKUP["VERIFY_DAYS"],
        "runs": BackupRun.objects.select_related("requested_by")[:10],
    }


def _notifications() -> dict:
    return {
        "channels": notify.channels(),
        "heartbeat": bool(settings.NOTIFY["HEARTBEAT_URL"]),
        "heartbeat_at": cache.get(notify.LAST_PING),
        "last_test": cache.get(notify.LAST_TEST),
        "alerts": Alert.objects.filter(resolved_at=None),
    }


class OverviewView(ControlView):
    @extend_schema(
        operation_id="control_overview", summary="Übersicht", responses=s.OverviewSerializer
    )
    def get(self, request):
        now = timezone.now()
        rows = StreamProfile.objects.filter(archived_at__isnull=True).select_related(
            "target__youtube"
        )
        profiles = [presentation.summary(row, request.user) for row in rows]
        jobs, coverage = status.job_states(clock.now()), status.history_coverage(clock.now())
        counts, database = telemetry.counts(), telemetry.database()
        source = DataSource.objects.get(slug=visible_source_slug())
        data = {
            "generated_at": now,
            "data_mode": settings.DATA_MODE,
            "streams": {
                "configured": len(profiles),
                "active": sum(p["run"] is not None for p in profiles),
                "failed": sum(p["status"] == "failed" for p in profiles),
                "live": sum(p["status"] == "live" for p in profiles),
            },
            "capacity": readiness.capacity(),
            "data": {
                "system_state": status.system_state(jobs, coverage),
                "source_enabled": source.enabled,
                "stations": counts["stations"],
                "measurement_rows": database["tables"]["measurements"]["rows_estimate"],
                "imports_24h": counts["imports_24h"],
                "last_import_at": jobs["current"]["last_success_at"],
            },
            "database_bytes": database["total_bytes"],
            "schedules_paused": StreamControl.load().schedules_paused,
            "warnings": _all_warnings(now),
            "profiles": profiles,
        }
        return Response(s.OverviewSerializer(data).data)


class SystemView(ControlView):
    @extend_schema(
        operation_id="control_system", summary="System und Prozesse", responses=s.SystemSerializer
    )
    def get(self, request):
        now = timezone.now()
        sample = MetricSample.objects.filter(at__gte=now - timedelta(minutes=15)).first()
        cache.set("control:probe", "ok", 10)
        fresh = now - readiness.RUNNER_FRESH
        data = {
            "generated_at": now,
            "version": settings.VERSION,
            "host": telemetry.host(),
            "web_container": telemetry.container(),
            "worker_container": sample.values.get("container") if sample else None,
            "worker_sampled_at": sample.at if sample else None,
            "database": telemetry.database(),
            "growth": telemetry.growth(now),
            "broker": telemetry.broker(),
            "cache_ok": cache.get("control:probe") == "ok",
            "heartbeats": telemetry.heartbeats(now),
            "runners": [
                {
                    "name": runner.name,
                    "online": runner.heartbeat_at >= fresh,
                    "version": runner.version,
                    "capacity": runner.capacity,
                    "active_runs": runner.leased,
                    "started_at": runner.started_at,
                    "heartbeat_at": runner.heartbeat_at,
                    "metrics": runner.metrics,
                }
                for runner in Runner.objects.annotate(
                    leased=Count("runs", filter=Q(runs__state__in=StreamRun.LEASED))
                )
            ],
            "capacity": readiness.capacity(),
            "backups": _backups(),
            "notifications": _notifications(),
            "warnings": _all_warnings(now),
        }
        return Response(s.SystemSerializer(data).data)


class BackupView(ControlView):
    write_permission = roles.RETENTION
    audit_action = "sicherung_anfordern"

    @extend_schema(
        operation_id="control_backup",
        summary="Sicherung anfordern",
        description="Ausgeführt wird sie vom eigenen Sicherungsdienst.",
        request=None,
        responses={202: s.BackupsSerializer},
    )
    def post(self, request):
        if not settings.BACKUP["ENABLED"]:
            raise Refused("Automatische Sicherungen sind auf diesem Server nicht eingerichtet.")
        if not backup.request(request.user):
            raise Refused("Es ist bereits eine Sicherung angefordert.")
        audit.log(self.audit_action, request=request, label="Datenbank")
        return Response(s.BackupsSerializer(_backups()).data, status=202)


class NotifyTestView(ControlView):
    write_permission = roles.RETENTION
    audit_action = "benachrichtigung_testen"

    @extend_schema(
        operation_id="control_notify_test",
        summary="Testmeldung über alle eingerichteten Wege senden",
        request=None,
        responses={202: s.NotificationsSerializer},
    )
    def post(self, request):
        if not notify.channels():
            raise Refused("Es ist kein Benachrichtigungsweg eingerichtet.")
        try:
            operations_tasks.notify_test.apply_async(expires=120, retry=False)
        except (BrokerError, OSError) as exc:
            raise Refused("Die Warteschlange ist nicht erreichbar.") from exc
        audit.log(self.audit_action, request=request, label="Benachrichtigung")
        return Response(s.NotificationsSerializer(_notifications()).data, status=202)


class ParallelView(ControlView):
    write_permission = roles.RETENTION
    audit_action = "parallelität_ändern"

    @extend_schema(
        operation_id="control_parallel",
        summary="Höchstzahl gleichzeitiger Streams",
        request=s.ParallelSerializer,
        responses=s.CapacitySerializer,
    )
    def put(self, request):
        value = self.data(s.ParallelSerializer)["max_parallel"]
        old = StreamControl.load().max_parallel
        StreamControl.objects.filter(id=1).update(max_parallel=value)
        audit.log(
            self.audit_action,
            request=request,
            label="Streamsteuerung",
            changes={"max_parallel": {"alt": old, "neu": value}},
        )
        return Response(readiness.capacity())


class EmergencyStopView(ControlView):
    """Ohne Passwortabfrage: Ein Not-Aus darf nicht an einer Rückfrage scheitern."""

    write_permission = roles.OPERATE
    audit_action = "not_aus"

    @extend_schema(
        operation_id="control_emergency_stop",
        summary="Alle Sitzungen dieses Systems beenden und Zeitpläne anhalten",
        request=s.ActionSerializer,
        responses=s.EmergencyStopSerializer,
    )
    def post(self, request):
        key = self.data(s.ActionSerializer)["key"]
        result = control.emergency_stop(user=request.user, key=key)
        audit.log(self.audit_action, request=request, label="Alle Streams", changes=result)
        return Response(result)


class SchedulePauseView(ControlView):
    write_permission = roles.OPERATE
    audit_action = "zeitpläne_anhalten"

    @extend_schema(
        operation_id="control_schedules_pause",
        summary="Alle Zeitpläne anhalten oder fortsetzen",
        request=s.PauseSerializer,
        responses=s.PauseSerializer,
    )
    def post(self, request):
        paused = self.data(s.PauseSerializer)["paused"]
        if not paused:
            self.require(roles.BROADCAST)
            self.require_confirmation()
        StreamControl.load()
        StreamControl.objects.filter(id=1).update(schedules_paused=paused)
        audit.log(
            self.audit_action,
            request=request,
            label="Zeitpläne",
            detail="angehalten" if paused else "fortgesetzt",
        )
        return Response({"paused": paused})


# --- Datenquellen -----------------------------------------------------------------

INTERVALS = {
    "catalog": "METADATA_INTERVAL",
    "current": "CURRENT_INTERVAL",
    "history": "RECONCILE_INTERVAL",
}


def _source(source: DataSource) -> dict:
    now = clock.now()
    config = settings.PEGELONLINE
    series = TimeSeries.objects.filter(
        station__source=source, station__active=True, source_code=WATER_LEVEL
    )
    fresh = dict(
        water_level_series(now).values_list("freshness").annotate(n=Count("id")).order_by()
    )
    cursor = series.aggregate(
        oldest_until=Min("history_reconciled_until"),
        newest_until=Max("history_reconciled_until"),
        with_error=Count("id", filter=~Q(history_error="")),
        unit_conflicts=Count("id", filter=~Q(unit_conflict="")),
    )
    states = status.job_states(now)
    last_try = dict(
        ImportRun.objects.filter(source=source)
        .order_by()
        .values_list("job")
        .annotate(at=Max("started_at"))
    )
    blocked = ""
    try:
        live_source()
    except ImportsDisabled as exc:
        blocked = str(exc)
    throttle = SourceThrottle.objects.filter(source=source).first()
    gaps = HistoryGap.objects.filter(time_series__station__source=source)
    return {
        "slug": source.slug,
        "name": source.name,
        "is_demo": source.is_demo,
        "enabled": source.enabled,
        "importable": not blocked,
        "blocked_reason": blocked,
        "documentation_url": source.documentation_url,
        "license_name": source.license_name,
        "fresh": fresh.get("fresh", 0),
        "stale": fresh.get("stale", 0),
        "unknown": fresh.get("unknown", 0),
        "freshness_rule": (
            "Ein Wert gilt bis zum Dreifachen seines Messintervalls als aktuell, mindestens "
            f"30 Minuten; ohne bekanntes Intervall {settings.FRESHNESS_MINUTES_FALLBACK} Minuten."
        ),
        "jobs": [
            {
                "job": job,
                "label": ImportRun.Job(job).label,
                "state": states[job]["state"],
                "running": job_is_running(job),
                "interval_seconds": config[name],
                "last_success_at": states[job]["last_success_at"],
                # Der Historienabgleich arbeitet fällige Reihen laufend ab.
                "next_due_at": last_try[job] + timedelta(seconds=config[name])
                if not blocked and job in last_try and job != "history"
                else None,
            }
            for job, name in INTERVALS.items()
        ],
        "cursor": {**status.history_coverage(now), **cursor},
        "budget": {
            "requests_per_minute": config["REQUESTS_PER_MINUTE"],
            "max_concurrency": config["MAX_CONCURRENCY"],
            "next_request_at": throttle.next_request_at if throttle else None,
            "paused_until": throttle.paused_until if throttle else None,
        },
        "gaps": [
            {"station": gap.time_series.station.shortname, "start": gap.start, "end": gap.end}
            for gap in gaps.select_related("time_series__station")[:20]
        ],
        "gap_count": gaps.count(),
    }


def _visible_source(slug: str) -> DataSource:
    source = DataSource.objects.filter(slug=slug).first()
    if source is None or source.slug != visible_source_slug():
        raise Http404
    return source


class SourceListView(ControlView):
    @extend_schema(
        operation_id="control_sources", summary="Datenquellen", responses=s.SourceListSerializer
    )
    def get(self, request):
        source = DataSource.objects.get(slug=visible_source_slug())
        return Response(s.SourceListSerializer({"results": [_source(source)]}).data)


class ImportRunListView(ControlView):
    @extend_schema(
        operation_id="control_import_runs",
        summary="Letzte 50 Importläufe",
        parameters=[
            OpenApiParameter("job", str, enum=ImportRun.Job.values),
            OpenApiParameter("failed", bool, description="nur mit Fehlern"),
        ],
        responses=s.ImportRunListSerializer,
    )
    def get(self, request, slug):
        rows = ImportRun.objects.filter(source=_visible_source(slug))
        if job := request.query_params.get("job"):
            if job not in ImportRun.Job.values:
                raise ValidationError({"job": ["Unbekannter Auftrag."]})
            rows = rows.filter(job=job)
        if request.query_params.get("failed") == "true":
            rows = rows.filter(error_count__gt=0)
        rows = list(rows[:50])
        for row in rows:
            row.duration_seconds = (
                (row.finished_at - row.started_at).total_seconds() if row.finished_at else None
            )
        return Response(s.ImportRunListSerializer({"results": rows}).data)


class SourceEnableView(ControlView):
    write_permission = roles.SOURCES
    audit_action = "datenquelle_schalten"

    @extend_schema(
        operation_id="control_source_enable",
        summary="Importe anhalten oder fortsetzen; laufende Streams zeigen dann alternde Werte",
        request=s.SourceEnableSerializer,
        responses=s.DataSourceSerializer,
    )
    def post(self, request, slug):
        source = _visible_source(slug)
        source.enabled = self.data(s.SourceEnableSerializer)["enabled"]
        source.save(update_fields=["enabled"])
        audit.log(
            self.audit_action,
            request=request,
            target=source,
            detail="fortgesetzt" if source.enabled else "angehalten",
        )
        return Response(s.DataSourceSerializer(_source(source)).data)


class SourceSyncView(ControlView):
    write_permission = roles.SOURCES
    audit_action = "import_auslösen"
    COOLDOWN = timedelta(seconds=60)

    @extend_schema(
        operation_id="control_source_sync",
        summary="Import einreihen; das gemeinsame Abrufbudget gilt weiter",
        request=s.SyncRequestSerializer,
        responses={202: s.QueuedSerializer},
    )
    def post(self, request, slug):
        source = _visible_source(slug)
        job = self.data(s.SyncRequestSerializer)["job"]
        try:
            live_source()
        except ImportsDisabled as exc:
            raise Refused(str(exc)) from exc
        if job_is_running(job):
            raise Refused("Dieser Import läuft bereits.")
        recent = ImportRun.objects.filter(
            source=source, job=job, started_at__gte=timezone.now() - self.COOLDOWN
        )
        if recent.exists():
            raise Refused("Dieser Import lief vor weniger als einer Minute.")
        try:
            hydrology_tasks.TASKS[job].apply_async(expires=120, retry=False)
        except (BrokerError, OSError) as exc:
            raise Refused(
                "Die Warteschlange ist nicht erreichbar. Der nächste planmäßige Lauf folgt."
            ) from exc
        audit.log(self.audit_action, request=request, target=source, detail=job)
        return Response({"queued": True, "detail": "Import eingereiht."}, status=202)


# --- Aufbewahrung -----------------------------------------------------------------


def _retention() -> dict:
    now = timezone.now()
    row = RetentionPolicy.load()
    days = CondensedDay.objects.aggregate(
        days=Count("day", filter=Q(dirty=False)),
        oldest=Min("day", filter=Q(dirty=False)),
        newest=Max("day", filter=Q(dirty=False)),
        failed_days=Count("day", filter=~Q(error="")),
        deleted_days=Count("day", filter=Q(deletion_started_at__isnull=False)),
    )
    return {
        "version": row.version,
        "values": row.values(),
        "defaults": RetentionPolicy().values(),
        "active": row.active,
        "activated_at": row.activated_at,
        "activated_by": row.activated_by.get_username() if row.activated_by else None,
        "next_run_at": policy.next_run(now),
        "condensed": {**days, "open_days": len(condense.pending_days(now))},
        "runs": RetentionRun.objects.all()[:15],
    }


class RetentionView(ControlView):
    write_permission = roles.RETENTION
    audit_action = "aufbewahrung_ändern"

    def _response(self):
        return Response(s.RetentionSerializer(_retention()).data)

    @extend_schema(
        operation_id="control_retention",
        summary="Aufbewahrungsrichtlinie",
        responses=s.RetentionSerializer,
    )
    def get(self, request):
        return self._response()

    @extend_schema(
        operation_id="control_retention_save",
        summary="Fristen ändern; eine Verkürzung nimmt die Freigabe zurück",
        request=s.PolicyWriteSerializer,
        responses=s.RetentionSerializer,
    )
    def put(self, request):
        data = self.data(s.PolicyWriteSerializer)
        version = data.pop("expected_version")
        old = RetentionPolicy.load().values()
        _, revoked = _policy(policy.update, data, user=request.user, expected_version=version)
        audit.log(
            self.audit_action,
            request=request,
            label="Aufbewahrungsrichtlinie",
            detail="Freigabe zurückgenommen" if revoked else "",
            changes={
                key: {"alt": old[key], "neu": value}
                for key, value in data.items()
                if old[key] != value
            },
        )
        return self._response()


def _policy(function, *args, **kwargs):
    from django.core.exceptions import ValidationError as ModelError

    try:
        return function(*args, **kwargs)
    except policy.PolicyError as exc:
        raise Refused(str(exc)) from exc
    except ModelError as exc:
        fields = exc.message_dict if hasattr(exc, "error_dict") else {"non_field": exc.messages}
        raise ValidationError(fields) from exc


class RetentionDryRunView(ControlView):
    write_permission = roles.RETENTION
    audit_action = "aufbewahrung_probelauf"

    @extend_schema(
        operation_id="control_retention_dry_run",
        summary="Löschumfang berechnen, ohne etwas zu löschen",
        description="Mit values werden noch nicht gespeicherte Fristen durchgerechnet.",
        request=s.DryRunSerializer,
        responses={201: s.RetentionRunSerializer},
    )
    def post(self, request):
        values = self.data(s.DryRunSerializer).get("values")
        try:
            run = _policy(policy.dry_run, user=request.user, values=values)
        except DatabaseError as exc:
            raise Refused("Der Probelauf ist fehlgeschlagen.") from exc
        audit.log(self.audit_action, request=request, label="Aufbewahrungsrichtlinie")
        return Response(s.RetentionRunSerializer(run).data, status=201)


class RetentionActivateView(RetentionView):
    audit_action = "aufbewahrung_freigeben"
    http_method_names = ["post", "options"]

    @extend_schema(
        operation_id="control_retention_activate",
        summary="Löschung nach geprüftem Probelauf freigeben",
        request=s.ActivateSerializer,
        responses=s.RetentionSerializer,
    )
    def post(self, request):
        data = self.data(s.ActivateSerializer)
        self.require_confirmation()
        _policy(policy.activate, user=request.user, dry_run_id=data["dry_run_id"])
        audit.log(self.audit_action, request=request, label="Aufbewahrungsrichtlinie")
        return self._response()


class RetentionDeactivateView(RetentionView):
    audit_action = "aufbewahrung_anhalten"
    http_method_names = ["post", "options"]

    @extend_schema(
        operation_id="control_retention_deactivate",
        summary="Löschung sofort anhalten",
        request=None,
        responses=s.RetentionSerializer,
    )
    def post(self, request):
        policy.deactivate()
        audit.log(self.audit_action, request=request, label="Aufbewahrungsrichtlinie")
        return self._response()


# --- Auswahlwerte, Einrichtung, Audit ---------------------------------------------


class OptionsView(ControlView):
    @extend_schema(
        operation_id="control_options",
        summary="Auswahlwerte für Formulare",
        responses=s.OptionsSerializer,
    )
    def get(self, request):
        waters = (
            WaterBody.objects.filter(
                source__slug=visible_source_slug(),
                stations__active=True,
                stations__series__source_code=WATER_LEVEL,
            )
            .order_by("shortname")
            .values_list("shortname", flat=True)
            .distinct()
        )
        data = {
            "modules": all_modules().values(),
            "targets": StreamingTarget.objects.filter(active=True),
            "waters": list(waters),
            "defaults_revision": configuration.defaults()[0],
        }
        return Response(s.OptionsSerializer(data).data)


class StationOptionsView(ControlView):
    @extend_schema(
        operation_id="control_station_options",
        summary="Stationen suchen",
        parameters=[
            OpenApiParameter("search", str, description="Teil des Namens"),
            OpenApiParameter("ids", str, description="externe Kennungen, durch Komma getrennt"),
        ],
        responses=s.StationOptionsSerializer,
    )
    def get(self, request):
        rows = Station.objects.filter(
            source__slug=visible_source_slug(), active=True, series__source_code=WATER_LEVEL
        ).select_related("water_body")
        if ids := request.query_params.get("ids"):
            rows = rows.filter(external_id__in=ids.split(",")[:300])
        else:
            search = request.query_params.get("search", "").replace("\x00", "").strip()[:100]
            rows = rows.filter(
                Q(shortname__icontains=search) | Q(water_body__shortname__icontains=search)
            )[:30]
        results = [
            {
                "external_id": row.external_id,
                "name": row.shortname,
                "water": row.water_body.shortname if row.water_body else None,
            }
            for row in rows
        ]
        return Response({"results": results})


class SetupView(ControlView):
    @extend_schema(
        operation_id="control_setup",
        summary="Einrichtung und Bereitschaft",
        responses=s.SetupSerializer,
    )
    def get(self, request):
        from apps.youtube.models import YouTubeConnection
        from apps.youtube.services import accounts
        from apps.youtube.services.provider import LIVE_TEXT

        now = clock.now()
        jobs = status.job_states(now)
        broker = telemetry.broker()
        beats = telemetry.heartbeats(timezone.now())
        test = StreamRun.objects.filter(kind="local_test", probe__ok=True).first()
        missing = accounts.missing_settings()
        connections = list(YouTubeConnection.objects.order_by("channel_title"))
        usable = [row for row in connections if row.status == "connected"]
        connected = bool(usable)
        # Bei mehreren Kanälen zählt, ob mindestens einer senden darf.
        states = {row.live_access for row in usable}
        order = ("available", "not_enabled", "blocked", "unknown")
        live = next((state for state in order if state in states), "unknown")
        if connected:
            authorization = f"Verbunden: {', '.join(row.channel_title for row in usable)}."
        elif connections:
            authorization = "Die Autorisierung ist abgelaufen oder widerrufen. Bitte neu verbinden."
        else:
            authorization = "Noch kein Kanal autorisiert."

        def step(key, label, done, detail, href="", optional=False):
            state = "done" if done else "optional" if optional else "open"
            return {"key": key, "label": label, "state": state, "detail": detail, "href": href}

        workers = beats["beat"]["ok"] and beats["worker"]["ok"] and beats["control_worker"]["ok"]
        online = readiness.online_runners().count()
        steps = [
            step(
                "admin",
                "Administrator angelegt",
                roles.administrators_exist(),
                "Mindestens ein aktives Administratorkonto ist vorhanden."
                if roles.administrators_exist()
                else "Auf dem Server `make superuser` ausführen.",
            ),
            step("database", "Datenbank erreichbar", True, "PostgreSQL antwortet."),
            step(
                "broker",
                "Warteschlange erreichbar",
                broker["reachable"],
                "Redis antwortet." if broker["reachable"] else "Redis ist nicht erreichbar.",
                "/control/system/",
            ),
            step(
                "jobs",
                "Hintergrunddienste aktiv",
                workers,
                "Zeitgeber und beide Worker melden sich."
                if workers
                else "Mindestens ein Dienst meldet sich nicht.",
                "/control/system/",
            ),
            step(
                "source",
                "Datenquelle erreichbar",
                jobs["current"]["last_success_at"] is not None,
                "Mindestens ein Abruf war erfolgreich."
                if jobs["current"]["last_success_at"]
                else "Noch kein erfolgreicher Abruf.",
                "/control/sources/",
            ),
            step(
                "fresh",
                "Daten aktuell",
                jobs["current"]["state"] == "ok",
                "Der Sammelabruf läuft planmäßig."
                if jobs["current"]["state"] == "ok"
                else "Der letzte Abruf ist überfällig oder fehlgeschlagen.",
                "/control/sources/",
            ),
            step(
                "runner",
                "Runner verbunden",
                online > 0,
                f"{online} Runner verbunden." if online else "Kein Runner verbunden.",
                "/control/system/",
            ),
            step(
                "video",
                "Lokaler Videotest bestanden",
                test is not None,
                "Eine Testaufnahme wurde empfangen und geprüft."
                if test
                else "In einem Profil „Lokalen Test starten“ wählen und auslaufen lassen.",
                "/control/profiles/",
            ),
            step(
                "youtube_access",
                "Google-Zugang hinterlegt",
                not missing,
                "Die Serverkonfiguration ist vollständig."
                if not missing
                else f"Nur für YouTube nötig. Auf dem Server fehlt: {', '.join(missing)}.",
                "/control/youtube/",
                optional=True,
            ),
            step(
                "youtube",
                "YouTube-Kanal autorisiert",
                connected,
                authorization,
                "/control/youtube/",
                optional=True,
            ),
            step(
                "youtube_live",
                "Livestreams von YouTube freigeschaltet",
                live == "available",
                LIVE_TEXT[live],
                "/control/youtube/",
                optional=True,
            ),
        ]
        complete = all(item["state"] in ("done", "optional") for item in steps)
        return Response(s.SetupSerializer({"complete": complete, "steps": steps}).data)


class AuditView(ControlView):
    read_permission = roles.AUDIT

    @extend_schema(
        operation_id="control_audit",
        summary="Auditprotokoll, neueste zuerst",
        parameters=[OpenApiParameter("before", int, description="Kennung der letzten Zeile")],
        responses=s.AuditListSerializer,
    )
    def get(self, request):
        rows = AuditEvent.objects.order_by("-id")
        if before := request.query_params.get("before"):
            if not before.isdecimal():
                raise ValidationError({"before": ["Zahl erwartet."]})
            rows = rows.filter(pk__lt=int(before))
        rows = list(rows[:51])
        data = {"results": rows[:50], "next_before": rows[49].pk if len(rows) > 50 else None}
        return Response(s.AuditListSerializer(data).data)
