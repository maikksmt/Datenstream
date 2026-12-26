from django.db import models
from django.db.models import Q


class DataSource(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=200)
    # Nur Auskunft. Abgerufen wird ausschließlich die Adresse aus der Serverkonfiguration.
    base_url = models.URLField("Basis-URL", blank=True)
    documentation_url = models.URLField("Dokumentation", blank=True)
    license_name = models.CharField("Lizenz", max_length=100, blank=True)
    license_url = models.URLField("Lizenz-URL", blank=True)
    attribution = models.CharField("Quellenangabe", max_length=300, blank=True)
    enabled = models.BooleanField("Importe aktiv", default=True)
    is_demo = models.BooleanField("Demo-Quelle", default=False, editable=False)

    class Meta:
        verbose_name = "Datenquelle"
        verbose_name_plural = "Datenquellen"
        ordering = ["slug"]
        permissions = [("operate_source", "Datenquellen anhalten und Importe auslösen")]

    def __str__(self):
        return self.name


class ImportRun(models.Model):
    class Job(models.TextChoices):
        CATALOG = "catalog", "Stationskatalog"
        CURRENT = "current", "Aktuelle Werte"
        HISTORY = "history", "Historienabgleich"

    class Status(models.TextChoices):
        RUNNING = "running", "läuft"
        SUCCEEDED = "succeeded", "erfolgreich"
        PARTIAL = "partial", "teilweise erfolgreich"
        FAILED = "failed", "fehlgeschlagen"
        INTERRUPTED = "interrupted", "unterbrochen"

    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="runs")
    job = models.CharField("Job", max_length=20, choices=Job)
    status = models.CharField("Status", max_length=20, choices=Status, default=Status.RUNNING)
    started_at = models.DateTimeField("Beginn")
    finished_at = models.DateTimeField("Ende", null=True, blank=True)
    window_start = models.DateTimeField("Zeitraum von", null=True, blank=True)
    window_end = models.DateTimeField("Zeitraum bis", null=True, blank=True)
    counts = models.JSONField("Zähler", default=dict, blank=True)
    error_count = models.PositiveIntegerField("Fehleranzahl", default=0)
    errors = models.JSONField("Fehler (begrenzt)", default=list, blank=True)

    class Meta:
        verbose_name = "Importlauf"
        verbose_name_plural = "Importläufe"
        ordering = ["-started_at", "-id"]
        indexes = [
            models.Index(fields=["source", "job", "-started_at"]),
            models.Index(fields=["source", "job", "status", "-finished_at"]),
        ]

    def __str__(self):
        return f"{self.get_job_display()} {self.started_at:%Y-%m-%d %H:%M} UTC"


class JobLock(models.Model):
    """Zeitlich begrenzte Sperre mit Eigentümerkennung; überlebt Cacheverlust."""

    name = models.CharField(max_length=100, primary_key=True)
    owner = models.UUIDField()
    acquired_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = "Jobsperre"
        verbose_name_plural = "Jobsperren"

    def __str__(self):
        return self.name


class SourceThrottle(models.Model):
    """Globales Abrufbudget je Quelle, gemeinsam für alle Prozesse."""

    source = models.OneToOneField(DataSource, on_delete=models.CASCADE, related_name="throttle")
    next_request_at = models.DateTimeField(null=True, blank=True)
    paused_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Abrufbudget"
        verbose_name_plural = "Abrufbudgets"

    def __str__(self):
        return f"Budget {self.source_id}"


class HttpValidator(models.Model):
    """ETag/Last-Modified der zuletzt vollständig verarbeiteten Antwort."""

    source = models.ForeignKey(DataSource, on_delete=models.CASCADE, related_name="validators")
    resource = models.CharField(max_length=50)
    etag = models.CharField(max_length=200, blank=True)
    last_modified = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = "HTTP-Validator"
        verbose_name_plural = "HTTP-Validatoren"
        constraints = [
            models.UniqueConstraint(fields=["source", "resource"], name="uniq_validator"),
            models.CheckConstraint(
                condition=~Q(etag="") | ~Q(last_modified=""), name="validator_not_empty"
            ),
        ]

    def __str__(self):
        return self.resource


class Heartbeat(models.Model):
    """Letzter Takt der Jobausführung (Beat, Broker und Worker gemeinsam)."""

    name = models.CharField(max_length=50, primary_key=True)
    beat_at = models.DateTimeField()

    class Meta:
        verbose_name = "Herzschlag"
        verbose_name_plural = "Herzschläge"

    def __str__(self):
        return self.name
