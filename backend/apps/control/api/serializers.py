"""Verträge der geschützten API. Geheimnisse haben hier keine Felder."""

from rest_framework import serializers

from apps.core.fields import UtcDateTimeField
from apps.core.serializers import DATA_MODES
from apps.operations.models import BackupRun
from apps.retention.models import RetentionRun
from apps.streams import config
from apps.streams.models import StreamingTarget, StreamOperation, StreamProfile, StreamRun

S = serializers


class CheckSerializer(S.Serializer):
    key = S.CharField()
    label = S.CharField()
    ok = S.BooleanField(allow_null=True)
    detail = S.CharField()
    blocking = S.BooleanField()


# --- Sitzung ----------------------------------------------------------------------


class UserSerializer(S.Serializer):
    username = S.CharField()
    role = S.CharField()
    is_staff = S.BooleanField()
    permissions = S.ListField(child=S.CharField())


class SessionSerializer(S.Serializer):
    csrf_token = S.CharField()
    csrf_header = S.CharField()
    data_mode = S.ChoiceField(DATA_MODES)
    version = S.CharField()
    user = UserSerializer(allow_null=True)
    confirmed_until = UtcDateTimeField(allow_null=True)


class LoginSerializer(S.Serializer):
    username = S.CharField(max_length=150)
    password = S.CharField(max_length=500, trim_whitespace=False)


class ConfirmSerializer(S.Serializer):
    password = S.CharField(max_length=500, trim_whitespace=False)


# --- Streams ----------------------------------------------------------------------


class TargetSerializer(S.Serializer):
    id = S.IntegerField()
    kind = S.ChoiceField(StreamingTarget.Kind.choices)
    name = S.CharField()


class OperationSerializer(S.Serializer):
    id = S.UUIDField()
    kind = S.CharField()
    state = S.ChoiceField(StreamOperation.State.choices)
    detail = S.CharField(allow_blank=True)
    run_id = S.UUIDField(allow_null=True)
    created_at = UtcDateTimeField()
    finished_at = UtcDateTimeField(allow_null=True)


class HealthIssueSerializer(S.Serializer):
    severity = S.CharField()
    reason = S.CharField()


class YouTubeStateSerializer(S.Serializer):
    test_provider = S.BooleanField()
    channel = S.CharField(allow_null=True)
    broadcast_id = S.CharField(allow_null=True)
    watch_url = S.CharField(allow_null=True)
    studio_url = S.CharField(allow_null=True)
    adopted = S.BooleanField()
    external = S.ChoiceField(["pending", "open", "closed", "unused", "unknown"])
    life_cycle = S.CharField(allow_null=True)
    privacy = S.CharField(allow_null=True)
    stream_status = S.CharField(allow_null=True)
    health = S.CharField(allow_null=True)
    health_issues = HealthIssueSerializer(many=True)
    viewers = S.IntegerField(allow_null=True)
    viewers_at = UtcDateTimeField(allow_null=True)
    checked_at = UtcDateTimeField(allow_null=True)
    go_live_requested = S.BooleanField()
    error = S.CharField(allow_null=True)


class RunSerializer(S.Serializer):
    id = S.UUIDField()
    kind = S.ChoiceField(StreamRun.Kind.choices)
    state = S.ChoiceField(StreamRun.State.choices)
    state_label = S.CharField(source="get_state_display")
    active = S.BooleanField()
    trigger = S.CharField()
    requested_by = S.CharField(allow_null=True, source="requested_by.username", default=None)
    start_revision = S.IntegerField()
    applied_revision = S.IntegerField()
    defaults_revision = S.IntegerField()
    runner = S.CharField(allow_null=True, source="runner_id")
    encoder_restarts = S.IntegerField()
    encoder_paused = S.BooleanField()
    resumes = S.IntegerField()
    replacement = S.IntegerField(help_text="0 oder laufende Nummer der Ersatzübertragung")
    replace_at = UtcDateTimeField(allow_null=True)
    live_at = UtcDateTimeField(allow_null=True)
    created_at = UtcDateTimeField()
    started_at = UtcDateTimeField(allow_null=True)
    ended_at = UtcDateTimeField(allow_null=True)
    ends_at = UtcDateTimeField(allow_null=True)
    end_reason = S.CharField(allow_blank=True)
    error = S.CharField(allow_blank=True)
    metrics = S.DictField(child=S.FloatField(allow_null=True))
    probe = S.DictField(allow_null=True)
    youtube = S.SerializerMethodField()

    def get_youtube(self, run) -> YouTubeStateSerializer(allow_null=True):
        from apps.streams.services import broadcasting

        provider = broadcasting.provider_for("youtube")
        state = provider.state(run) if run.kind == StreamRun.Kind.BROADCAST else None
        return YouTubeStateSerializer(state).data if state else None


