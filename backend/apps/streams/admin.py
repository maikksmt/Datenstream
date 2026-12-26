"""Technische Einsicht. Bedient wird über das Control Center."""

from django.contrib import admin

from . import models


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.StreamProfile)
class StreamProfileAdmin(ReadOnlyAdmin):
    list_display = ("name", "module", "target", "desired_state", "enabled", "archived_at")


@admin.register(models.StreamRun)
class StreamRunAdmin(ReadOnlyAdmin):
    list_display = ("profile", "kind", "state", "created_at", "ended_at", "end_reason")
    list_filter = ("state", "kind")
    exclude = ("lease",)


@admin.register(models.ConfigurationRevision)
class RevisionAdmin(ReadOnlyAdmin):
    list_display = ("profile", "number", "created_at", "created_by", "note")


@admin.register(models.Runner)
class RunnerAdmin(ReadOnlyAdmin):
    list_display = ("name", "capacity", "heartbeat_at", "version")
