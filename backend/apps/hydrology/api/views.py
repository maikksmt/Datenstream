from datetime import timedelta

from django.conf import settings
from django.db.models import Exists, OuterRef, Prefetch, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import CursorPagination, PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import clock
from apps.core.serializers import ErrorSerializer
from apps.datasources.models import Heartbeat

from ..models import ReferenceValue, Station, TimeSeries
from ..services import queries, snapshot, status
from ..services.changes import changes_24h
from ..services.presentation import change_data, feature, level_data, station_data
from ..services.sources import WATER_LEVEL, visible_source_slug
from ..services.states import FRESHNESS, REFERENCE_STATES, water_level_series
from . import serializers
from .params import parse_bbox, parse_choice, parse_period

MAX_FEATURES = 5000
MAX_PAGE = 5000
RAW_LIMIT = timedelta(days=7)
AGGREGATE_LIMIT = timedelta(days=365)
MAX_BUCKETS = 5000
ORDERINGS = {
    "name": ("shortname", "id"),
    "-name": ("-shortname", "id"),
    "water": ("water_body__shortname", "river_km", "shortname", "id"),
    "-water": ("-water_body__shortname", "river_km", "shortname", "id"),
}

BAD_REQUEST = {400: ErrorSerializer}
NOT_FOUND = {404: ErrorSerializer}
BBOX = OpenApiParameter("bbox", str, description="west,south,east,north (EPSG:4326)")
PERIOD = [
    OpenApiParameter("start", OpenApiTypes.DATETIME, description="ISO 8601 mit Offset oder Z"),
    OpenApiParameter("end", OpenApiTypes.DATETIME, description="Standard: jetzt"),
]


class StationPagination(PageNumberPagination):
    page_size = 100
    max_page_size = 500
    page_size_query_param = "page_size"


class MeasurementPagination(CursorPagination):
    page_size = MAX_PAGE
    max_page_size = MAX_PAGE
    page_size_query_param = "page_size"
    ordering = "measured_at"  # je Reihe eindeutig, daher lückenlos und stabil


def _visible_stations(now):
    return (
        Station.objects.filter(source__slug=visible_source_slug())
        .select_related("water_body")
        .prefetch_related(Prefetch("series", water_level_series(now), to_attr="levels"))
    )


def _list_item(station, now):
    return {
        **station_data(station),
        "data_mode": settings.DATA_MODE,
        "level": level_data(station.levels[0], now) if station.levels else None,
    }


def _visible_series(pk):
    return get_object_or_404(
        TimeSeries, pk=pk, station__source__slug=visible_source_slug(), source_code=WATER_LEVEL
    )


class StationListView(APIView):
    @extend_schema(
        operation_id="stations_list",
        summary="Stationsliste",
        parameters=[
            OpenApiParameter("search", str, description="Teil von Stationsname oder Pegelnummer"),
            OpenApiParameter("water", str, description="exakter Gewässername"),
            OpenApiParameter("freshness", str, enum=FRESHNESS),
            OpenApiParameter("reference_state", str, enum=REFERENCE_STATES),
            BBOX,
            OpenApiParameter("ordering", str, enum=list(ORDERINGS), default="name"),
            OpenApiParameter("page", int),
            OpenApiParameter("page_size", int, description="Standard 100, höchstens 500"),
        ],
        responses={200: serializers.StationListItemSerializer(many=True), **BAD_REQUEST},
    )
    def get(self, request):
        now = clock.now()
        params = request.query_params
        stations = _visible_stations(now).filter(active=True)
        if search := params.get("search", "").strip():
            if len(search) > 100 or "\x00" in search:
                raise ValidationError({"search": ["Ungültiger Suchbegriff."]})
            stations = stations.filter(
                Q(shortname__icontains=search)
                | Q(longname__icontains=search)
                | Q(number__startswith=search)
            )
        if water := params.get("water", "").strip():
            if "\x00" in water:
                raise ValidationError({"water": ["Ungültiger Gewässername."]})
            stations = stations.filter(
                Q(water_body__shortname__iexact=water) | Q(water_body__longname__iexact=water)
            )
        if bbox := parse_bbox(params.get("bbox")):
            stations = stations.filter(location__within=bbox)
        states = {
            "freshness": parse_choice(params, "freshness", FRESHNESS),
            "reference_state": parse_choice(params, "reference_state", REFERENCE_STATES),
        }
        if states := {key: value for key, value in states.items() if value}:
            matching = water_level_series(now).filter(station=OuterRef("pk"), **states)
            stations = stations.filter(Exists(matching))
        ordering = parse_choice(params, "ordering", ORDERINGS) or "name"

        paginator = StationPagination()
        page = paginator.paginate_queryset(stations.order_by(*ORDERINGS[ordering]), request, self)
        rows = [_list_item(station, now) for station in page]
        return paginator.get_paginated_response(
            serializers.StationListItemSerializer(rows, many=True).data
        )

    # Dient drf-spectacular zur Beschreibung der Seitenstruktur.
    pagination_class = StationPagination