class EventSerializer(S.Serializer):
    at = UtcDateTimeField()
    level = S.ChoiceField(["info", "warning", "error"])
    source = S.CharField()
    message = S.CharField()


class RunDetailSerializer(RunSerializer):
    profile_id = S.UUIDField()
    config = S.DictField()
    events = EventSerializer(many=True)


class DataFreshnessSerializer(S.Serializer):
    stations = S.IntegerField()
    fresh = S.IntegerField()
    newest_measured_at = UtcDateTimeField(allow_null=True)
    age_seconds = S.IntegerField(allow_null=True)
    last_import_at = UtcDateTimeField(allow_null=True)


class AllowedSerializer(S.Serializer):
    configure = S.BooleanField()
    operate = S.BooleanField()
    broadcast = S.BooleanField()


class ProfileSummarySerializer(S.Serializer):
    id = S.UUIDField()
    slug = S.CharField()
    name = S.CharField()
    description = S.CharField(allow_blank=True)
    module = S.CharField()
    module_title = S.CharField()
    component = S.CharField()
    source = S.CharField(allow_null=True)
    title = S.CharField(help_text="Titel in der Videoansicht")
    target = TargetSerializer(allow_null=True)
    enabled = S.BooleanField()
    archived = S.BooleanField()
    restricted = S.BooleanField()
    desired_state = S.ChoiceField(StreamProfile.Desired.choices)
    status = S.ChoiceField(
        [
            "configured",
            "ready",
            "paused",
            "unconfirmed",
            "queued",
            "preparing",
            "starting",
            "local_test",
            "encoding",
            "preview",
            "live",
            "stopping",
            "failed",
            "authorization_required",
            "disabled",
        ],
        help_text="Zusammenfassung; live nur mit bestätigtem Livezustand der Plattform",
    )
    status_label = S.CharField()
    maintenance = S.BooleanField()
    rotation_paused = S.BooleanField()
    revision = S.IntegerField()
    data = DataFreshnessSerializer()
    run = RunSerializer(allow_null=True, help_text="Aktive Sitzung")
    last_run = RunSerializer(allow_null=True, help_text="Letzte beendete Sitzung")
    pending_operation = OperationSerializer(allow_null=True)
    pending_effects = S.DictField(
        child=S.ChoiceField(config.EFFECT_LABELS),
        help_text="Gespeicherte Änderungen, die in der laufenden Sitzung noch nicht wirken",
    )
    next_start_at = UtcDateTimeField(allow_null=True)
    allowed = AllowedSerializer()


class ProfileListSerializer(S.Serializer):
    results = ProfileSummarySerializer(many=True)


class NewProfileSerializer(S.Serializer):
    name = S.CharField(max_length=100)
    slug = S.SlugField(max_length=50)

    def validate_slug(self, value):
        if StreamProfile.objects.filter(slug=value).exists():
            raise S.ValidationError("Diese Kennung wird bereits verwendet.")
        return value


class ProfileCreateSerializer(NewProfileSerializer):
    module = S.CharField(max_length=50)
    description = S.CharField(max_length=300, allow_blank=True, default="")
    restricted = S.BooleanField(default=False)


class ProfileUpdateSerializer(S.Serializer):
    name = S.CharField(max_length=100, required=False)
    description = S.CharField(max_length=300, allow_blank=True, required=False)
    enabled = S.BooleanField(required=False)
    restricted = S.BooleanField(required=False)
    target_id = S.PrimaryKeyRelatedField(
        queryset=StreamingTarget.objects.filter(active=True),
        allow_null=True,
        required=False,
        source="target",
    )


class ArchiveSerializer(S.Serializer):
    archived = S.BooleanField()


