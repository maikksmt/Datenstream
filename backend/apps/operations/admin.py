from django.contrib import admin

from apps.streams.admin import ReadOnlyAdmin

from .models import Alert, BackupRun


@admin.register(BackupRun)
class BackupRunAdmin(ReadOnlyAdmin):
    list_display = ("requested_at", "state", "size_bytes", "external_at", "verified_at", "error")


@admin.register(Alert)
class AlertAdmin(ReadOnlyAdmin):
    list_display = ("opened_at", "text", "notified_at", "resolved_at")
