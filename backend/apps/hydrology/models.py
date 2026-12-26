import uuid

from django.contrib.gis.db import models
from django.db.models import Q

from apps.datasources.models import DataSource, ImportRun

VALUE = {"max_digits": 14, "decimal_places": 6}


class WaterBody(models.Model):
    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="water_bodies")
    external_key = models.CharField("Quellenschlüssel", max_length=100)
    shortname = models.CharField("Kurzname", max_length=100)
    longname = models.CharField("Name", max_length=255, blank=True)

    class Meta:
        verbose_name = "Gewässer"
        verbose_name_plural = "Gewässer"
        ordering = ["shortname"]
        constraints = [
            models.UniqueConstraint(fields=["source", "external_key"], name="uniq_water_body")
        ]

    def __str__(self):
        return self.longname or self.shortname


class Station(models.Model):
    class Tidal(models.TextChoices):
        INLAND = "inland", "nicht tidebeeinflusst"
        TIDAL = "tidal", "tidebeeinflusst"
        UNKNOWN = "unknown", "Tideeinfluss ungeklärt"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="stations")
    external_id = models.CharField("Externe ID", max_length=64)
    number = models.CharField("Pegelnummer", max_length=40, blank=True)
    shortname = models.CharField("Kurzname", max_length=100)
    longname = models.CharField("Name", max_length=255, blank=True)
    water_body = models.ForeignKey(
        WaterBody, on_delete=models.PROTECT, related_name="stations", null=True, blank=True
    )
    river_km = models.DecimalField(
        "Flusskilometer", max_digits=9, decimal_places=3, null=True, blank=True
    )
    location = models.PointField("Position (WGS84)", srid=4326, null=True, blank=True)
    agency = models.CharField("Dienststelle", max_length=200, blank=True)
    remark = models.CharField("Bemerkung der Quelle", max_length=255, blank=True)
    active = models.BooleanField("Aktiv", default=True)
    tidal_classification = models.CharField(
        "Tideeinfluss", max_length=10, choices=Tidal, default=Tidal.UNKNOWN
    )
    tidal_source = models.CharField("Grundlage der Tidezuordnung", max_length=200, blank=True)
    tidal_manual = models.BooleanField(
        "Tidezuordnung manuell",
        default=False,
        help_text="Manuell gesetzte Zuordnungen werden vom Import nicht überschrieben.",
    )
    tidal_updated_at = models.DateTimeField("Tidezuordnung vom", null=True, blank=True)
    first_seen_at = models.DateTimeField("Zuerst im Katalog")
    last_seen_at = models.DateTimeField("Zuletzt im Katalog")
    missing_since = models.DateTimeField(
        "fehlt im Katalog seit", null=True, blank=True, editable=False
    )

    class Meta:
        verbose_name = "Station"
        verbose_name_plural = "Stationen"
        ordering = ["shortname", "id"]
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="uniq_station"),
        ]

    def __str__(self):
        return self.shortname


class MeasurementParameter(models.Model):
    code = models.CharField("Code", max_length=40, unique=True)
    name = models.CharField("Bezeichnung", max_length=200)

    class Meta:
        verbose_name = "Messgröße"
        verbose_name_plural = "Messgrößen"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} – {self.name}"


class TimeSeries(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name="series")
    parameter = models.ForeignKey(
        MeasurementParameter, on_delete=models.PROTECT, related_name="series"
    )
    source_code = models.CharField("Quellencode", max_length=40)
    name = models.CharField("Bezeichnung", max_length=255, blank=True)
    source_unit = models.CharField("Einheit", max_length=40)
    unit_conflict = models.CharField(
        "Abweichende neue Einheit",
        max_length=40,
        blank=True,
        help_text="Gesetzt, wenn die Quelle die Einheit ändert. Importe dieser Reihe ruhen dann.",
    )
    equidistance_minutes = models.PositiveIntegerField("Messintervall (min)", null=True, blank=True)
    gauge_zero = models.JSONField("Pegelnullpunkt", null=True, blank=True)
    source_comment = models.JSONField("Störungshinweis der Quelle", null=True, blank=True)

    latest_observed_at = models.DateTimeField("Neueste Messzeit", null=True, blank=True)
    latest_value = models.DecimalField("Neuester Wert", null=True, blank=True, **VALUE)
    source_state_at = models.DateTimeField("Quellstatus gilt für", null=True, blank=True)
    state_mnw_mhw = models.CharField("Quellstatus MNW/MHW", max_length=40, blank=True)
    state_nsw_hsw = models.CharField("Quellstatus NSW/HSW", max_length=40, blank=True)

    history_reconciled_from = models.DateTimeField("Historie geprüft ab", null=True, blank=True)
    history_reconciled_until = models.DateTimeField("Historie geprüft bis", null=True, blank=True)
    history_checked_at = models.DateTimeField("Letzter Historienversuch", null=True, blank=True)
    history_error = models.CharField("Letzter Historienfehler", max_length=300, blank=True)
    last_success_at = models.DateTimeField("Letzter erfolgreicher Import", null=True, blank=True)

    class Meta:
        verbose_name = "Zeitreihe"
        verbose_name_plural = "Zeitreihen"
        ordering = ["station__shortname", "source_code"]
        constraints = [
            models.UniqueConstraint(fields=["station", "source_code"], name="uniq_time_series"),
            models.CheckConstraint(
                condition=Q(latest_observed_at__isnull=True, latest_value__isnull=True)
                | Q(latest_observed_at__isnull=False, latest_value__isnull=False),
                name="series_latest_pair",
            ),
        ]
        indexes = [models.Index(fields=["source_code", "history_checked_at"])]

    def __str__(self):
        return f"{self.station} / {self.source_code}"


