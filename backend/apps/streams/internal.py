"""Interne Schnittstellen für Runner und Anzeigedienst.

Pfade unter /internal/ leitet der öffentliche Proxy nicht weiter. Der Runner weist sich
zusätzlich mit einem gemeinsamen Token aus.
"""

import hmac

from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.exceptions import APIException, ParseError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import ServiceUnavailable

from .models import StreamRun
from .services import runners, stage


class RunnerToken(BasePermission):
    message = "Ungültiges Runner-Token."

    def has_permission(self, request, view):
        expected = settings.STREAMING["RUNNER_TOKEN"]
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        return bool(
            expected
            and scheme == "Bearer"
            and hmac.compare_digest(token.encode(), expected.encode())
        )


class Conflict(APIException):
    status_code = 409
    default_code = "superseded"
    default_detail = "Eine jüngere Instanz dieses Runners ist aktiv."


class EventSerializer(serializers.Serializer):
    level = serializers.ChoiceField(["info", "warning", "error"])
    source = serializers.CharField(max_length=20)
    message = serializers.CharField(max_length=500)


class RunReportSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    lease = serializers.UUIDField()
    phase = serializers.ChoiceField(
        ["starting", "running", "paused", "stopping", "stopped", "failed"]
    )
    epoch = serializers.IntegerField(min_value=0)
    restarts = serializers.IntegerField(min_value=0, max_value=100000)
    error = serializers.CharField(max_length=500, allow_blank=True, default="")
    metrics = serializers.DictField(child=serializers.FloatField(allow_null=True), default=dict)
    probe = serializers.DictField(allow_null=True, default=None)
    events = EventSerializer(many=True, max_length=50, default=list)


class SyncSerializer(serializers.Serializer):
    name = serializers.RegexField(r"^[a-zA-Z0-9_.-]{1,60}$")
    instance = serializers.UUIDField()
    version = serializers.CharField(max_length=40, allow_blank=True)
    started_at = serializers.DateTimeField()
    capacity = serializers.IntegerField(min_value=0, max_value=16)
    accepting = serializers.BooleanField()
    metrics = serializers.DictField(child=serializers.FloatField(allow_null=True), default=dict)
    runs = RunReportSerializer(many=True, max_length=32)


class RunnerView(APIView):
    schema = None
    permission_classes = [RunnerToken]
    throttle_classes = []


class RunnerSyncView(RunnerView):
    def post(self, request):
        serializer = SyncSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(runners.sync(serializer.validated_data))
        except runners.Superseded as exc:
            raise Conflict from exc


def _leased(request, run_id) -> StreamRun:
    lease = serializers.UUIDField().run_validation(request.headers.get("X-Lease", ""))
    run = runners.leased_run(run_id, lease)
    if run is None:
        raise Http404
    return run


class RunnerSpecView(RunnerView):
    def post(self, request, run_id):
        run = _leased(request, run_id)
        try:
            return Response(runners.spec(run), headers={"Cache-Control": "no-store"})
        except ValueError as exc:
            raise ServiceUnavailable(str(exc)) from exc


class RunnerImageView(RunnerView):
    """Verkleinertes Standbild aus dem Encoder für das Control Center."""

    parser_classes = []
    MAX_BYTES = 400_000

    def post(self, request, run_id):
        run = _leased(request, run_id)
        content = request._request.read(self.MAX_BYTES + 1)
        if len(content) > self.MAX_BYTES or not content.startswith(b"\xff\xd8\xff"):
            raise ParseError("JPEG mit höchstens 400 kB erwartet.")
        runners.store_image(run, content)
        return Response(status=204)


class StageView(APIView):
    """Nur Anzeigedaten einer Sitzung: keine Zustände der Steuerung, keine Geheimnisse."""

    schema = None
    throttle_classes = []

    def _run(self, run_id) -> StreamRun:
        run = StreamRun.objects.select_related("profile").filter(pk=run_id).first()
        if run is None or not run.active:
            raise Http404
        return run


class StageStateView(StageView):
    def get(self, request, run_id):
        run = self._run(run_id)
        return Response(stage.state(run.profile, run.config))


class StageSnapshotView(StageView):
    def get(self, request, run_id):
        run = self._run(run_id)
        return Response(stage.snapshot(run.profile, run.config))


class StageFeaturesView(StageView):
    def get(self, request, run_id):
        run = self._run(run_id)
        return Response(
            stage.features(run.profile, run.config, request.query_params.get("snapshot"))
        )
