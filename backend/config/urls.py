from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView

from apps.core import views as core_views

admin.site.site_header = "Datenstream-Verwaltung"
admin.site.site_title = "Datenstream"
admin.site.index_title = "Stammdaten, Importe und Dashboards"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/live/", core_views.live, name="health-live"),
    path("health/ready/", core_views.ready, name="health-ready"),
    path("info/", core_views.public_page, {"page": "info"}, name="public-info"),
    path("datenschutz/", core_views.public_page, {"page": "privacy"}, name="public-privacy"),
    path("nutzungsbedingungen/", core_views.public_page, {"page": "terms"}, name="public-terms"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerSplitView.as_view(url_name="schema"), name="api-docs"),
    path("api/v1/", include("apps.dashboards.urls")),
    path("api/v1/", include("apps.hydrology.urls")),
    path("api/control/", include("apps.control.urls")),
    # Nicht über den öffentlichen Proxy erreichbar.
    path("internal/", include("apps.streams.urls")),
]

handler404 = "apps.core.errors.not_found"
handler500 = "apps.core.errors.server_error"
