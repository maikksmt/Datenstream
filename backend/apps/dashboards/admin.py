from django.contrib import admin

from .models import DashboardConfiguration


@admin.register(DashboardConfiguration)
class DashboardConfigurationAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "active", "focus_seconds", "ranking_size")
    # Dashboards sind im Code registriert; konfigurierbar ist nur ihr Verhalten.
    readonly_fields = ("slug", "path")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
