"""Fiktive, deterministische Beispieldaten. Nur im Demo-Modus und nur für die Demo-Quelle."""

import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import transaction

from apps.datasources.models import DataSource, ImportRun

from ..models import (
    Measurement,
    MeasurementParameter,
    MeasurementRevision,
    ReferenceValue,
    Station,
    TimeSeries,
    WaterBody,
)
from . import cache
from .sources import DEMO_SLUG, WATER_LEVEL, ImportsDisabled

NAMESPACE = uuid.UUID("6f0f7c5e-0d5b-4f0e-9c0b-000000000001")
INTERVAL = 15
HOURS = 48


@dataclass(frozen=True)
class Demo:
    name: str
    water: str
    lon: float | None
    lat: float | None
    level: int = 250
    trend: int = 0  # Änderung in 24 h
    state: str = "normal"
    tidal: str = "inland"
    age_minutes: int = 5
    comment: str = ""
    gap: bool = False
    empty: bool = False


# Namen und Gewässer sind frei erfunden; die Punkte verteilen sich nur über die Karte.
STATIONS = [
    Demo("DEMO ALTFURT", "Demofluss West", 6.95, 50.93, 310, 42),
    Demo("DEMO BRÜCKENAU", "Demofluss West", 7.6, 50.35, 268, 31, "high"),
    Demo("DEMO CASTELL", "Demofluss West", 8.25, 49.95, 190, 18),
    Demo("DEMO DORNACH", "Demofluss West", 8.4, 48.95, 420, -12),
    Demo("DEMO EICHHAFEN", "Demofluss West", 6.7, 51.45, 355, 25),
    Demo("DEMO FALKENSTEG", "Demofluss Ost", 13.7, 51.05, 140, -38, "low"),
    Demo("DEMO GRÜNWERDER", "Demofluss Ost", 12.6, 51.85, 175, -27),
    Demo("DEMO HOHENAU", "Demofluss Ost", 11.65, 52.12, 205, -19, gap=True),
    Demo("DEMO INSELHORST", "Demofluss Ost", 11.75, 52.98, 230, -9),
    Demo("DEMO JAGDSTEIN", "Demofluss Ost", 10.45, 53.38, 480, 6),
    Demo("DEMO KAIMAUER", "Demoküste Nord", 9.95, 53.54, 510, 66, "unknown", "tidal"),
    Demo("DEMO LEUCHTENSIEL", "Demoküste Nord", 8.6, 53.55, 530, -48, "unknown", "tidal"),
    Demo("DEMO MÖWENORT", "Demoküste Nord", 8.15, 53.9, 495, 22, "unknown", "tidal"),
    Demo("DEMO NEBELBUCHT", "Demoküste Ost", 12.1, 54.15, 501, 7),
    Demo("DEMO OSTERHAFF", "Demoküste Ost", 10.15, 54.35, 492, -4),
    Demo("DEMO PAPPELGRUND", "Demofluss Süd", 13.45, 48.57, 610, 55, "high"),
    Demo("DEMO QUELLMÜNDE", "Demofluss Süd", 12.1, 49.02, 295, 14),
    Demo("DEMO RABENSCHLEUSE", "Demofluss Süd", 11.4, 48.75, 330, 0),
    Demo("DEMO SANDWEHR", "Demofluss Mitte", 8.7, 50.1, 165, 9),
    Demo("DEMO TANNBACH", "Demofluss Mitte", 9.93, 49.8, 188, -6),
    Demo("DEMO ULMENTAL", "Demofluss Mitte", 9.65, 51.42, 215, 3, "unknown", "unknown"),
    Demo("DEMO VOGELWIESE", "Demofluss Mitte", 8.92, 52.25, 240, -15),
    Demo("DEMO WEIDENTOR", "Demokanal", 13.2, 52.53, 145, 1, age_minutes=400),
    Demo("DEMO XAVERSRUH", "Demokanal", 14.65, 52.15, 258, 11, "high", age_minutes=1500),
    Demo("DEMO YSOPWEG", "Demokanal", 10.55, 52.3, 320, 90, comment="Demo: Sensorstörung"),
    Demo("DEMO ZIEGELUFER", "Demokanal", 7.3, 52.6, empty=True, state=""),
    Demo("DEMO OHNE ORT", "Demokanal", None, None, 100, 2),
]


