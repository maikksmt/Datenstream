from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.streams import config as schema
from apps.streams.models import (
    ConfigurationRevision,
    ProfileGrant,
    StreamProfile,
    StreamRun,
    StreamSchedule,
)
from apps.streams.services import (
    broadcasting,
    configuration,
    control,
    readiness,
    runners,
    schedules,
    stage,
)

from .. import roles
from ..services import audit, presentation
from . import serializers as s
from .base import ControlView, ProfileView, Refused


def _summary(profile, user):
    return s.ProfileSummarySerializer(presentation.summary(profile, user)).data


class ProfileListView(ControlView):
    write_permission = roles.CONFIGURE
    audit_action = "profil_anlegen"

    @extend_schema(
        operation_id="control_profiles",
        summary="Streamprofile",
        parameters=[OpenApiParameter("archived", bool)],
        responses=s.ProfileListSerializer,
    )
    def get(self, request):
        archived = request.query_params.get("archived") == "true"
        rows = StreamProfile.objects.filter(archived_at__isnull=not archived).select_related(
            "target__youtube"
        )
        return Response({"results": [_summary(row, request.user) for row in rows]})

    @extend_schema(
        operation_id="control_profile_create",
        summary="Profil anlegen",
        request=s.ProfileCreateSerializer,
        responses={201: s.ProfileSummarySerializer},
    )
    def post(self, request):
        profile = configuration.create_profile(
            **self.data(s.ProfileCreateSerializer), user=request.user
        )
        audit.log(self.audit_action, request=request, target=profile)
        return Response(_summary(profile, request.user), status=201)


class ProfileImportView(ControlView):
    write_permission = roles.CONFIGURE
    audit_action = "profil_importieren"

    @extend_schema(
        operation_id="control_profile_import",
        summary="Exportiertes Profil als neues Profil anlegen",
        request=s.ProfileExportSerializer,
        responses={201: s.ProfileSummarySerializer},
    )
    def post(self, request):
        data = self.data(s.ProfileExportSerializer)
        data.pop("format")
        s.NewProfileSerializer(data=data).is_valid(raise_exception=True)
        profile = configuration.create_profile(**data, user=request.user)
        audit.log(self.audit_action, request=request, target=profile)
        return Response(_summary(profile, request.user), status=201)


class ProfileDetailView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "profil_ändern"

    @extend_schema(
        operation_id="control_profile", summary="Ein Profil", responses=s.ProfileSummarySerializer
    )
    def get(self, request, profile_id):
        return Response(_summary(self.profile(), request.user))

    @extend_schema(
        operation_id="control_profile_update",
        summary="Stammdaten ändern",
        request=s.ProfileUpdateSerializer,
        responses=s.ProfileSummarySerializer,
    )
    def patch(self, request, profile_id):
        self.profile()
        data = self.data(s.ProfileUpdateSerializer)
        if "restricted" in data and roles.role_of(request.user) != "Administrator":
            raise PermissionDenied(
                "Nur Administratoren können ein Profil einschränken oder freigeben."
            )
        with transaction.atomic():
            profile = control.lock_profile(profile_id)
            run = configuration.active_run(profile)
            if "target" in data and data["target"] != profile.target:
                self.profile(roles.BROADCAST)
                configuration.withdraw_approvals(profile, "Das Ziel wurde geändert.")
                if run and run.kind == StreamRun.Kind.BROADCAST:
                    raise Refused("Das Ziel lässt sich während einer Sendung nicht ändern.")
            if data.get("enabled") is False and run:
                raise Refused("Bitte zuerst die laufende Sitzung stoppen.")
            changes = {
                key: {"alt": str(getattr(profile, key)), "neu": str(value)}
                for key, value in data.items()
                if getattr(profile, key) != value
            }
            for key, value in data.items():
                setattr(profile, key, value)
            profile.save()
        audit.log(self.audit_action, request=request, target=profile, changes=changes)
        return Response(_summary(profile, request.user))


