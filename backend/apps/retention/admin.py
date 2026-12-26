from django.contrib import admin

from apps.streams.admin import ReadOnlyAdmin

from .models import RetentionRun


@admin.register(RetentionRun)
class RetentionRunAdmin(ReadOnlyAdmin):
    list_display = ("kind", "state", "started_at", "finished_at", "error")
