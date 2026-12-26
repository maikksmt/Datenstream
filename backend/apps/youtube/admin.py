from django.contrib import admin

from apps.streams.admin import ReadOnlyAdmin

from .models import QuotaUsage, YouTubeConnection


@admin.register(YouTubeConnection)
class YouTubeConnectionAdmin(ReadOnlyAdmin):
    # Token sind nicht editierbar und erscheinen deshalb auch hier nie.
    list_display = ("channel_title", "status", "writes_enabled", "connected_at", "verified_at")
    fields = (
        "channel_title",
        "channel_id",
        "status",
        "status_detail",
        "writes_enabled",
        "public_enabled",
    )


@admin.register(QuotaUsage)
class QuotaUsageAdmin(ReadOnlyAdmin):
    list_display = ("day", "units", "calls", "exhausted_at")