class ProfileDuplicateView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "profil_duplizieren"

    @extend_schema(
        operation_id="control_profile_duplicate",
        summary="Profil mit eigener Konfiguration kopieren (ohne Zeitpläne und Freigaben)",
        request=s.NewProfileSerializer,
        responses={201: s.ProfileSummarySerializer},
    )
    def post(self, request, profile_id):
        source = self.profile()
        copy = configuration.create_profile(
            **self.data(s.NewProfileSerializer),
            module=source.module,
            description=source.description,
            target=source.target,
            restricted=source.restricted,
            overrides=configuration.overrides(source),
            user=request.user,
        )
        if copy.restricted:
            ProfileGrant.objects.create(
                profile=copy, user=request.user, configure=True, operate=True, broadcast=False
            )
        audit.log(self.audit_action, request=request, target=copy, detail=f"aus {source.name}")
        return Response(_summary(copy, request.user), status=201)


class ProfileArchiveView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "profil_archivieren"

    @extend_schema(
        operation_id="control_profile_archive",
        summary="Archivieren oder zurückholen; Sitzungen und Versionen bleiben erhalten",
        request=s.ArchiveSerializer,
        responses=s.ProfileSummarySerializer,
    )
    def post(self, request, profile_id):
        self.profile()
        archived = self.data(s.ArchiveSerializer)["archived"]
        with transaction.atomic():
            profile = control.lock_profile(profile_id)
            if archived and configuration.active_run(profile):
                raise Refused("Bitte zuerst die laufende Sitzung stoppen.")
            profile.archived_at = timezone.now() if archived else None
            profile.save(update_fields=["archived_at", "updated_at"])
            if archived:
                profile.schedules.update(enabled=False, approved_at=None, approved_by=None)
        audit.log(
            self.audit_action,
            request=request,
            target=profile,
            detail="archiviert" if archived else "zurückgeholt",
        )
        return Response(_summary(profile, request.user))


class ProfileGrantsView(ProfileView):
    """Freigaben je Benutzer; nur für Administratoren."""

    write_permission = roles.CONFIGURE
    audit_action = "profil_freigaben"

    def _administrators_only(self):
        if roles.role_of(self.request.user) != "Administrator":
            raise PermissionDenied("Nur Administratoren verwalten Freigaben.")

    def _response(self, profile):
        rows = ProfileGrant.objects.filter(profile=profile).select_related("user")
        return Response(
            {
                "grants": [
                    {
                        "username": row.user.get_username(),
                        "configure": row.configure,
                        "operate": row.operate,
                        "broadcast": row.broadcast,
                    }
                    for row in rows
                ]
            }
        )

    @extend_schema(
        operation_id="control_profile_grants",
        summary="Freigaben",
        responses=s.GrantListSerializer,
    )
    def get(self, request, profile_id):
        self._administrators_only()
        return self._response(self.profile())

    @extend_schema(
        operation_id="control_profile_grants_replace",
        summary="Freigaben ersetzen",
        request=s.GrantListSerializer,
        responses=s.GrantListSerializer,
    )
    def put(self, request, profile_id):
        self._administrators_only()
        profile = self.profile()
        grants = {row["username"]: row for row in self.data(s.GrantListSerializer)["grants"]}
        model = get_user_model()
        users = {
            user.get_username(): user
            for user in model.objects.filter(**{f"{model.USERNAME_FIELD}__in": list(grants)})
        }
        if missing := sorted(set(grants) - set(users)):
            raise ValidationError({"grants": [f"Unbekannte Benutzer: {', '.join(missing)}"]})
        with transaction.atomic():
            ProfileGrant.objects.filter(profile=profile).delete()
            ProfileGrant.objects.bulk_create(
                ProfileGrant(
                    profile=profile,
                    user=users[name],
                    configure=row["configure"],
                    operate=row["operate"],
                    broadcast=row["broadcast"],
                )
                for name, row in grants.items()
            )
        audit.log(self.audit_action, request=request, target=profile, changes={"grants": [*grants]})
        return self._response(profile)