class GrantSerializer(S.Serializer):
    username = S.CharField(max_length=150)
    configure = S.BooleanField(default=False)
    operate = S.BooleanField(default=False)
    broadcast = S.BooleanField(default=False)


class GrantListSerializer(S.Serializer):
    grants = GrantSerializer(many=True, max_length=100)


class ConfigurationSerializer(S.Serializer):
    revision = S.IntegerField()
    overrides = S.DictField()
    defaults = S.DictField(help_text="wirksame Werte ohne Abweichungen des Profils")
    effective = S.DictField()
    effects = S.DictField(child=S.ChoiceField(config.EFFECT_LABELS))
    pending_effects = S.DictField(child=S.ChoiceField(config.EFFECT_LABELS))


class ConfigurationWriteSerializer(S.Serializer):
    expected_revision = S.IntegerField(min_value=0)
    overrides = S.DictField()
    note = S.CharField(max_length=200, allow_blank=True, default="")


class RevisionSerializer(S.Serializer):
    number = S.IntegerField()
    note = S.CharField(allow_blank=True)
    created_at = UtcDateTimeField()
    created_by = S.CharField(allow_null=True, source="created_by.username", default=None)
    changes = S.DictField()


class RevisionListSerializer(S.Serializer):
    results = RevisionSerializer(many=True)


class ProfileExportSerializer(S.Serializer):
    format = S.ChoiceField(["datenstream-profile-1"])
    name = S.CharField(max_length=100)
    slug = S.SlugField(max_length=50)
    description = S.CharField(max_length=300, allow_blank=True, default="")
    module = S.CharField(max_length=50)
    overrides = S.DictField()


class ActionSerializer(S.Serializer):
    key = S.RegexField(
        r"^[0-9a-zA-Z-]{8,64}$",
        help_text="Vom Client je Absicht erzeugt. Wiederholungen wirken nicht erneut.",
    )


class StartSerializer(ActionSerializer):
    kind = S.ChoiceField(StreamRun.Kind.choices)


class LiveControlSerializer(S.Serializer):
    maintenance = S.BooleanField(required=False)
    rotation_paused = S.BooleanField(required=False)


class BroadcastPlanSerializer(S.Serializer):
    channel = S.CharField(allow_null=True)
    test_provider = S.BooleanField()
    existing = S.BooleanField(help_text="verwendet eine bereits vorhandene Sendung")
    title = S.CharField()
    privacy = S.CharField(allow_null=True, help_text="null bedeutet unbekannt")
    goes_live = S.BooleanField(help_text="schaltet ohne weitere Rückfrage live")


class ReadinessSerializer(S.Serializer):
    kind = S.ChoiceField(StreamRun.Kind.choices)
    startable = S.BooleanField()
    plan = BroadcastPlanSerializer(
        allow_null=True, help_text="Was der Start auf der Plattform täte; null bei lokalen Tests"
    )
    checks = CheckSerializer(many=True)


class RunListSerializer(S.Serializer):
    results = RunSerializer(many=True)


class OccurrenceSerializer(S.Serializer):
    starts_at = UtcDateTimeField()
    state = S.CharField()
    detail = S.CharField(allow_blank=True)


class ScheduleWriteSerializer(S.Serializer):
    name = S.CharField(max_length=100)
    kind = S.ChoiceField(StreamRun.Kind.choices)
    date = S.DateField(allow_null=True, default=None)
    weekdays = S.ListField(
        child=S.IntegerField(min_value=0, max_value=6),
        max_length=7,
        default=list,
        help_text="0 = Montag",
    )
    start_time = S.TimeField(help_text="Uhrzeit in Europe/Berlin")
    duration_minutes = S.IntegerField(min_value=1, max_value=7 * 24 * 60)

    def validate_weekdays(self, value):
        return sorted(set(value))

    def validate(self, attrs):
        if bool(attrs["date"]) == bool(attrs["weekdays"]):
            raise S.ValidationError({"date": ["Entweder ein Datum oder Wochentage angeben."]})
        return attrs


