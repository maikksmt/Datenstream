import uuid

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MAX_FOCUS = 20


def validate_focus(value):
    if not isinstance(value, list) or len(value) > MAX_FOCUS:
        raise ValidationError(f"Liste mit höchstens {MAX_FOCUS} externen Stations-IDs erwartet.")
    for item in value:
        try:
            uuid.UUID(item)
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValidationError(f"Ungültige externe Stations-ID: {item!r}") from exc
    if len(set(value)) != len(value):
        raise ValidationError("Fokusstationen dürfen nicht doppelt vorkommen.")


class DashboardConfiguration(models.Model):
    slug = models.SlugField(unique=True)
    title = models.CharField("Titel", max_length=100)
    description = models.CharField("Beschreibung", max_length=300, blank=True)
    path = models.CharField("Pfad", max_length=100)
    active = models.BooleanField("Aktiv", default=True)
    focus_external_ids = models.JSONField(
        "Fokusstationen (externe IDs)",
        default=list,
        blank=True,
        validators=[validate_focus],
        help_text="Stations-UUIDs der Quelle PEGELONLINE in Anzeigereihenfolge.",
    )
    focus_seconds = models.PositiveIntegerField(
        "Fokuswechsel (Sekunden)",
        default=30,
        validators=[MinValueValidator(10), MaxValueValidator(600)],
    )
    ranking_size = models.PositiveIntegerField(
        "Einträge je Rangliste",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )

    class Meta:
        verbose_name = "Dashboard"
        verbose_name_plural = "Dashboards"
        ordering = ["slug"]

    def __str__(self):
        return self.title