def _configuration(profile) -> dict:
    module = configuration.module_of(profile)
    base = configuration.defaults()[1]
    wanted = configuration.effective(profile)
    run = configuration.active_run(profile)
    return {
        "revision": profile.revision,
        "overrides": configuration.overrides(profile),
        "defaults": schema.effective(module, base, {}),
        "effective": wanted,
        "effects": schema.EFFECTS,
        "pending_effects": configuration.pending_effects(run, wanted) if run else {},
    }


class ProfileConfigurationView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "konfiguration_speichern"

    @extend_schema(
        operation_id="control_profile_configuration",
        summary="Konfiguration",
        responses=s.ConfigurationSerializer,
    )
    def get(self, request, profile_id):
        return Response(s.ConfigurationSerializer(_configuration(self.profile())).data)

    @extend_schema(
        operation_id="control_profile_configuration_save",
        summary="Neue Konfigurationsversion speichern",
        description="Sofort wirksame Gruppen übernimmt eine laufende Sitzung automatisch.",
        request=s.ConfigurationWriteSerializer,
        responses=s.ConfigurationSerializer,
    )
    def put(self, request, profile_id):
        profile = self.profile()
        data = self.data(s.ConfigurationWriteSerializer)
        revision, changes, _ = configuration.save(
            profile,
            data["overrides"],
            user=request.user,
            note=data["note"],
            expected=data["expected_revision"],
        )
        audit.log(
            self.audit_action,
            request=request,
            target=profile,
            detail=f"Version {revision.number}",
            changes=changes,
        )
        profile.refresh_from_db()
        return Response(s.ConfigurationSerializer(_configuration(profile)).data)


class ProfileRevisionsView(ProfileView):
    @extend_schema(
        operation_id="control_profile_revisions",
        summary="Letzte 50 Konfigurationsversionen",
        responses=s.RevisionListSerializer,
    )
    def get(self, request, profile_id):
        rows = list(self.profile().revisions.select_related("created_by")[:51])
        for index, row in enumerate(rows):
            before = rows[index + 1].overrides if index + 1 < len(rows) else {}
            row.changes = schema.changes(before, row.overrides)
        return Response(s.RevisionListSerializer({"results": rows[:50]}).data)


class ProfileRestoreView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "konfiguration_zurücknehmen"

    @extend_schema(
        operation_id="control_profile_restore",
        summary="Ältere Version als neue Version speichern",
        description="Bereits ausgeführte externe Aktionen werden dadurch nicht rückgängig.",
        request=None,
        responses=s.ConfigurationSerializer,
    )
    def post(self, request, profile_id, number):
        profile = self.profile()
        old = ConfigurationRevision.objects.filter(profile=profile, number=number).first()
        if old is None:
            raise Http404
        revision, changes, _ = configuration.save(
            profile, old.overrides, user=request.user, note=f"Zurück zu Version {number}"
        )
        audit.log(
            self.audit_action,
            request=request,
            target=profile,
            detail=f"Version {revision.number} aus {number}",
            changes=changes,
        )
        profile.refresh_from_db()
        return Response(s.ConfigurationSerializer(_configuration(profile)).data)


class ProfileExportView(ProfileView):
    @extend_schema(
        operation_id="control_profile_export",
        summary="Konfiguration ohne Zugangsdaten und Ziel exportieren",
        responses=s.ProfileExportSerializer,
    )
    def get(self, request, profile_id):
        profile = self.profile()
        return Response(
            {
                "format": "datenstream-profile-1",
                "name": profile.name,
                "slug": profile.slug,
                "description": profile.description,
                "module": profile.module,
                "overrides": configuration.overrides(profile),
            }
        )