class ScheduleSerializer(S.Serializer):
    id = S.UUIDField()
    name = S.CharField()
    kind = S.ChoiceField(StreamRun.Kind.choices)
    date = S.DateField(allow_null=True)
    weekdays = S.ListField(child=S.IntegerField())
    start_time = S.TimeField(format="%H:%M")
    duration_minutes = S.IntegerField()
    enabled = S.BooleanField()
    approved_by = S.CharField(allow_null=True, source="approved_by.username", default=None)
    approved_at = UtcDateTimeField(allow_null=True)
    notice = S.CharField(allow_blank=True)
    upcoming = S.ListField(child=S.DateTimeField())
    history = OccurrenceSerializer(many=True)


class ScheduleListSerializer(S.Serializer):
    paused = S.BooleanField(help_text="Alle Zeitpläne sind angehalten")
    results = ScheduleSerializer(many=True)


class ScheduleEnableSerializer(S.Serializer):
    enabled = S.BooleanField()


class PauseSerializer(S.Serializer):
    paused = S.BooleanField()


class EmergencyStopSerializer(S.Serializer):
    stopped = S.ListField(child=S.CharField())
    schedules_paused = S.BooleanField()


# --- Übersicht und Betrieb --------------------------------------------------------


class WarningSerializer(S.Serializer):
    key = S.CharField()
    text = S.CharField()


class StreamCountsSerializer(S.Serializer):
    configured = S.IntegerField()
    active = S.IntegerField()
    failed = S.IntegerField()
    live = S.IntegerField()


class CapacitySerializer(S.Serializer):
    runners_online = S.IntegerField()
    total = S.IntegerField()
    used = S.IntegerField()
    queued = S.IntegerField()
    limit = S.IntegerField()


class ImportCountsSerializer(S.Serializer):
    total = S.IntegerField()
    failed = S.IntegerField()
    partial = S.IntegerField()
    running = S.IntegerField()


class DataSummarySerializer(S.Serializer):
    system_state = S.ChoiceField(["initial", "building", "ok", "degraded"])
    source_enabled = S.BooleanField()
    stations = S.IntegerField()
    measurement_rows = S.IntegerField(allow_null=True, help_text="Schätzung von PostgreSQL")
    imports_24h = ImportCountsSerializer()
    last_import_at = UtcDateTimeField(allow_null=True)


class OverviewSerializer(S.Serializer):
    generated_at = UtcDateTimeField()
    data_mode = S.ChoiceField(DATA_MODES)
    streams = StreamCountsSerializer()
    capacity = CapacitySerializer()
    data = DataSummarySerializer()
    database_bytes = S.IntegerField()
    schedules_paused = S.BooleanField()
    warnings = WarningSerializer(many=True)
    profiles = ProfileSummarySerializer(many=True)


class HeartbeatSerializer(S.Serializer):
    at = UtcDateTimeField(allow_null=True)
    ok = S.BooleanField()


class HeartbeatsSerializer(S.Serializer):
    beat = HeartbeatSerializer()
    worker = HeartbeatSerializer()
    control_worker = HeartbeatSerializer()


class HostSerializer(S.Serializer):
    uptime_seconds = S.FloatField(allow_null=True)
    cpu_count = S.IntegerField(allow_null=True)
    load_1m = S.FloatField(allow_null=True)
    memory_total = S.IntegerField(allow_null=True)
    memory_available = S.IntegerField(allow_null=True)
    disk_total = S.IntegerField(allow_null=True)
    disk_free = S.IntegerField(allow_null=True)


class ContainerSerializer(S.Serializer):
    cpu_percent = S.FloatField(allow_null=True)
    memory_bytes = S.IntegerField(allow_null=True)
    memory_limit = S.IntegerField(allow_null=True)


class TableSerializer(S.Serializer):
    table_bytes = S.IntegerField()
    index_bytes = S.IntegerField()
    rows_estimate = S.IntegerField(allow_null=True)
    dead_rows = S.IntegerField(allow_null=True)


class DatabaseSerializer(S.Serializer):
    total_bytes = S.IntegerField()
    tables = S.DictField(child=TableSerializer())


class GrowthSerializer(S.Serializer):
    bytes_per_day = S.IntegerField(allow_null=True)
    bytes_in_365_days = S.IntegerField(allow_null=True)
    basis_days = S.FloatField()
    samples = S.IntegerField()
    method = S.CharField()


class BrokerSerializer(S.Serializer):
    reachable = S.BooleanField()
    queued = S.DictField(child=S.IntegerField(), allow_null=True)


