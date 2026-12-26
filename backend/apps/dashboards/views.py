from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import DATA_MODES

from .models import DashboardConfiguration


class DashboardItemSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    path = serializers.CharField()


class DashboardCatalogSerializer(serializers.Serializer):
    data_mode = serializers.ChoiceField(DATA_MODES)
    results = DashboardItemSerializer(many=True)


class DashboardListView(APIView):
    @extend_schema(
        operation_id="dashboards_list",
        summary="Aktive Dashboards",
        responses={200: DashboardCatalogSerializer},
    )
    def get(self, request):
        rows = DashboardConfiguration.objects.filter(active=True)
        data = {"data_mode": settings.DATA_MODE, "results": rows}
        return Response(DashboardCatalogSerializer(data).data)