class DefaultsView(ControlView):
    write_permission = roles.CONFIGURE
    audit_action = "standardwerte_speichern"

    def _data(self):
        number, overrides = configuration.defaults()
        return {
            "revision": number,
            "overrides": overrides,
            "defaults": schema.builtin(None),
            "effective": schema.merge(schema.builtin(None), overrides),
            "effects": {k: v for k, v in schema.EFFECTS.items() if k != "module"},
            "pending_effects": {},
        }

    @extend_schema(
        operation_id="control_defaults",
        summary="Globale Standardwerte",
        responses=s.ConfigurationSerializer,
    )
    def get(self, request):
        return Response(s.ConfigurationSerializer(self._data()).data)

    @extend_schema(
        operation_id="control_defaults_save",
        summary="Globale Standardwerte speichern",
        request=s.ConfigurationWriteSerializer,
        responses=s.ConfigurationSerializer,
    )
    def put(self, request):
        data = self.data(s.ConfigurationWriteSerializer)
        if roles.role_of(request.user) != "Administrator":
            raise PermissionDenied("Nur Administratoren ändern die globalen Standardwerte.")
        revision, changes = configuration.save_defaults(
            data["overrides"],
            user=request.user,
            note=data["note"],
            expected=data["expected_revision"],
        )
        audit.log(
            self.audit_action,
            request=request,
            label="Globale Standardwerte",
            detail=f"Version {revision.number}",
            changes=changes,
        )
        return Response(s.ConfigurationSerializer(self._data()).data)


# --- Vorschau ---------------------------------------------------------------------


class PreviewStateView(ProfileView):
    @extend_schema(
        operation_id="control_preview_state",
        summary="Vorschau: Anzeigeeinstellungen",
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, profile_id):
        profile = self.profile()
        return Response(stage.state(profile, configuration.effective(profile)))


class PreviewDashboardView(ProfileView):
    @extend_schema(
        operation_id="control_preview_dashboard",
        summary="Vorschau: Anzeigestand",
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, profile_id):
        profile = self.profile()
        return Response(stage.snapshot(profile, configuration.effective(profile)))