class RunnerSerializer(S.Serializer):
    name = S.CharField()
    online = S.BooleanField()
    version = S.CharField()
    capacity = S.IntegerField()
    active_runs = S.IntegerField()
    started_at = UtcDateTimeField()
    heartbeat_at = UtcDateTimeField()
    metrics = S.DictField(child=S.FloatField(allow_null=True))


class BackupRunSerializer(S.Serializer):
    id = S.IntegerField()
    state = S.ChoiceField(BackupRun.State.choices)
    state_label = S.CharField(source="get_state_display")
    requested_at = UtcDateTimeField()
    requested_by = S.CharField(allow_null=True, source="requested_by.username", default=None)
    finished_at = UtcDateTimeField(allow_null=True)
    size_bytes = S.IntegerField(allow_null=True)
    external_at = UtcDateTimeField(allow_null=True)
    verified_at = UtcDateTimeField(allow_null=True)
    verified_from = S.CharField(allow_blank=True)
    error = S.CharField(allow_blank=True)


class BackupsSerializer(S.Serializer):
    enabled = S.BooleanField()
    external = S.BooleanField(help_text="Kopie außerhalb des Servers eingerichtet")
    time = S.CharField()
    verify_days = S.IntegerField()
    runs = BackupRunSerializer(many=True)


class AlertSerializer(S.Serializer):
    key = S.CharField()
    text = S.CharField()
    opened_at = UtcDateTimeField()
    notified_at = UtcDateTimeField(allow_null=True)
    reportable = S.BooleanField(help_text="false: nur Anzeige, keine Meldung")
    delivery_error = S.CharField(allow_blank=True)


class NotifyResultSerializer(S.Serializer):
    at = UtcDateTimeField()
    error = S.CharField(allow_blank=True)


class NotificationsSerializer(S.Serializer):
    channels = S.ListField(child=S.ChoiceField(["ntfy", "email"]))
    heartbeat = S.BooleanField(help_text="Lebenszeichen an eine externe Überwachung")
    heartbeat_at = UtcDateTimeField(allow_null=True, help_text="Zuletzt angenommen")
    last_test = NotifyResultSerializer(allow_null=True)
    alerts = AlertSerializer(many=True)


class SystemSerializer(S.Serializer):
    generated_at = UtcDateTimeField()
    version = S.CharField()
    host = HostSerializer()
    web_container = ContainerSerializer()
    worker_container = ContainerSerializer(allow_null=True)
    worker_sampled_at = UtcDateTimeField(allow_null=True)
    database = DatabaseSerializer()
    growth = GrowthSerializer()
    broker = BrokerSerializer()
    cache_ok = S.BooleanField()
    heartbeats = HeartbeatsSerializer()
    runners = RunnerSerializer(many=True)
    capacity = CapacitySerializer()
    backups = BackupsSerializer()
    notifications = NotificationsSerializer()
    warnings = WarningSerializer(many=True)


class ParallelSerializer(S.Serializer):
    max_parallel = S.IntegerField(min_value=1, max_value=16)


# --- Datenquellen -----------------------------------------------------------------


class ImportJobSerializer(S.Serializer):
    job = S.ChoiceField(["catalog", "current", "history"])
    label = S.CharField()
    state = S.ChoiceField(["ok", "delayed", "failing", "never"])
    running = S.BooleanField()
    interval_seconds = S.IntegerField()
    last_success_at = UtcDateTimeField(allow_null=True)
    next_due_at = UtcDateTimeField(allow_null=True)


class CursorSerializer(S.Serializer):
    expected = S.IntegerField()
    ready = S.IntegerField()
    complete = S.BooleanField()
    oldest_until = UtcDateTimeField(allow_null=True)
    newest_until = UtcDateTimeField(allow_null=True)
    with_error = S.IntegerField()
    unit_conflicts = S.IntegerField()


class BudgetSerializer(S.Serializer):
    requests_per_minute = S.IntegerField()
    max_concurrency = S.IntegerField()
    next_request_at = UtcDateTimeField(allow_null=True)
    paused_until = UtcDateTimeField(allow_null=True)


class GapSerializer(S.Serializer):
    station = S.CharField()
    start = UtcDateTimeField()
    end = UtcDateTimeField()


