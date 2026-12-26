from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

# Die Quelle liefert 30 Tage zurück. Kürzere Fristen ließen Abgleich und Löschung kollidieren.
MIN_RAW_DAYS = 35
MAX_DAYS = 36500


def _days(label: str, default: int, minimum: int):
    return models.PositiveIntegerField(
        label, default=default, validators=[MinValueValidator(minimum), MaxValueValidator(MAX_DAYS)]
    )


class RetentionPolicy(models.Model):
    """Fristen in Tagen. Datenbankinhalte werden erst nach ausdrücklicher Aktivierung gelöscht."""

    FIELDS = (
        "raw_days",
        "hourly_days",
        "daily_days",
        "import_days",
        "technical_days",
        "audit_days",
        "artifact_days",
    )

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    raw_days = _days("Messwerte in Originalauflösung", 90, MIN_RAW_DAYS)
    hourly_days = _days("Stundenwerte", 730, MIN_RAW_DAYS)
    daily_days = _days("Tageswerte", 3650, MIN_RAW_DAYS)
    import_days = _days("Importprotokolle", 90, 7)
    technical_days = _days("Technische Protokolle", 14, 1)
    audit_days = _days("Auditereignisse", 365, 30)
    artifact_days = _days("Testvideos", 7, 1)

    version = models.PositiveIntegerField(default=1)
    active = models.BooleanField("Löschung freigegeben", default=False)
    activated_at = models.DateTimeField("Freigegeben am", null=True, blank=True)
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = "Aufbewahrungsrichtlinie"
        verbose_name_plural = "Aufbewahrungsrichtlinie"
        permissions = [("manage_retention", "Aufbewahrung ändern und Löschung freigeben")]
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="single_retention_policy"),
            models.CheckConstraint(
                condition=Q(raw_days__gte=MIN_RAW_DAYS)
                & Q(hourly_days__gte=models.F("raw_days"))
                & Q(daily_days__gte=models.F("hourly_days")),
                name="retention_order",
            ),
        ]

    def __str__(self):
        return "Aufbewahrungsrichtlinie"

    def clean(self):
        if not self.raw_days <= self.hourly_days <= self.daily_days:
            raise ValidationError(
                "Tageswerte müssen mindestens so lange wie Stundenwerte und diese mindestens "
                "so lange wie Messwerte aufbewahrt werden."
            )

    def values(self) -> dict:
        return {name: getattr(self, name) for name in self.FIELDS}

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(id=1)[0]


class RetentionRun(models.Model):
    class Kind(models.TextChoices):
        DRY_RUN = "dry_run", "Probelauf"
        CONDENSE = "condense", "Verdichtung"
        EXECUTE = "execute", "Verdichtung und Löschung"

    class State(models.TextChoices):
        RUNNING = "running", "läuft"
        SUCCEEDED = "succeeded", "erfolgreich"
        PARTIAL = "partial", "noch nicht vollständig"
        FAILED = "failed", "fehlgeschlagen"

    kind = models.CharField("Art", max_length=10, choices=Kind)
    state = models.CharField("Zustand", max_length=10, choices=State, default=State.RUNNING)
    policy_version = models.PositiveIntegerField("Richtlinienversion")
    policy = models.JSONField("Fristen")
    started_at = models.DateTimeField("Beginn")
    finished_at = models.DateTimeField("Ende", null=True, blank=True)
    report = models.JSONField("Ergebnis", default=dict, blank=True)
    error = models.CharField("Fehler", max_length=300, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = "Aufbewahrungslauf"
        verbose_name_plural = "Aufbewahrungsläufe"
        ordering = ["-started_at", "-id"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.started_at:%Y-%m-%d %H:%M} UTC"