class PreviewFeaturesView(ProfileView):
    @extend_schema(
        operation_id="control_preview_features",
        summary="Vorschau: Karte zum Anzeigestand",
        parameters=[OpenApiParameter("snapshot", str)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, profile_id):
        profile = self.profile()
        return Response(
            stage.features(
                profile, configuration.effective(profile), request.query_params.get("snapshot")
            )
        )


# --- Steuerung --------------------------------------------------------------------


class OperationView(ProfileView):
    def respond(self, operation, *, label: str):
        run = operation.run
        audit.log(
            self.audit_action,
            request=self.request,
            target=operation.profile,
            detail=label,
            changes={"auftrag": str(operation.pk), "sitzung": str(run.pk) if run else None},
        )
        return Response(s.OperationSerializer(operation).data, status=202)


class StartView(OperationView):
    # Das genauere Recht hängt von der Art ab und wird unten geprüft.
    write_permission = roles.VIEW
    audit_action = "stream_starten"

    @extend_schema(
        operation_id="control_start",
        summary="Sitzung starten (asynchron)",
        description="Externe Sendungen verlangen das Recht zum Senden und eine Bestätigung.",
        request=s.StartSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        data = self.data(s.StartSerializer)
        external = data["kind"] == StreamRun.Kind.BROADCAST
        self.profile(roles.BROADCAST if external else roles.OPERATE)
        if external:
            self.require_confirmation()
        operation = control.start(profile_id, data["kind"], user=request.user, key=data["key"])
        return self.respond(operation, label=StreamRun.Kind(data["kind"]).label)


class StopView(OperationView):
    write_permission = roles.OPERATE
    audit_action = "stream_stoppen"

    @extend_schema(
        operation_id="control_stop",
        summary="Sitzung dauerhaft beenden (asynchron)",
        request=s.ActionSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        self.profile()
        operation = control.stop(
            profile_id, user=request.user, key=self.data(s.ActionSerializer)["key"]
        )
        return self.respond(operation, label="Stop")


class RestartView(OperationView):
    write_permission = roles.OPERATE
    audit_action = "encoder_neustarten"

    @extend_schema(
        operation_id="control_restart",
        summary="Browser und Encoder innerhalb derselben Sitzung neu starten",
        request=s.ActionSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        self.profile()
        operation = control.restart_encoder(
            profile_id, user=request.user, key=self.data(s.ActionSerializer)["key"]
        )
        return self.respond(operation, label="Encoder-Neustart")


class PauseEncoderView(OperationView):
    write_permission = roles.OPERATE
    audit_action = "encoder_anhalten"

    @extend_schema(
        operation_id="control_pause_encoder",
        summary="Encoder anhalten; die externe Sendung bleibt offen",
        request=s.ActionSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        self.profile()
        operation = control.pause_encoder(
            profile_id, user=request.user, key=self.data(s.ActionSerializer)["key"]
        )
        return self.respond(operation, label="Encoder anhalten")


class ContinueEncoderView(OperationView):
    # Setzt die Übertragung nach außen fort und braucht deshalb dasselbe Recht wie ein Start.
    write_permission = roles.BROADCAST
    audit_action = "encoder_fortsetzen"

    @extend_schema(
        operation_id="control_continue_encoder",
        summary="Angehaltenen Encoder innerhalb derselben Sendung fortsetzen",
        request=s.ActionSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        self.profile()
        operation = control.continue_encoder(
            profile_id, user=request.user, key=self.data(s.ActionSerializer)["key"]
        )
        return self.respond(operation, label="Encoder fortsetzen")


class GoLiveView(OperationView):
    write_permission = roles.BROADCAST
    audit_action = "live_schalten"

    @extend_schema(
        operation_id="control_go_live",
        summary="Vorbereitete Sendung live schalten",
        request=s.ActionSerializer,
        responses={202: s.OperationSerializer},
    )
    def post(self, request, profile_id):
        self.profile()
        key = self.data(s.ActionSerializer)["key"]
        self.require_confirmation()
        return self.respond(
            control.go_live(profile_id, user=request.user, key=key), label="Live schalten"
        )


class LiveControlView(ProfileView):
    write_permission = roles.OPERATE
    audit_action = "anzeige_steuern"

    @extend_schema(
        operation_id="control_live",
        summary="Wartungsbild und Rotation; wirkt sofort",
        request=s.LiveControlSerializer,
        responses=s.ProfileSummarySerializer,
    )
    def patch(self, request, profile_id):
        self.profile()
        data = self.data(s.LiveControlSerializer)
        with transaction.atomic():
            profile = control.lock_profile(profile_id)
            for key, value in data.items():
                setattr(profile, key, value)
            profile.save(update_fields=[*data, "updated_at"])
        audit.log(self.audit_action, request=request, target=profile, changes=data)
        return Response(_summary(profile, request.user))


class ReadinessView(ProfileView):
    @extend_schema(
        operation_id="control_readiness",
        summary="Voraussetzungen eines Starts",
        parameters=[OpenApiParameter("kind", str, enum=StreamRun.Kind.values)],
        responses=s.ReadinessSerializer,
    )
    def get(self, request, profile_id):
        kind = request.query_params.get("kind", StreamRun.Kind.LOCAL_TEST)
        if kind not in StreamRun.Kind.values:
            raise ValidationError({"kind": ["Unbekannte Art."]})
        profile = self.profile()
        checks = readiness.checks(profile, kind)
        provider = broadcasting.provider_of(profile) if kind == "broadcast" else None
        data = {
            "kind": kind,
            "plan": provider.plan(profile, configuration.effective(profile)) if provider else None,
            "startable": all(check.ok is True for check in checks if check.blocking),
            "checks": checks,
        }
        return Response(s.ReadinessSerializer(data).data)


class RunListView(ProfileView):
    @extend_schema(
        operation_id="control_runs", summary="Letzte 30 Sitzungen", responses=s.RunListSerializer
    )
    def get(self, request, profile_id):
        rows = self.profile().runs.select_related("requested_by")[:30]
        return Response(s.RunListSerializer({"results": rows}).data)


class RunDetailView(ControlView):
    @extend_schema(
        operation_id="control_run",
        summary="Sitzung mit Protokoll",
        responses=s.RunDetailSerializer,
    )
    def get(self, request, run_id):
        run = StreamRun.objects.select_related("requested_by").filter(pk=run_id).first()
        if run is None:
            raise Http404
        data = s.RunSerializer(run).data
        events = s.EventSerializer(run.events.all()[:200], many=True).data
        return Response(
            {**data, "profile_id": run.profile_id, "config": run.config, "events": events}
        )


class RunImageView(ControlView):
    @extend_schema(
        operation_id="control_run_image",
        summary="Jüngstes Standbild des gesendeten Bildschirms",
        responses={(200, "image/jpeg"): OpenApiTypes.BINARY},
    )
    def get(self, request, run_id):
        found = runners.load_image(run_id)
        if found is None:
            raise Http404
        taken_at, content = found
        response = HttpResponse(content, content_type="image/jpeg")
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Taken-At"] = taken_at.isoformat()
        return response


# --- Zeitpläne --------------------------------------------------------------------


def _schedule(row: StreamSchedule) -> dict:
    row.upcoming = schedules.upcoming(row)
    row.history = row.occurrences.all()[:10]
    return s.ScheduleSerializer(row).data


class ScheduleListView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "zeitplan_anlegen"

    @extend_schema(
        operation_id="control_schedules",
        summary="Zeitpläne eines Profils",
        responses=s.ScheduleListSerializer,
    )
    def get(self, request, profile_id):
        from apps.streams.models import StreamControl

        rows = self.profile().schedules.select_related("approved_by")
        return Response(
            {
                "paused": StreamControl.load().schedules_paused,
                "results": [_schedule(row) for row in rows],
            }
        )

    @extend_schema(
        operation_id="control_schedule_create",
        summary="Zeitplan anlegen (zunächst inaktiv)",
        request=s.ScheduleWriteSerializer,
        responses={201: s.ScheduleSerializer},
    )
    def post(self, request, profile_id):
        profile = self.profile()
        row = StreamSchedule.objects.create(profile=profile, **self.data(s.ScheduleWriteSerializer))
        audit.log(self.audit_action, request=request, target=row, detail=profile.name)
        return Response(_schedule(row), status=201)


class ScheduleDetailView(ProfileView):
    write_permission = roles.CONFIGURE
    audit_action = "zeitplan_ändern"

    def _row(self):
        profile = self.profile()
        row = profile.schedules.filter(pk=self.kwargs["schedule_id"]).first()
        if row is None:
            raise Http404
        return row

    @extend_schema(
        operation_id="control_schedule_update",
        summary="Zeitplan ändern; eine bestehende Freigabe entfällt",
        request=s.ScheduleWriteSerializer,
        responses=s.ScheduleSerializer,
    )
    def put(self, request, profile_id, schedule_id):
        row = self._row()
        for key, value in self.data(s.ScheduleWriteSerializer).items():
            setattr(row, key, value)
        row.enabled, row.approved_by, row.approved_at = False, None, None
        row.save()
        audit.log(self.audit_action, request=request, target=row)
        return Response(_schedule(row))

    @extend_schema(
        operation_id="control_schedule_delete", summary="Zeitplan löschen", responses={204: None}
    )
    def delete(self, request, profile_id, schedule_id):
        row = self._row()
        audit.log("zeitplan_löschen", request=request, target=row)
        row.delete()
        return Response(status=204)


class ScheduleEnableView(ScheduleDetailView):
    write_permission = roles.OPERATE
    audit_action = "zeitplan_freigeben"
    put = delete = None
    http_method_names = ["post", "options"]

    @extend_schema(
        operation_id="control_schedule_enable",
        summary="Zeitplan freigeben oder abschalten",
        description="Freigegebene externe Termine starten ohne weitere Rückfrage.",
        request=s.ScheduleEnableSerializer,
        responses=s.ScheduleSerializer,
    )
    def post(self, request, profile_id, schedule_id):
        row = self._row()
        enabled = self.data(s.ScheduleEnableSerializer)["enabled"]
        if enabled:
            if row.kind == StreamRun.Kind.BROADCAST:
                self.profile(roles.BROADCAST)
                self.require_confirmation()
            if row.profile.archived_at:
                raise Refused("Das Profil ist archiviert.")
        row.enabled = enabled
        row.approved_by = request.user if enabled else None
        row.approved_at = timezone.now() if enabled else None
        row.notice = ""
        row.save(update_fields=["enabled", "approved_by", "approved_at", "notice"])
        audit.log(
            self.audit_action,
            request=request,
            target=row,
            detail="freigegeben" if enabled else "abgeschaltet",
        )
        return Response(_schedule(row))