class StationDetailView(APIView):
    @extend_schema(
        operation_id="stations_retrieve",
        summary="Stammdaten und Zeitreihen einer Station",
        responses={200: serializers.StationDetailSerializer, **NOT_FOUND},
    )
    def get(self, request, station_id):
        now = clock.now()
        station = get_object_or_404(_visible_stations(now), pk=station_id)
        references = Prefetch(
            "references", ReferenceValue.objects.filter(active=True), to_attr="active_references"
        )
        series = []
        for item in station.series.prefetch_related(references):
            item.imported = item.source_code == WATER_LEVEL
            series.append(item)
        data = {
            **_list_item(station, now),
            "number": station.number,
            "agency": station.agency,
            "remark": station.remark,
            "tidal_source": station.tidal_source,
            "active": station.active,
            "change": change_data(next(iter(changes_24h(station.levels).values()), None)),
            "series": [_series_data(item) for item in series],
        }
        return Response(serializers.StationDetailSerializer(data).data)


def _series_data(item):
    return {
        "id": item.id,
        "source_code": item.source_code,
        "name": item.name,
        "source_unit": item.source_unit,
        "equidistance_minutes": item.equidistance_minutes,
        "imported": item.imported,
        "latest_observed_at": item.latest_observed_at,
        "history_reconciled_from": item.history_reconciled_from,
        "history_reconciled_until": item.history_reconciled_until,
        "gauge_zero": item.gauge_zero,
        "references": item.active_references,
    }


class StationGeoJsonView(APIView):
    @extend_schema(
        operation_id="stations_geojson",
        summary="Kartenstand aller Stationen mit Position",
        description=(
            "Mit snapshot wird die Karte passend zu einem Dashboard-Stand geliefert, "
            "solange dieser zwischengespeichert ist; sonst der aktuelle Stand."
        ),
        parameters=[OpenApiParameter("snapshot", str), BBOX],
        responses={200: serializers.FeatureCollectionSerializer, **BAD_REQUEST},
    )
    def get(self, request):
        bbox = parse_bbox(request.query_params.get("bbox"))
        if bbox is None:
            snapshot_id = request.query_params.get("snapshot", "")
            if len(snapshot_id) > 40 or not all(c.isalnum() or c in "-:.+" for c in snapshot_id):
                raise ValidationError({"snapshot": ["Ungültige Snapshot-Kennung."]})
            data = snapshot.get_features(snapshot_id or None)
        else:
            now = clock.now()
            rows = (
                water_level_series(now)
                .filter(station__location__within=bbox)
                .select_related("station__water_body")[: MAX_FEATURES + 1]
            )
            data = {
                "type": "FeatureCollection",
                "snapshot_id": None,
                "generated_at": now,
                "data_mode": settings.DATA_MODE,
                "without_location": 0,
                "features": [feature(series, now) for series in rows],
            }
        if len(data["features"]) > MAX_FEATURES:
            raise ValidationError({"bbox": [f"Mehr als {MAX_FEATURES} Punkte, bitte eingrenzen."]})
        return Response(serializers.FeatureCollectionSerializer(data).data)


