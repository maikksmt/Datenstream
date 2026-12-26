from django.conf import settings
from django.db import models

from apps.streams.models import StreamingTarget, StreamProfile, StreamRun


class YouTubeConnection(models.Model):
    class Status(models.TextChoices):
        CONNECTED = "connected", "verbunden"
        REAUTH = "reauth_required", "neue Autorisierung nötig"

    class LiveAccess(models.TextChoices):
        UNKNOWN = "unknown", "noch nicht geprüft"
        AVAILABLE = "available", "von YouTube nicht abgewiesen"
        NOT_ENABLED = "not_enabled", "noch nicht freigeschaltet"
        BLOCKED = "blocked", "von YouTube gesperrt"

    target = models.OneToOneField(
        StreamingTarget, on_delete=models.CASCADE, related_name="youtube", primary_key=True
    )
    channel_id = models.CharField("Kanal-ID", max_length=64, unique=True)
    channel_title = models.CharField("Kanal", max_length=150)
    scopes = models.JSONField("Berechtigungen", default=list)
    status = models.CharField(max_length=20, choices=Status, default=Status.CONNECTED)
    status_detail = models.CharField(max_length=300, blank=True)
    # Verschlüsselt; der Schlüssel liegt außerhalb der Datenbank.
    refresh_token = models.TextField(editable=False)
    access_token = models.TextField(blank=True, editable=False)
    access_expires_at = models.DateTimeField(null=True, blank=True)
    writes_enabled = models.BooleanField(
        "Schreibzugriffe freigegeben",
        default=False,
        help_text="Ohne Freigabe legt das System keine Sendungen an und schaltet nichts live.",
    )
    public_enabled = models.BooleanField(
        "Öffentliche Sendungen freigegeben",
        default=False,
        help_text="Ohne Freigabe sind nur private und nicht gelistete Sendungen möglich.",
    )
    connected_at = models.DateTimeField("Verbunden")
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Kanalangaben und Berechtigung werden spätestens alle 30 Tage erneut bestätigt.
    verified_at = models.DateTimeField("Zuletzt bestätigt")
    # Livestreaming schaltet YouTube je Kanal frei, beim ersten Mal mit bis zu 24 h Wartezeit.
    live_access = models.CharField(
        "Livestream-Freischaltung", max_length=12, choices=LiveAccess, default=LiveAccess.UNKNOWN
    )
    live_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "YouTube-Verbindung"
        verbose_name_plural = "YouTube-Verbindungen"
        permissions = [("manage_youtube", "YouTube-Konten verbinden und freigeben")]

    def __str__(self):
        return self.channel_title


class YouTubeStream(models.Model):
    """Wiederverwendbarer Ingest eines Profils auf einem Kanal."""

    connection = models.ForeignKey(
        YouTubeConnection, on_delete=models.CASCADE, related_name="streams"
    )
    profile = models.ForeignKey(StreamProfile, on_delete=models.CASCADE, related_name="+")
    stream_id = models.CharField(max_length=100)
    ingest_url = models.CharField(max_length=300)
    stream_key = models.TextField(editable=False)  # verschlüsselt

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["connection", "profile"], name="uniq_youtube_stream")
        ]

    def __str__(self):
        return self.stream_id


class YouTubeBroadcast(models.Model):
    """Externer Vorgang einer Sitzung; getrennt vom Zustand des lokalen Encoders."""

    class External(models.TextChoices):
        PENDING = "pending", "noch nicht angelegt"
        OPEN = "open", "auf YouTube vorhanden"
        CLOSED = "closed", "auf YouTube beendet"
        UNUSED = "unused", "angelegt, nie gesendet"
        UNKNOWN = "unknown", "Zustand auf YouTube unbekannt"

    run = models.OneToOneField(
        StreamRun, on_delete=models.CASCADE, related_name="youtube", primary_key=True
    )
    connection = models.ForeignKey(
        YouTubeConnection, on_delete=models.SET_NULL, null=True, related_name="broadcasts"
    )
    # Vom Betreiber ausgewählte, bereits vorhandene Sendung statt einer neuen.
    adopted = models.BooleanField(default=False)
    broadcast_id = models.CharField(max_length=64, blank=True)
    stream_id = models.CharField(max_length=100, blank=True)
    bound = models.BooleanField(default=False)

    external = models.CharField(max_length=10, choices=External, default=External.PENDING)
    # Wörtliche Zustände der API
    life_cycle = models.CharField(max_length=20, blank=True)
    privacy = models.CharField(max_length=20, blank=True)
    stream_status = models.CharField(max_length=20, blank=True)
    health = models.CharField(max_length=20, blank=True)
    health_issues = models.JSONField(default=list, blank=True)
    viewers = models.PositiveIntegerField(null=True, blank=True)
    viewers_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)

    go_live = models.BooleanField("Live-Schaltung gewünscht", default=False)
    # Eindeutige Sekunde: findet nach einem Zeitüberlauf die womöglich doch angelegte Sendung.
    scheduled_start = models.DateTimeField()
    insert_started_at = models.DateTimeField(null=True, blank=True)
    requested_transition = models.CharField(max_length=10, blank=True)
    transition_at = models.DateTimeField(null=True, blank=True)
    # Erster Versuch, die Sendung zu beenden; begrenzt das Warten auf die Bestätigung.
    conclude_started_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "YouTube-Sendung"
        verbose_name_plural = "YouTube-Sendungen"
        constraints = [
            models.UniqueConstraint(
                fields=["broadcast_id"],
                condition=models.Q(external="open") & ~models.Q(broadcast_id=""),
                name="one_run_per_open_broadcast",
            )
        ]

    def __str__(self):
        return self.broadcast_id or "neue Sendung"


class YouTubeAssignment(models.Model):
    """Vorhandene Sendung, die der nächste Start verwendet. Wird dabei verbraucht."""

    profile = models.OneToOneField(StreamProfile, on_delete=models.CASCADE, related_name="+")
    connection = models.ForeignKey(YouTubeConnection, on_delete=models.CASCADE, related_name="+")
    broadcast_id = models.CharField(max_length=64)
    title = models.CharField(max_length=150)
    # Bei der Auswahl angezeigte Sichtbarkeit; eine spätere Änderung verhindert den Start.
    privacy = models.CharField(max_length=20, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "broadcast_id"], name="uniq_youtube_assignment"
            )
        ]

    def __str__(self):
        return self.title


class QuotaUsage(models.Model):
    """Lokal gezählte Schätzung je Tag (Pacific Time), kein garantiertes Restkontingent."""

    day = models.DateField(primary_key=True)
    units = models.PositiveIntegerField(default=0)
    calls = models.PositiveIntegerField(default=0)
    exhausted_at = models.DateTimeField("Von Google abgewiesen", null=True, blank=True)

    def __str__(self):
        return f"{self.day}: {self.units}"