class Measurement(models.Model):
    time_series = models.ForeignKey(
        TimeSeries, on_delete=models.PROTECT, related_name="measurements", db_index=False
    )
    measured_at = models.DateTimeField("Messzeit")
    value = models.DecimalField("Wert", **VALUE)
    first_received_at = models.DateTimeField("Zuerst empfangen")
    # Nur bei inhaltlicher Änderung fortgeschrieben, nicht bei jedem identischen Abruf.
    last_changed_at = models.DateTimeField("Zuletzt geändert")
    source_metadata = models.JSONField("Quellmetadaten", null=True, blank=True)

    class Meta:
        verbose_name = "Messwert"
        verbose_name_plural = "Messwerte"
        ordering = ["-measured_at"]
        constraints = [
            # Der zugehörige B-Tree dient zugleich Zeitfenstern und neuesten Werten.
            models.UniqueConstraint(fields=["time_series", "measured_at"], name="uniq_measurement")
        ]

    def __str__(self):
        return f"{self.measured_at:%Y-%m-%d %H:%M} UTC: {self.value}"


class MeasurementRevision(models.Model):
    measurement = models.ForeignKey(Measurement, on_delete=models.CASCADE, related_name="revisions")
    old_value = models.DecimalField("Alter Wert", **VALUE)
    new_value = models.DecimalField("Neuer Wert", **VALUE)
    old_metadata = models.JSONField("Alte Quellmetadaten", null=True, blank=True)
    new_metadata = models.JSONField("Neue Quellmetadaten", null=True, blank=True)
    import_run = models.ForeignKey(
        ImportRun, on_delete=models.SET_NULL, null=True, related_name="revisions"
    )
    received_at = models.DateTimeField("Empfangen")

    class Meta:
        verbose_name = "Messwertkorrektur"
        verbose_name_plural = "Messwertkorrekturen"
        ordering = ["-received_at", "-id"]

    def __str__(self):
        return f"{self.old_value} → {self.new_value}"


class ReferenceValue(models.Model):
    time_series = models.ForeignKey(TimeSeries, on_delete=models.CASCADE, related_name="references")
    code = models.CharField("Kürzel", max_length=40)
    name = models.CharField("Bezeichnung", max_length=255, blank=True)
    unit = models.CharField("Einheit", max_length=40)
    value = models.DecimalField("Wert", **VALUE)
    # Originalangaben wie "2002" oder "2002-10" werden nicht zu Tagesdaten präzisiert.
    validity = models.JSONField("Gültigkeit laut Quelle", default=dict, blank=True)
    fingerprint = models.CharField(max_length=64, editable=False)
    active = models.BooleanField("Aktiv", default=True)
    first_seen_at = models.DateTimeField("Zuerst empfangen")
    deactivated_at = models.DateTimeField("Nicht mehr geliefert seit", null=True, blank=True)

    class Meta:
        verbose_name = "Referenzwert"
        verbose_name_plural = "Referenzwerte"
        ordering = ["code", "-active", "id"]
        constraints = [
            models.UniqueConstraint(fields=["time_series", "fingerprint"], name="uniq_reference")
        ]

    def __str__(self):
        return f"{self.code}: {self.value} {self.unit}"