class MeasurementListView(APIView):
    @extend_schema(
        operation_id="timeseries_measurements",
        summary="Rohwerte einer Wasserstandsreihe",
        description="Standard: letzte 24 h, höchstens 7 Tage. Folgeseiten über next laden.",
        parameters=[
            *PERIOD,
            OpenApiParameter("cursor", str),
            OpenApiParameter("page_size", int, description="höchstens 5000"),
        ],
        responses={200: serializers.MeasurementPageSerializer, **BAD_REQUEST, **NOT_FOUND},
    )
    def get(self, request, series_id):
        series = _visible_series(series_id)
        period = parse_period(
            request.query_params, now=clock.now(), default=timedelta(hours=24), maximum=RAW_LIMIT
        )
        rows = queries.measurements_between(series, period.start, period.end)
        paginator = MeasurementPagination()
        page = paginator.paginate_queryset(rows, request, self)
        data = {
            "time_series_id": series.id,
            "unit": series.source_unit,
            "data_mode": settings.DATA_MODE,
            "start": period.start,
            "end": period.end,
            "equidistance_minutes": series.equidistance_minutes,
            "condensed_before": queries.condensed_before(period.start, period.end),
            "coverage": {
                "count": rows.count(),
                "expected": queries.expected_count(series, period.start, period.end),
            },
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "results": page,
        }
        return Response(serializers.MeasurementPageSerializer(data).data)


class AggregateListView(APIView):
    @extend_schema(
        operation_id="timeseries_aggregates",
        summary="Stunden- oder Tageswerte einer Wasserstandsreihe",
        description=(
            "min/max/mean/first/last und Abdeckung je Gruppe, höchstens 365 Tage. "
            "Tage beziehen sich auf die Anzeigezeitzone. Gruppen ohne Messung fehlen. "
            "condensed kennzeichnet gespeicherte Verdichtungen älterer, gelöschter Messwerte; "
            "deren Tage sind Kalendertage in Europe/Berlin."
        ),
        parameters=[
            *PERIOD,
            OpenApiParameter("resolution", str, enum=["hour", "day"], default="hour"),
        ],
        responses={200: serializers.AggregateSerializer, **BAD_REQUEST, **NOT_FOUND},
    )
    def get(self, request, series_id):
        series = _visible_series(series_id)
        resolution = parse_choice(request.query_params, "resolution", ("hour", "day")) or "hour"
        period = parse_period(
            request.query_params,
            now=clock.now(),
            default=timedelta(days=7),
            maximum=AGGREGATE_LIMIT,
        )
        if resolution == "hour" and period.end - period.start > timedelta(hours=MAX_BUCKETS - 1):
            raise ValidationError({"resolution": ["Für diesen Zeitraum bitte day verwenden."]})
        data = {
            "time_series_id": series.id,
            "unit": series.source_unit,
            "data_mode": settings.DATA_MODE,
            "start": period.start,
            "end": period.end,
            "resolution": resolution,
            "results": queries.buckets_with_condensed(series, period.start, period.end, resolution),
        }
        return Response(serializers.AggregateSerializer(data).data)


class DashboardView(APIView):
    @extend_schema(
        operation_id="hydrology_dashboard",
        summary="Zusammenhängender Stand des Pegelmonitors",
        responses={200: serializers.DashboardSerializer},
    )
    def get(self, request):
        data = {**snapshot.get_snapshot(), "server_time": clock.now()}
        return Response(serializers.DashboardSerializer(data).data)


class StatusView(APIView):
    @extend_schema(
        operation_id="status",
        summary="Reduzierte Datenverfügbarkeit",
        responses={200: serializers.StatusSerializer},
    )
    def get(self, request):
        now = clock.now()
        jobs, coverage = status.job_states(now), status.history_coverage(now)
        data = {
            "generated_at": now,
            "data_mode": settings.DATA_MODE,
            "system_state": status.system_state(jobs, coverage),
            "source": status.source_info(),
            "imports": jobs,
            "history": coverage,
            "scheduler_alive": Heartbeat.objects.filter(
                name="worker", beat_at__gte=now - timedelta(minutes=3)
            ).exists(),
        }
        return Response(serializers.StatusSerializer(data).data)
