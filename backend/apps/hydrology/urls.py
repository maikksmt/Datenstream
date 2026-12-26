from django.urls import path

from .api import views

urlpatterns = [
    path("status/", views.StatusView.as_view(), name="status"),
    path("hydrology/dashboard/", views.DashboardView.as_view(), name="hydrology-dashboard"),
    path("hydrology/stations/", views.StationListView.as_view(), name="station-list"),
    path("hydrology/stations.geojson", views.StationGeoJsonView.as_view(), name="station-geojson"),
    path(
        "hydrology/stations/<uuid:station_id>/",
        views.StationDetailView.as_view(),
        name="station-detail",
    ),
    path(
        "hydrology/timeseries/<uuid:series_id>/measurements/",
        views.MeasurementListView.as_view(),
        name="measurement-list",
    ),
    path(
        "hydrology/timeseries/<uuid:series_id>/aggregates/",
        views.AggregateListView.as_view(),
        name="aggregate-list",
    ),
]