class HistoryGap(models.Model):
    """Zeitraum, der wegen des Quellenlimits nicht mehr nachgeladen werden kann."""

    time_series = models.ForeignKey(TimeSeries, on_delete=models.CASCADE, related_name="gaps")
    start = models.DateTimeField("Von")
    end = models.DateTimeField("Bis")
    detected_at = models.DateTimeField("Erkannt")

    class Meta:
        verbose_name = "Nicht nachladbare Lücke"
        verbose_name_plural = "Nicht nachladbare Lücken"
        ordering = ["-start"]
        constraints = [
            models.UniqueConstraint(fields=["time_series", "start", "end"], name="uniq_gap"),
            models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="gap_order"),
        ]

    def __str__(self):
        return f"{self.start:%Y-%m-%d %H:%M} – {self.end:%Y-%m-%d %H:%M} UTC"


class Aggregate(models.Model):
    """Abgeleitete Verdichtung, keine Messung.

    `total` und `count` bleiben getrennt gespeichert, damit größere Zeiträume korrekt
    gewichtet entstehen. Der Mittelwert ist das arithmetische Mittel der Einzelwerte.
    """

    count = models.PositiveIntegerField("Anzahl")
    expected = models.PositiveIntegerField("Erwartete Anzahl", null=True)
    total = models.DecimalField("Summe", max_digits=24, decimal_places=6)
    minimum = models.DecimalField("Minimum", **VALUE)
    maximum = models.DecimalField("Maximum", **VALUE)
    first_at = models.DateTimeField("Erste Beobachtung")
    first_value = models.DecimalField("Erster Wert", **VALUE)
    last_at = models.DateTimeField("Letzte Beobachtung")
    last_value = models.DecimalField("Letzter Wert", **VALUE)
    corrections = models.PositiveIntegerField("Korrekturen der Quelle", default=0)

    class Meta:
        abstract = True


class HourlyAggregate(Aggregate):
    time_series = models.ForeignKey(
        TimeSeries, on_delete=models.CASCADE, related_name="hourly", db_index=False
    )
    start = models.DateTimeField("Stunde (UTC)")

    class Meta:
        verbose_name = "Stundenwert"
        verbose_name_plural = "Stundenwerte"
        ordering = ["-start"]
        constraints = [models.UniqueConstraint(fields=["time_series", "start"], name="uniq_hourly")]
        indexes = [models.Index(fields=["start"])]

    def __str__(self):
        return f"{self.start:%Y-%m-%d %H:00} UTC"


class DailyAggregate(Aggregate):
    """Kalendertag in Europe/Berlin mit 23, 24 oder 25 Stunden; Grenzen in UTC."""

    time_series = models.ForeignKey(
        TimeSeries, on_delete=models.CASCADE, related_name="daily", db_index=False
    )
    day = models.DateField("Tag (Europe/Berlin)")
    start = models.DateTimeField("Beginn")
    end = models.DateTimeField("Ende")
    hours = models.PositiveSmallIntegerField("Stunden mit Messung")

    class Meta:
        verbose_name = "Tageswert"
        verbose_name_plural = "Tageswerte"
        ordering = ["-day"]
        constraints = [models.UniqueConstraint(fields=["time_series", "day"], name="uniq_daily")]
        indexes = [models.Index(fields=["day"])]

    def __str__(self):
        return f"{self.day}"


class CondensedDay(models.Model):
    """Stand der Verdichtung je Kalendertag über alle Reihen."""

    day = models.DateField("Tag (Europe/Berlin)", primary_key=True)
    start = models.DateTimeField("Beginn")
    end = models.DateTimeField("Ende")
    verified_at = models.DateTimeField("Vollständig geprüft", null=True, blank=True)
    # Seit der Verdichtung kamen Werte oder Korrekturen hinzu.
    dirty = models.BooleanField("Neu zu berechnen", default=True)
    raw_count = models.PositiveIntegerField("Verdichtete Messwerte", default=0)
    error = models.CharField("Fehler", max_length=300, blank=True)
    # Ab hier sind die Rohwerte unvollständig: nie neu berechnen, nichts nachtragen.
    deletion_started_at = models.DateTimeField("Löschung begonnen", null=True, blank=True)
    raw_deleted_at = models.DateTimeField("Messwerte gelöscht", null=True, blank=True)

    class Meta:
        verbose_name = "Verdichteter Tag"
        verbose_name_plural = "Verdichtete Tage"
        ordering = ["-day"]
        constraints = [
            models.CheckConstraint(
                condition=Q(deletion_started_at__isnull=True)
                | Q(verified_at__isnull=False, dirty=False),
                name="delete_only_verified_days",
            )
        ]

    def __str__(self):
        return f"{self.day}"