def _values(item: Demo, end: datetime):
    steps = HOURS * 60 // INTERVAL
    for step in range(steps + 1):
        hours_before = (steps - step) * INTERVAL / 60
        if item.gap and 9 <= hours_before <= 13:
            continue
        if item.tidal == "tidal":
            phase = 2 * math.pi * hours_before / 12.42
            value = item.level + 150 * (math.cos(phase) - 1) - item.trend * hours_before / 24
        else:
            wave = 4 * math.sin(2 * math.pi * hours_before / 24)
            value = item.level - item.trend * hours_before / 24 + wave
        yield end - timedelta(hours=hours_before), Decimal(round(value))


def _references(item: Demo):
    if item.tidal == "tidal":
        return [("MTnw", item.level - 190), ("MThw", item.level + 25)]
    if item.state == "high":
        return [("MNW", item.level - 260), ("MW", item.level - 120), ("MHW", item.level - 20)]
    if item.state == "low":
        return [("MNW", item.level + 10), ("MW", item.level + 90), ("MHW", item.level + 330)]
    if item.state == "normal":
        return [("MNW", item.level - 90), ("MW", item.level - 10), ("MHW", item.level + 240)]
    return []


@transaction.atomic
def load(now: datetime) -> int:
    if settings.DATA_MODE != "demo":
        raise ImportsDisabled("Demo-Daten lassen sich nur mit DATA_MODE=demo laden.")
    source = DataSource.objects.select_for_update().get(slug=DEMO_SLUG, is_demo=True)
    # Betrifft ausschließlich frühere Demo-Datensätze.
    demo_series = TimeSeries.objects.filter(station__source=source)
    MeasurementRevision.objects.filter(measurement__time_series__in=demo_series).delete()
    Measurement.objects.filter(time_series__in=demo_series).delete()
    demo_series.delete()
    Station.objects.filter(source=source).delete()
    WaterBody.objects.filter(source=source).delete()
    ImportRun.objects.filter(source=source).delete()

    parameter, _ = MeasurementParameter.objects.get_or_create(
        code=WATER_LEVEL, defaults={"name": "WASSERSTAND ROHDATEN"}
    )
    end = now.replace(second=0, microsecond=0)
    for item in STATIONS:
        water, _ = WaterBody.objects.get_or_create(
            source=source, external_key=item.water, defaults={"shortname": item.water}
        )
        external_id = str(uuid.uuid5(NAMESPACE, item.name))
        station = Station.objects.create(
            id=uuid.uuid5(NAMESPACE, f"station:{item.name}"),
            source=source,
            external_id=external_id,
            shortname=item.name,
            water_body=water,
            location=Point(item.lon, item.lat, srid=4326) if item.lon else None,
            tidal_classification=item.tidal,
            tidal_source="Demo",
            first_seen_at=now,
            last_seen_at=now,
        )
        latest = end - timedelta(minutes=item.age_minutes)
        values = [] if item.empty else list(_values(item, latest))
        series = TimeSeries.objects.create(
            id=uuid.uuid5(NAMESPACE, f"series:{item.name}"),
            station=station,
            parameter=parameter,
            source_code=WATER_LEVEL,
            name="WASSERSTAND (fiktiv)",
            source_unit="cm",
            equidistance_minutes=INTERVAL,
            source_comment={"short": item.comment, "long": ""} if item.comment else None,
            latest_observed_at=values[-1][0] if values else None,
            latest_value=values[-1][1] if values else None,
            source_state_at=values[-1][0] if values else None,
            state_mnw_mhw="commented" if item.comment else item.state,
            history_reconciled_from=now - timedelta(hours=HOURS),
            history_reconciled_until=now,
            history_checked_at=now,
            last_success_at=now,
        )
        Measurement.objects.bulk_create(
            Measurement(
                time_series=series,
                measured_at=at,
                value=value,
                first_received_at=now,
                last_changed_at=now,
            )
            for at, value in values
        )
        ReferenceValue.objects.bulk_create(
            ReferenceValue(
                time_series=series,
                code=code,
                name=f"{code} (fiktiv)",
                unit="cm",
                value=value,
                validity={},
                fingerprint=code,
                first_seen_at=now,
            )
            for code, value in _references(item)
        )
    for job in ImportRun.Job.values:
        ImportRun.objects.create(
            source=source,
            job=job,
            status=ImportRun.Status.SUCCEEDED,
            started_at=now,
            finished_at=now,
            counts={"demo": len(STATIONS)},
        )
    cache.invalidate()
    return len(STATIONS)