class DataSourceSerializer(S.Serializer):
    slug = S.CharField()
    name = S.CharField()
    is_demo = S.BooleanField()
    enabled = S.BooleanField()
    importable = S.BooleanField()
    blocked_reason = S.CharField(allow_blank=True)
    documentation_url = S.CharField(allow_blank=True)
    license_name = S.CharField(allow_blank=True)
    fresh = S.IntegerField()
    stale = S.IntegerField()
    unknown = S.IntegerField()
    freshness_rule = S.CharField()
    jobs = ImportJobSerializer(many=True)
    cursor = CursorSerializer()
    budget = BudgetSerializer()
    gaps = GapSerializer(many=True)
    gap_count = S.IntegerField()


class SourceListSerializer(S.Serializer):
    results = DataSourceSerializer(many=True)


class ImportErrorSerializer(S.Serializer):
    subject = S.CharField()
    message = S.CharField()


class ImportRunSerializer(S.Serializer):
    id = S.IntegerField()
    job = S.CharField()
    job_label = S.CharField(source="get_job_display")
    status = S.ChoiceField(["running", "succeeded", "partial", "failed", "interrupted"])
    status_label = S.CharField(source="get_status_display")
    started_at = UtcDateTimeField()
    finished_at = UtcDateTimeField(allow_null=True)
    duration_seconds = S.FloatField(allow_null=True)
    counts = S.DictField(child=S.IntegerField())
    error_count = S.IntegerField()
    errors = ImportErrorSerializer(many=True)


class ImportRunListSerializer(S.Serializer):
    results = ImportRunSerializer(many=True)


class SourceEnableSerializer(S.Serializer):
    enabled = S.BooleanField()


class SyncRequestSerializer(S.Serializer):
    job = S.ChoiceField(["catalog", "current", "history"])


class QueuedSerializer(S.Serializer):
    queued = S.BooleanField()
    detail = S.CharField()


# --- Aufbewahrung -----------------------------------------------------------------


class PolicyValuesSerializer(S.Serializer):
    raw_days = S.IntegerField(min_value=35, max_value=36500)
    hourly_days = S.IntegerField(min_value=35, max_value=36500)
    daily_days = S.IntegerField(min_value=35, max_value=36500)
    import_days = S.IntegerField(min_value=7, max_value=36500)
    technical_days = S.IntegerField(min_value=1, max_value=36500)
    audit_days = S.IntegerField(min_value=30, max_value=36500)
    artifact_days = S.IntegerField(min_value=1, max_value=36500)


class PolicyWriteSerializer(PolicyValuesSerializer):
    expected_version = S.IntegerField()


class RetentionRunSerializer(S.Serializer):
    id = S.IntegerField()
    kind = S.ChoiceField(RetentionRun.Kind.choices)
    kind_label = S.CharField(source="get_kind_display")
    state = S.ChoiceField(RetentionRun.State.choices)
    state_label = S.CharField(source="get_state_display")
    started_at = UtcDateTimeField()
    finished_at = UtcDateTimeField(allow_null=True)
    policy = S.DictField(child=S.IntegerField())
    report = S.DictField()
    error = S.CharField(allow_blank=True)


class CondensedSerializer(S.Serializer):
    days = S.IntegerField()
    oldest = S.DateField(allow_null=True)
    newest = S.DateField(allow_null=True)
    open_days = S.IntegerField()
    failed_days = S.IntegerField()
    deleted_days = S.IntegerField()


class RetentionSerializer(S.Serializer):
    version = S.IntegerField()
    values = PolicyValuesSerializer()
    defaults = PolicyValuesSerializer()
    active = S.BooleanField()
    activated_at = UtcDateTimeField(allow_null=True)
    activated_by = S.CharField(allow_null=True)
    next_run_at = UtcDateTimeField()
    condensed = CondensedSerializer()
    runs = RetentionRunSerializer(many=True)


class DryRunSerializer(S.Serializer):
    values = PolicyValuesSerializer(required=False)


class ActivateSerializer(S.Serializer):
    dry_run_id = S.IntegerField()
    backup_confirmed = S.BooleanField()

    def validate_backup_confirmed(self, value):
        if not value:
            raise S.ValidationError("Bitte bestätigen, dass eine geprüfte Sicherung vorliegt.")
        return value


