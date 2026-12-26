from django.conf import settings
from django.db import models
from django.db.models import Q


class BackupRun(models.Model):
    """Eine Sicherung mit getrennt belegten Schritten: Archiv, externe Kopie, Restore-Probe."""

    class State(models.TextChoices):
        REQUESTED = "requested", "angefordert"
        RUNNING = "running", "läuft"
        SUCCEEDED = "succeeded", "erfolgreich"
        FAILED = "failed", "fehlgeschlagen"

    state = models.CharField("Zustand", max_length=10, choices=State, default=State.REQUESTED)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    requested_at = models.DateTimeField("Angefordert", auto_now_add=True)
    started_at = models.DateTimeField("Begonnen", null=True, blank=True)
    finished_at = models.DateTimeField("Beendet", null=True, blank=True)
    file = models.CharField("Datei", max_length=100, blank=True)
    size_bytes = models.BigIntegerField("Größe", null=True, blank=True)
    # Zeilenzahlen im gesicherten Datenbankstand; Maßstab für die Restore-Probe.
    counts = models.JSONField("Umfang", default=dict, blank=True)
    # Nur gesetzt, wenn die Kopie außerhalb des Servers bestätigt ist.
    external_at = models.DateTimeField("Extern gesichert", null=True, blank=True)
    # Nur gesetzt, wenn die Sicherung in eine leere Datenbank eingespielt und verglichen wurde.
    verified_at = models.DateTimeField("Restore geprüft", null=True, blank=True)
    verified_from = models.CharField("Restore aus", max_length=10, blank=True)
    error = models.CharField("Fehler", max_length=300, blank=True)

    class Meta:
        verbose_name = "Sicherung"
        verbose_name_plural = "Sicherungen"
        ordering = ["-requested_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["state"], condition=Q(state="requested"), name="one_requested_backup"
            )
        ]

    def __str__(self):
        return f"Sicherung {self.requested_at:%Y-%m-%d %H:%M} UTC"


class Alert(models.Model):
    """Eine anhaltende Störung. Gemeldet wird sie einmal, dann täglich und beim Ende."""

    key = models.CharField(max_length=100)
    text = models.CharField("Meldung", max_length=300)
    opened_at = models.DateTimeField("Seit")
    # Eine Verschärfung derselben Störung wird sofort neu gemeldet, nicht erst am nächsten Tag.
    level = models.PositiveSmallIntegerField("Stufe", default=1)
    level_since = models.DateTimeField("Stufe seit")
    notified_level = models.PositiveSmallIntegerField(default=0)
    reportable = models.BooleanField("Wird gemeldet", default=True)
    notified_at = models.DateTimeField("Zuletzt gemeldet", null=True, blank=True)
    resolved_at = models.DateTimeField("Behoben", null=True, blank=True)
    # Ausstehende Entwarnung oder gescheiterte Zustellung wird beim nächsten Takt wiederholt.
    closing_sent = models.BooleanField(default=False)
    delivery_error = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "Störung"
        verbose_name_plural = "Störungen"
        ordering = ["-opened_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["key"], condition=Q(resolved_at=None), name="one_open_alert"
            )
        ]

    def __str__(self):
        return self.text
