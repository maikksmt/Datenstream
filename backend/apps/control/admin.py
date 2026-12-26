from django.contrib import admin

from apps.streams.admin import ReadOnlyAdmin

from .models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyAdmin):
    list_display = ("at", "username", "action", "object_label", "result", "detail")
    list_filter = ("result", "action")

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm("control.read_audit")
