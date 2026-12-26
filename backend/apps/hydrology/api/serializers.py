from rest_framework import serializers

from apps.core.fields import UtcDateTimeField, ValueField
from apps.core.serializers import DATA_MODES

from ..models import Station
from ..services.states import FRESHNESS, QUALITIES, REFERENCE_STATES

JOB_STATES = ("ok", "delayed", "failing", "never")
SYSTEM_STATES = ("initial", "building", "ok", "degraded")


class StationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    external_id = serializers.CharField(help_text="Stations-UUID der Datenquelle")
    name = serializers.CharField()
    longname = serializers.CharField(allow_blank=True)
    water = serializers.CharField(allow_null=True)
    river_km = serializers.DecimalField(max_digits=9, decimal_places=3, allow_null=True)
    longitude = serializers.FloatField(allow_null=True)
    latitude = serializers.FloatField(allow_null=True)
    tidal = serializers.ChoiceField(Station.Tidal.values)


class LevelSerializer(serializers.Serializer):
    time_series_id = serializers.UUIDField()
    value = ValueField(allow_null=True)
    unit = serializers.CharField()
    measured_at = UtcDateTimeField(allow_null=True)
    age_seconds = serializers.IntegerField(allow_null=True)
    freshness = serializers.ChoiceField(FRESHNESS)
    fresh_until = UtcDateTimeField(allow_null=True, help_text="danach gilt der Wert als alt")
    quality = serializers.ChoiceField(QUALITIES)
    reference_state = serializers.ChoiceField(
        REFERENCE_STATES, help_text="Lage zu MNW/MHW laut Quelle, keine Warnstufe"
    )
    source_state_mnw_mhw = serializers.CharField(allow_null=True)
    source_state_nsw_hsw = serializers.CharField(allow_null=True)
    source_comment = serializers.CharField(allow_null=True)
    equidistance_minutes = serializers.IntegerField(allow_null=True)


class ChangeSerializer(serializers.Serializer):
    difference = ValueField()
    unit = serializers.CharField()
    from_value = ValueField()
    from_measured_at = UtcDateTimeField()
    to_measured_at = UtcDateTimeField()
    span_seconds = serializers.IntegerField()


class ReferenceSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    value = ValueField()
    unit = serializers.CharField()
    validity = serializers.DictField(help_text="Originalangaben der Quelle")


class StationListItemSerializer(StationSerializer):
    data_mode = serializers.ChoiceField(DATA_MODES)
    level = LevelSerializer(allow_null=True)


class SeriesSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField(source="source_code")
    name = serializers.CharField()
    unit = serializers.CharField(source="source_unit")
    equidistance_minutes = serializers.IntegerField(allow_null=True)
    imported = serializers.BooleanField(help_text="Messwerte werden derzeit nur für W importiert")
    latest_observed_at = UtcDateTimeField(allow_null=True)
    history_reconciled_from = UtcDateTimeField(allow_null=True)
    history_reconciled_until = UtcDateTimeField(allow_null=True)
    gauge_zero = serializers.DictField(allow_null=True)
    references = ReferenceSerializer(many=True)


class StationDetailSerializer(StationListItemSerializer):
    number = serializers.CharField(allow_blank=True)
    agency = serializers.CharField(allow_blank=True)
    remark = serializers.CharField(allow_blank=True)
    tidal_source = serializers.CharField(allow_blank=True)
    active = serializers.BooleanField()
    change = ChangeSerializer(allow_null=True, help_text="24-h-Änderung des Wasserstands")
    series = SeriesSerializer(many=True)


class PointSerializer(serializers.Serializer):
    type = serializers.ChoiceField(["Point"])
    coordinates = serializers.ListField(
        child=serializers.FloatField(), min_length=2, max_length=2, help_text="Länge, Breite"
    )


class FeaturePropertiesSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    water = serializers.CharField(allow_null=True)
    tidal = serializers.ChoiceField(Station.Tidal.values)
    value = ValueField(allow_null=True)
    unit = serializers.CharField()
    measured_at = UtcDateTimeField(allow_null=True)
    age_seconds = serializers.IntegerField(allow_null=True)
    freshness = serializers.ChoiceField(FRESHNESS)
    fresh_until = UtcDateTimeField(allow_null=True, help_text="danach gilt der Wert als alt")
    quality = serializers.ChoiceField(QUALITIES)
    reference_state = serializers.ChoiceField(REFERENCE_STATES)


class FeatureSerializer(serializers.Serializer):
    type = serializers.ChoiceField(["Feature"])
    id = serializers.UUIDField()
    geometry = PointSerializer()
    properties = FeaturePropertiesSerializer()


class FeatureCollectionSerializer(serializers.Serializer):
    type = serializers.ChoiceField(["FeatureCollection"])
    snapshot_id = serializers.CharField(allow_null=True)
    generated_at = UtcDateTimeField()
    data_mode = serializers.ChoiceField(DATA_MODES)
    without_location = serializers.IntegerField()
    features = FeatureSerializer(many=True)


class SourceSerializer(serializers.Serializer):
    name = serializers.CharField()
    attribution = serializers.CharField(allow_blank=True)
    documentation_url = serializers.CharField(allow_blank=True)
    license_name = serializers.CharField(allow_blank=True)
    license_url = serializers.CharField(allow_blank=True)


