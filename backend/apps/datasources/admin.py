from django.contrib import admin

from .models import DataSource, ImportRun


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "enabled", "is_demo", "license_name")
    readonly_fields = ("slug", "base_url", "is_demo")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "source", "job", "status", "finished_at", "error_count", "counts")
    list_filter = ("job", "status", "source")
    date_hierarchy = "started_at"
    list_select_related = ("source",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
