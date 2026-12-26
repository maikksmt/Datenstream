from django.contrib import admin
from django.utils import timezone

from .models import (
    HistoryGap,
    Measurement,
    MeasurementParameter,
    MeasurementRevision,
    ReferenceValue,
    Station,
    TimeSeries,
    WaterBody,
)


class ImportedAdmin(admin.ModelAdmin):
    """Importierte Fakten sind im Admin einsehbar, aber nicht änderbar."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class SeriesInline(admin.TabularInline):
    model = TimeSeries
    fields = ("source_code", "source_unit", "equidistance_minutes", "latest_observed_at")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ("shortname", "water_body", "agency", "tidal_classification", "active")
    list_filter = ("active", "tidal_classification", "source")
    search_fields = ("shortname", "longname", "number", "external_id")
    list_select_related = ("water_body",)
    inlines = [SeriesInline]
    editable = ("tidal_classification", "tidal_source", "tidal_manual")

    def get_fields(self, request, obj=None):
        names = [f.name for f in Station._meta.fields if f.name not in ("location", *self.editable)]
        return [*self.editable, "coordinates", *names]

    def get_readonly_fields(self, request, obj=None):
        return [name for name in self.get_fields(request, obj) if name not in self.editable]

    @admin.display(description="Position (Länge, Breite)")
    def coordinates(self, obj):
        return f"{obj.location.x:.6f}, {obj.location.y:.6f}" if obj.location else "unbekannt"

    def save_model(self, request, obj, form, change):
        if "tidal_classification" in form.changed_data:
            obj.tidal_manual = True
            obj.tidal_updated_at = timezone.now()
        obj.save(update_fields=[*self.editable, "tidal_updated_at"])

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TimeSeries)
class TimeSeriesAdmin(ImportedAdmin):
    list_display = (
        "station",
        "source_code",
        "source_unit",
        "latest_value",
        "latest_observed_at",
        "history_reconciled_until",
        "unit_conflict",
        "history_error",
    )
    list_filter = ("source_code", "source_unit")
    search_fields = ("station__shortname", "station__external_id")
    list_select_related = ("station",)


@admin.register(Measurement)
class MeasurementAdmin(ImportedAdmin):
    list_display = ("time_series", "measured_at", "value", "last_changed_at")
    list_select_related = ("time_series__station",)
    # Ohne Reihenfilter würde die Zählung Millionen Zeilen lesen.
    show_full_result_count = False
    search_fields = ("=time_series__station__external_id",)
    search_help_text = "Externe Stations-ID"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        is_list = request.resolver_match and request.resolver_match.url_name.endswith("changelist")
        return queryset.none() if is_list and not request.GET.get("q") else queryset


@admin.register(MeasurementRevision)
class MeasurementRevisionAdmin(ImportedAdmin):
    list_display = ("measurement", "old_value", "new_value", "received_at")
    list_select_related = ("measurement",)


@admin.register(ReferenceValue)
class ReferenceValueAdmin(ImportedAdmin):
    list_display = ("time_series", "code", "value", "unit", "validity", "active")
    list_filter = ("active", "code")
    search_fields = ("time_series__station__shortname",)
    list_select_related = ("time_series__station",)


@admin.register(HistoryGap)
class HistoryGapAdmin(ImportedAdmin):
    list_display = ("time_series", "start", "end", "detected_at")
    list_select_related = ("time_series__station",)


admin.site.register(WaterBody, ImportedAdmin)
admin.site.register(MeasurementParameter, ImportedAdmin)
