from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """Protokoll der Betreiberaktionen.

    Nachvollziehbar, aber nicht manipulationssicher: Wer die Datenbank verwaltet, kann
    Einträge ändern.
    """

    class Result(models.TextChoices):
        OK = "ok", "ausgeführt"
        REJECTED = "rejected", "abgelehnt"
        FAILED = "failed", "fehlgeschlagen"

    at = models.DateTimeField("Zeit")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Bleibt nach dem Löschen eines Kontos lesbar.
    username = models.CharField("Benutzer", max_length=150, blank=True)
    action = models.CharField("Aktion", max_length=60)
    object_label = models.CharField("Gegenstand", max_length=200, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    result = models.CharField("Ergebnis", max_length=10, choices=Result, default=Result.OK)
    detail = models.CharField("Einzelheit", max_length=300, blank=True)
    changes = models.JSONField("Änderungen", default=dict, blank=True)
    request_id = models.CharField(max_length=40, blank=True)

    class Meta:
        verbose_name = "Auditereignis"
        verbose_name_plural = "Auditereignisse"
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["-at"])]
        permissions = [
            ("access_control", "Control Center ansehen"),
            ("read_audit", "Auditprotokoll lesen"),
        ]

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M} {self.username} {self.action}"


class LoginAttempt(models.Model):
    """Fehlgeschlagene Anmeldungen als Prüfsummen, ohne Klartext von Name oder Adresse."""

    key = models.CharField(max_length=64)
    at = models.DateTimeField()

    class Meta:
        verbose_name = "Fehlgeschlagene Anmeldung"
        verbose_name_plural = "Fehlgeschlagene Anmeldungen"
        indexes = [models.Index(fields=["key", "at"])]

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M}"


class MetricSample(models.Model):
    """Regelmäßige Betriebsmesswerte. Fehlende Werte stehen als null im Objekt."""

    at = models.DateTimeField()
    # Erste Probe eines Tages; bleibt für die Wachstumsberechnung länger erhalten.
    daily = models.BooleanField(default=False)
    values = models.JSONField()

    class Meta:
        verbose_name = "Betriebsmesswert"
        verbose_name_plural = "Betriebsmesswerte"
        ordering = ["-at"]
        indexes = [models.Index(fields=["-at"])]

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M}"
