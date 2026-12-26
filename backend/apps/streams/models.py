import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class StreamingTarget(models.Model):
    """Ziel einer Sendung. Zugangsdaten liegen beim jeweiligen Anbieter, nicht hier."""

    class Kind(models.TextChoices):
        YOUTUBE = "youtube", "YouTube"

    kind = models.CharField("Art", max_length=20, choices=Kind)
    name = models.CharField("Name", max_length=150)
    active = models.BooleanField("Aktiv", default=True)

    class Meta:
        verbose_name = "Streamingziel"
        verbose_name_plural = "Streamingziele"
        ordering = ["name"]

    def __str__(self):
        return self.name


class StreamProfile(models.Model):
    class Desired(models.TextChoices):
        STOPPED = "stopped", "aus"
        RUNNING = "running", "an"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(unique=True)
    name = models.CharField("Name", max_length=100)
    description = models.CharField("Beschreibung", max_length=300, blank=True)
    module = models.CharField("Fachmodul", max_length=50)
    target = models.ForeignKey(
        StreamingTarget,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profiles",
        verbose_name="Ziel",
    )
    enabled = models.BooleanField("Aktiviert", default=True)
    archived_at = models.DateTimeField("Archiviert", null=True, blank=True)
    restricted = models.BooleanField(
        "Nur für freigegebene Benutzer",
        default=False,
        help_text="Operatoren benötigen dann eine eigene Freigabe für dieses Profil.",
    )

    # Sollzustand. Jede Start- oder Stop-Entscheidung erhöht die Generation; verspätete
    # Aufträge mit älterer Generation bleiben wirkungslos.
    desired_state = models.CharField(
        "Sollzustand", max_length=10, choices=Desired, default=Desired.STOPPED
    )
    generation = models.PositiveBigIntegerField(default=0)
    maintenance = models.BooleanField("Wartungsbild", default=False)
    rotation_paused = models.BooleanField("Rotation angehalten", default=False)

    revision = models.PositiveIntegerField("Konfigurationsversion", default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Streamprofil"
        verbose_name_plural = "Streamprofile"
        ordering = ["name", "id"]
        permissions = [
            ("configure_profile", "Streamprofile konfigurieren"),
            ("operate_local", "Lokale Tests starten und Streams stoppen"),
            ("broadcast", "Externe Sendungen starten und live schalten"),
        ]

    def __str__(self):
        return self.name


class ProfileGrant(models.Model):
    """Freigabe je Profil; schränkt ein, erweitert aber keine Rolle."""

    profile = models.ForeignKey(StreamProfile, on_delete=models.CASCADE, related_name="grants")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stream_grants"
    )
    configure = models.BooleanField("Konfigurieren", default=False)
    operate = models.BooleanField("Bedienen", default=False)
    broadcast = models.BooleanField("Extern senden", default=False)

    class Meta:
        verbose_name = "Profilfreigabe"
        verbose_name_plural = "Profilfreigaben"
        constraints = [
            models.UniqueConstraint(fields=["profile", "user"], name="uniq_profile_grant")
        ]

    def __str__(self):
        return f"{self.user} / {self.profile}"


class ConfigurationRevision(models.Model):
    """Unveränderliche Fassung der Abweichungen. Ohne Profil: globale Standardwerte."""

    profile = models.ForeignKey(
        StreamProfile, on_delete=models.CASCADE, related_name="revisions", null=True, blank=True
    )
    number = models.PositiveIntegerField("Version")
    overrides = models.JSONField("Abweichungen", default=dict, blank=True)
    note = models.CharField("Bemerkung", max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = "Konfigurationsversion"
        verbose_name_plural = "Konfigurationsversionen"
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "number"], name="uniq_revision", nulls_distinct=False
            )
        ]

    def __str__(self):
        return f"{self.profile or 'Standardwerte'} v{self.number}"


