from django.urls import path

from .views import DashboardListView

urlpatterns = [path("dashboards/", DashboardListView.as_view(), name="dashboard-list")]