# --- YouTube ----------------------------------------------------------------------


class ConnectionSerializer(S.Serializer):
    id = S.IntegerField(source="pk")
    channel_title = S.CharField()
    channel_id = S.CharField()
    status = S.ChoiceField(["connected", "reauth_required"])
    status_detail = S.CharField(allow_blank=True)
    writes_enabled = S.BooleanField()
    public_enabled = S.BooleanField()
    live_access = S.ChoiceField(["unknown", "available", "not_enabled", "blocked"])
    live_detail = S.SerializerMethodField()
    live_checked_at = UtcDateTimeField(allow_null=True)
    connected_at = UtcDateTimeField()
    verified_at = UtcDateTimeField()

    def get_live_detail(self, row) -> str:
        from apps.youtube.services.provider import LIVE_TEXT

        return LIVE_TEXT[row.live_access]


class QuotaSerializer(S.Serializer):
    used = S.IntegerField(help_text="lokal gezählte Schätzung")
    limit = S.IntegerField()
    exhausted = S.BooleanField()
    statistics_available = S.BooleanField()
    polling_available = S.BooleanField()
    control_available = S.BooleanField()


class YouTubeSerializer(S.Serializer):
    test_provider = S.BooleanField()
    configured = S.BooleanField()
    missing_settings = S.ListField(child=S.CharField())
    redirect_uri = S.CharField(allow_blank=True)
    scope = S.CharField()
    connections = ConnectionSerializer(many=True)
    quota = QuotaSerializer()


class AuthorizationSerializer(S.Serializer):
    authorization_url = S.CharField()


class WritesSerializer(S.Serializer):
    enabled = S.BooleanField()


class DisconnectSerializer(S.Serializer):
    revoked = S.BooleanField()
    detail = S.CharField()


class UpcomingSerializer(S.Serializer):
    id = S.CharField()
    title = S.CharField()
    scheduled_start = S.CharField(allow_null=True)
    privacy = S.CharField(allow_null=True)
    life_cycle = S.CharField(allow_null=True)
    problem = S.CharField(allow_null=True, help_text="Grund, warum sie nicht wählbar ist")


class UpcomingListSerializer(S.Serializer):
    assigned = S.CharField(allow_null=True, help_text="bereits für den nächsten Start gewählt")
    results = UpcomingSerializer(many=True)


class AssignSerializer(S.Serializer):
    broadcast_id = S.RegexField(r"^[0-9A-Za-z_-]{1,64}$", allow_null=True)


# --- Einrichtung und Audit --------------------------------------------------------


class SetupStepSerializer(S.Serializer):
    key = S.CharField()
    label = S.CharField()
    state = S.ChoiceField(["done", "open", "optional"])
    detail = S.CharField()
    href = S.CharField(allow_blank=True)


class SetupSerializer(S.Serializer):
    complete = S.BooleanField()
    steps = SetupStepSerializer(many=True)


class ChoiceSerializer(S.Serializer):
    value = S.CharField()
    label = S.CharField()


class ModuleSerializer(S.Serializer):
    key = S.CharField()
    title = S.CharField()
    description = S.CharField()
    is_test = S.BooleanField()


class OptionsSerializer(S.Serializer):
    modules = ModuleSerializer(many=True)
    targets = TargetSerializer(many=True)
    waters = S.ListField(child=S.CharField())
    defaults_revision = S.IntegerField()


class StationOptionSerializer(S.Serializer):
    external_id = S.CharField()
    name = S.CharField()
    water = S.CharField(allow_null=True)


class StationOptionsSerializer(S.Serializer):
    results = StationOptionSerializer(many=True)


class AuditEventSerializer(S.Serializer):
    id = S.IntegerField()
    at = UtcDateTimeField()
    username = S.CharField(allow_blank=True)
    action = S.CharField()
    object_label = S.CharField(allow_blank=True)
    result = S.ChoiceField(["ok", "rejected", "failed"])
    result_label = S.CharField(source="get_result_display")
    detail = S.CharField(allow_blank=True)
    changes = S.DictField()


class AuditListSerializer(S.Serializer):
    results = AuditEventSerializer(many=True)
    next_before = S.IntegerField(allow_null=True)