class JobStateSerializer(serializers.Serializer):
    state = serializers.ChoiceField(JOB_STATES)
    last_success_at = UtcDateTimeField(allow_null=True)


class ImportsSerializer(serializers.Serializer):
    catalog = JobStateSerializer()
    current = JobStateSerializer()
    history = JobStateSerializer()


class HistoryCoverageSerializer(serializers.Serializer):
    expected = serializers.IntegerField()
    ready = serializers.IntegerField(help_text="Reihen mit mindestens 24 h Abgleich")
    complete = serializers.BooleanField()


class CountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    on_map = serializers.IntegerField()
    fresh = serializers.IntegerField()
    stale = serializers.IntegerField()
    unknown = serializers.IntegerField()
    disturbed = serializers.IntegerField(help_text="überschneidet sich mit fresh/stale/unknown")
    with_change = serializers.IntegerField()


class ReferenceCountsSerializer(serializers.Serializer):
    low = serializers.IntegerField()
    normal = serializers.IntegerField()
    high = serializers.IntegerField()
    unknown = serializers.IntegerField()


class TrendCountsSerializer(serializers.Serializer):
    rising = serializers.IntegerField()
    steady = serializers.IntegerField()
    falling = serializers.IntegerField()


class RankingEntrySerializer(serializers.Serializer):
    station = StationSerializer()
    level = LevelSerializer()
    change = ChangeSerializer()


class FocusEntrySerializer(serializers.Serializer):
    station = StationSerializer()
    level = LevelSerializer()
    change = ChangeSerializer(allow_null=True)
    suitable = serializers.BooleanField(help_text="frisch und ohne Störungshinweis")
    references = ReferenceSerializer(many=True)


class RankingsSerializer(serializers.Serializer):
    rising = RankingEntrySerializer(many=True)
    falling = RankingEntrySerializer(many=True)
    tidal = RankingEntrySerializer(many=True, help_text="Tidepegel und Pegel mit ungeklärter Tide")


class DashboardSerializer(serializers.Serializer):
    snapshot_id = serializers.CharField()
    generated_at = UtcDateTimeField()
    server_time = UtcDateTimeField(help_text="Serverzeit der Antwort, nicht zwischengespeichert")
    data_mode = serializers.ChoiceField(DATA_MODES)
    system_state = serializers.ChoiceField(SYSTEM_STATES)
    source = SourceSerializer(allow_null=True)
    last_successful_import_at = UtcDateTimeField(allow_null=True)
    imports = ImportsSerializer()
    history = HistoryCoverageSerializer()
    refresh_seconds = serializers.IntegerField()
    focus_seconds = serializers.IntegerField()
    counts = CountsSerializer()
    reference_counts = ReferenceCountsSerializer(help_text="nur frische Messwerte")
    trend_counts = TrendCountsSerializer(help_text="24-h-Änderung der Pegel ohne Tideeinfluss")
    rankings = RankingsSerializer()
    focus = FocusEntrySerializer(many=True)


class StatusSerializer(serializers.Serializer):
    generated_at = UtcDateTimeField()
    data_mode = serializers.ChoiceField(DATA_MODES)
    system_state = serializers.ChoiceField(SYSTEM_STATES)
    source = SourceSerializer(allow_null=True)
    imports = ImportsSerializer()
    history = HistoryCoverageSerializer()
    scheduler_alive = serializers.BooleanField()


class MeasurementSerializer(serializers.Serializer):
    measured_at = UtcDateTimeField()
    value = ValueField()


class CoverageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    expected = serializers.IntegerField(allow_null=True)


class MeasurementPageSerializer(serializers.Serializer):
    time_series_id = serializers.UUIDField()
    unit = serializers.CharField()
    data_mode = serializers.ChoiceField(DATA_MODES)
    start = UtcDateTimeField()
    end = UtcDateTimeField()
    equidistance_minutes = serializers.IntegerField(allow_null=True)
    condensed_before = UtcDateTimeField(
        allow_null=True,
        help_text=(
            "Rohwerte vor diesem Zeitpunkt wurden planmäßig verdichtet und sind nur noch als "
            "Stunden- oder Tageswerte abrufbar. Keine Lücke der Quelle."
        ),
    )
    coverage = CoverageSerializer(help_text="gesamtes Zeitfenster, nicht nur diese Seite")
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = MeasurementSerializer(many=True)


class BucketSerializer(serializers.Serializer):
    start = UtcDateTimeField()
    min = ValueField()
    max = ValueField()
    mean = ValueField()
    first = ValueField()
    last = ValueField()
    count = serializers.IntegerField()
    expected = serializers.IntegerField(allow_null=True)
    condensed = serializers.BooleanField()


class AggregateSerializer(serializers.Serializer):
    time_series_id = serializers.UUIDField()
    unit = serializers.CharField()
    data_mode = serializers.ChoiceField(DATA_MODES)
    start = UtcDateTimeField()
    end = UtcDateTimeField()
    resolution = serializers.ChoiceField(["hour", "day"])
    results = BucketSerializer(many=True)