class StreamControl(models.Model):
    """Einzelne Zeile mit übergreifenden Schaltern."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    schedules_paused = models.BooleanField("Zeitpläne angehalten", default=False)
    max_parallel = models.PositiveSmallIntegerField("Höchstens gleichzeitige Streams", default=2)

    class Meta:
        verbose_name = "Streamsteuerung"
        verbose_name_plural = "Streamsteuerung"
        constraints = [models.CheckConstraint(condition=Q(id=1), name="single_stream_control")]

    def __str__(self):
        return "Streamsteuerung"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(id=1)[0]


class Runner(models.Model):
    name = models.CharField("Name", max_length=60, primary_key=True)
    # Wechselt mit jedem Prozessstart. Nur die jüngste Instanz ist gültig.
    instance = models.UUIDField()
    version = models.CharField(max_length=40, blank=True)
    capacity = models.PositiveSmallIntegerField("Kapazität", default=1)
    started_at = models.DateTimeField("Gestartet")
    heartbeat_at = models.DateTimeField("Letztes Lebenszeichen")
    metrics = models.JSONField("Messwerte", default=dict, blank=True)

    class Meta:
        verbose_name = "Runner"
        verbose_name_plural = "Runner"
        ordering = ["name"]

    def __str__(self):
        return self.name


class StreamRun(models.Model):
    """Eine konkrete Sendesitzung. Beendete Sitzungen werden nie wieder aktiv."""

    class Kind(models.TextChoices):
        LOCAL_TEST = "local_test", "lokaler Test"
        BROADCAST = "broadcast", "externe Sendung"

    class State(models.TextChoices):
        PREPARING = "preparing", "wird vorbereitet"
        QUEUED = "queued", "wartet auf Runner"
        STARTING = "starting", "startet"
        RUNNING = "running", "sendet Video"
        STOPPING = "stopping", "stoppt"
        ENDED = "ended", "beendet"
        FAILED = "failed", "gestört"
        INTERRUPTED = "interrupted", "unterbrochen"

    ACTIVE = (State.PREPARING, State.QUEUED, State.STARTING, State.RUNNING, State.STOPPING)
    LEASED = (State.STARTING, State.RUNNING, State.STOPPING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(StreamProfile, on_delete=models.PROTECT, related_name="runs")
    kind = models.CharField("Art", max_length=20, choices=Kind)
    state = models.CharField("Zustand", max_length=20, choices=State)
    trigger = models.CharField("Auslöser", max_length=20, default="manual")
    generation = models.PositiveBigIntegerField()
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    start_revision = models.PositiveIntegerField("Version beim Start")
    applied_revision = models.PositiveIntegerField("Aktuell verwendete Version")
    defaults_revision = models.PositiveIntegerField("Version der Standardwerte")
    config = models.JSONField("Verwendete Konfiguration")

    runner = models.ForeignKey(
        Runner, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs"
    )
    lease = models.UUIDField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    # Erhöht sich bei gewünschtem Neustart von Browser und Encoder.
    encoder_epoch = models.PositiveIntegerField(default=1)
    observed_epoch = models.PositiveIntegerField(default=0)
    # Angehalten: Die Sitzung und die externe Sendung bleiben bestehen, es fließt kein Video.
    encoder_paused = models.BooleanField("Encoder angehalten", default=False)
    encoder_restarts = models.PositiveIntegerField("Ungeplante Neustarts", default=0)
    resumes = models.PositiveIntegerField("Fortsetzungen", default=0)
    resume_window_at = models.DateTimeField(null=True, blank=True)
    resumes_in_window = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField("Angefordert")
    queued_at = models.DateTimeField("Wartet seit", null=True, blank=True)
    started_at = models.DateTimeField("Video seit", null=True, blank=True)
    live_at = models.DateTimeField("Von der Plattform als live bestätigt", null=True, blank=True)
    ended_at = models.DateTimeField("Beendet", null=True, blank=True)
    stop_requested_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField("Endet spätestens", null=True, blank=True)
    # Ersatzübertragung nach der Wiederanlaufregel; jeder Stop löscht den Vormerk.
    replacement = models.PositiveIntegerField("Ersatzübertragung Nr.", default=0)
    replace_at = models.DateTimeField("Ersatz vorgemerkt für", null=True, blank=True)
    end_reason = models.CharField("Grund", max_length=300, blank=True)
    error = models.CharField("Letzter Fehler", max_length=500, blank=True)
    metrics = models.JSONField("Messwerte", default=dict, blank=True)
    probe = models.JSONField("Prüfung der Testaufnahme", null=True, blank=True)

    class Meta:
        verbose_name = "Sendesitzung"
        verbose_name_plural = "Sendesitzungen"
        ordering = ["-created_at", "-id"]
        constraints = [
            # Zweite Verteidigungslinie gegen Doppelstarts neben der Profilsperre.
            models.UniqueConstraint(
                fields=["profile"],
                condition=Q(state__in=["preparing", "queued", "starting", "running", "stopping"]),
                name="one_active_run_per_profile",
            ),
        ]
        indexes = [
            models.Index(fields=["profile", "-created_at"]),
            models.Index(fields=["state", "created_at"]),
        ]

    def __str__(self):
        return f"{self.profile} {self.created_at:%Y-%m-%d %H:%M} UTC"

    @property
    def active(self) -> bool:
        return self.state in self.ACTIVE


class StreamOperation(models.Model):
    """Steuerauftrag mit eigener Kennung. Derselbe Schlüssel wirkt höchstens einmal."""

    class Kind(models.TextChoices):
        START = "start", "Start"
        STOP = "stop", "Stop"
        RESTART = "restart", "Encoder-Neustart"
        GO_LIVE = "go_live", "Live schalten"
        PAUSE = "pause", "Encoder anhalten"
        CONTINUE = "continue", "Encoder fortsetzen"

    class State(models.TextChoices):
        PENDING = "pending", "in Arbeit"
        SUCCEEDED = "succeeded", "erfolgreich"
        FAILED = "failed", "fehlgeschlagen"
        SUPERSEDED = "superseded", "überholt"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(StreamProfile, on_delete=models.CASCADE, related_name="operations")
    run = models.ForeignKey(
        StreamRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="operations"
    )
    kind = models.CharField("Art", max_length=20, choices=Kind)
    key = models.CharField("Schlüssel", max_length=100)
    state = models.CharField("Zustand", max_length=20, choices=State, default=State.PENDING)
    detail = models.CharField("Ergebnis", max_length=300, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Steuerauftrag"
        verbose_name_plural = "Steueraufträge"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["profile", "key"], name="uniq_operation_key")
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.profile}"


class StreamEvent(models.Model):
    """Bereinigtes technisches Protokoll einer Sitzung."""

    class Level(models.TextChoices):
        INFO = "info", "Hinweis"
        WARNING = "warning", "Warnung"
        ERROR = "error", "Fehler"

    run = models.ForeignKey(StreamRun, on_delete=models.CASCADE, related_name="events")
    at = models.DateTimeField()
    level = models.CharField(max_length=10, choices=Level, default=Level.INFO)
    source = models.CharField("Herkunft", max_length=20)
    message = models.CharField("Meldung", max_length=500)

    class Meta:
        verbose_name = "Sitzungsereignis"
        verbose_name_plural = "Sitzungsereignisse"
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["run", "-at"]), models.Index(fields=["at"])]

    def __str__(self):
        return self.message


class StreamSchedule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(StreamProfile, on_delete=models.CASCADE, related_name="schedules")
    name = models.CharField("Name", max_length=100)
    kind = models.CharField("Art", max_length=20, choices=StreamRun.Kind)
    # Entweder ein einzelnes Datum oder Wochentage (0 = Montag).
    date = models.DateField("Datum", null=True, blank=True)
    weekdays = models.JSONField("Wochentage", default=list, blank=True)
    start_time = models.TimeField("Beginn (Europe/Berlin)")
    duration_minutes = models.PositiveIntegerField("Dauer in Minuten")
    enabled = models.BooleanField("Freigegeben", default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    approved_at = models.DateTimeField("Freigegeben am", null=True, blank=True)
    notice = models.CharField("Hinweis zur Freigabe", max_length=200, blank=True)

    class Meta:
        verbose_name = "Zeitplan"
        verbose_name_plural = "Zeitpläne"
        ordering = ["start_time", "name"]

    def __str__(self):
        return self.name


class ScheduleOccurrence(models.Model):
    """Ein Termin wird genau einmal entschieden und nie nachgeholt."""

    class State(models.TextChoices):
        STARTED = "started", "gestartet"
        SKIPPED = "skipped", "übersprungen"
        MISSED = "missed", "verpasst"

    schedule = models.ForeignKey(
        StreamSchedule, on_delete=models.CASCADE, related_name="occurrences"
    )
    starts_at = models.DateTimeField("Beginn")
    state = models.CharField("Zustand", max_length=10, choices=State)
    detail = models.CharField(max_length=300, blank=True)
    run = models.ForeignKey(StreamRun, on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        verbose_name = "Termin"
        verbose_name_plural = "Termine"
        ordering = ["-starts_at"]
        constraints = [
            models.UniqueConstraint(fields=["schedule", "starts_at"], name="uniq_occurrence")
        ]

    def __str__(self):
        return f"{self.schedule} {self.starts_at:%Y-%m-%d %H:%M} UTC"
