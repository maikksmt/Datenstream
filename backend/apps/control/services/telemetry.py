"""Betriebskennzahlen aus tatsächlich messbaren Quellen. Unbekanntes bleibt None."""

import os
import time
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import redis
from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.utils import timezone

from apps.datasources.models import Heartbeat, ImportRun
from apps.hydrology.models import Station
from apps.hydrology.services.sources import visible_source_slug

from ..models import MetricSample

ZONE = ZoneInfo("Europe/Berlin")
SAMPLE_EVERY = timedelta(minutes=5)
TABLES = {
    "measurements": "hydrology_measurement",
    "revisions": "hydrology_measurementrevision",
    "hourly": "hydrology_hourlyaggregate",
    "daily": "hydrology_dailyaggregate",
    "imports": "datasources_importrun",
    "events": "streams_streamevent",
}


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text()
    except OSError:
        return None


def _number(text: str | None) -> int | None:
    try:
        return int(text.strip()) if text else None
    except ValueError:  # "max" bedeutet unbegrenzt
        return None


def host() -> dict:
    """Werte des Rechners. /proc zeigt im Container Speicher und Last des Hosts."""
    memory = {}
    for line in (_read("/proc/meminfo") or "").splitlines():
        name, _, value = line.partition(":")
        if value.strip().endswith("kB"):
            memory[name] = int(value.split()[0]) * 1024
    try:
        load = os.getloadavg()[0]
    except OSError:
        load = None
    try:
        disk = os.statvfs("/")
        disk_total, disk_free = disk.f_blocks * disk.f_frsize, disk.f_bavail * disk.f_frsize
    except OSError:
        disk_total = disk_free = None
    return {
        "cpu_count": os.cpu_count(),
        "load_1m": load,
        "memory_total": memory.get("MemTotal"),
        "memory_available": memory.get("MemAvailable"),
        "disk_total": disk_total,
        "disk_free": disk_free,
    }


def _cpu_seconds() -> float | None:
    for line in (_read("/sys/fs/cgroup/cpu.stat") or "").splitlines():
        if line.startswith("usage_usec"):
            return int(line.split()[1]) / 1e6
    old = _number(_read("/sys/fs/cgroup/cpuacct/cpuacct.usage"))
    return None if old is None else old / 1e9


def container(interval: float = 0.2) -> dict:
    """Verbrauch des eigenen Containers aus den Kontrollgruppen."""
    before, started = _cpu_seconds(), time.monotonic()
    percent = None
    if before is not None:
        time.sleep(interval)
        after = _cpu_seconds()
        if after is not None:
            percent = round((after - before) / (time.monotonic() - started) * 100, 1)
    memory = _number(
        _read("/sys/fs/cgroup/memory.current")
        or _read("/sys/fs/cgroup/memory/memory.usage_in_bytes")
    )
    limit = _number(_read("/sys/fs/cgroup/memory.max"))
    return {"cpu_percent": percent, "memory_bytes": memory, "memory_limit": limit}


def database() -> dict:
    sizes = {}
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        total = cursor.fetchone()[0]
        for key, table in TABLES.items():
            cursor.execute(
                "SELECT pg_table_size(c.oid), pg_indexes_size(c.oid), "
                " CASE WHEN c.reltuples < 1 THEN coalesce(s.n_live_tup, -1)"
                " ELSE c.reltuples::bigint END,"
                " s.n_dead_tup FROM pg_class c"
                " LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid WHERE c.oid = %s::regclass",
                [table],
            )
            data, index, rows, dead = cursor.fetchone()
            sizes[key] = {
                "table_bytes": data,
                "index_bytes": index,
                # -1: noch nie analysiert
                "rows_estimate": rows if rows >= 0 else None,
                "dead_rows": dead,
            }
    return {"total_bytes": total, "tables": sizes}


def broker() -> dict:
    """Erreichbarkeit und Rückstau der Warteschlangen."""
    result = {"reachable": False, "queued": None}
    if not settings.CELERY_BROKER_URL.startswith("redis"):
        return result
    client = redis.Redis.from_url(
        settings.CELERY_BROKER_URL, socket_connect_timeout=1, socket_timeout=1
    )
    try:
        result["queued"] = {name: client.llen(name) for name in ("celery", "control")}
        result["reachable"] = True
    except (redis.RedisError, OSError):
        pass
    finally:
        client.close()
    return result


def heartbeats(now) -> dict:
    rows = dict(Heartbeat.objects.values_list("name", "beat_at"))
    return {
        name: {"at": rows.get(name), "ok": bool(rows.get(name) and now - rows[name] < limit)}
        for name, limit in (
            ("beat", timedelta(minutes=3)),
            ("worker", timedelta(minutes=3)),
            ("control_worker", timedelta(minutes=3)),
        )
    }


def counts() -> dict:
    slug = visible_source_slug()
    since = timezone.now() - timedelta(hours=24)
    runs = ImportRun.objects.filter(source__slug=slug, started_at__gte=since).aggregate(
        total=Count("id"),
        failed=Count("id", filter=Q(status__in=("failed", "interrupted"))),
        partial=Count("id", filter=Q(status="partial")),
        running=Count("id", filter=Q(status="running")),
    )
    return {
        "stations": Station.objects.filter(source__slug=slug, active=True).count(),
        "imports_24h": runs,
    }


def sample(now=None) -> MetricSample | None:
    """Höchstens alle fünf Minuten; läuft im Steuerungs-Worker."""
    now = now or timezone.now()
    last = MetricSample.objects.first()
    if last and now - last.at < SAMPLE_EVERY - timedelta(seconds=15):
        return None
    today = now.astimezone(ZONE).date()
    first_today = (
        not MetricSample.objects.filter(daily=True, at__gte=now - timedelta(hours=26))
        .filter(at__date=today)
        .exists()
    )
    data = database()
    return MetricSample.objects.create(
        at=now,
        daily=first_today,
        values={
            "database_bytes": data["total_bytes"],
            "measurement_rows": data["tables"]["measurements"]["rows_estimate"],
            "host": host(),
            "container": container(),
        },
    )


def growth(now=None) -> dict:
    """Lineare Fortschreibung aus Tagesproben. Erst ab zwei Tagen Abstand aussagekräftig."""
    now = now or timezone.now()
    rows = list(
        MetricSample.objects.filter(daily=True, at__gte=now - timedelta(days=30))
        .order_by("at")
        .values_list("at", "values__database_bytes")
    )
    result = {
        "bytes_per_day": None,
        "bytes_in_365_days": None,
        "basis_days": 0.0,
        "samples": len(rows),
        "method": (
            "Differenz der ältesten und neuesten Tagesprobe der letzten 30 Tage, linear "
            "fortgeschrieben. Ohne Wirkung einer Aufbewahrungsfrist."
        ),
    }
    if len(rows) < 2:
        return result
    days = (rows[-1][0] - rows[0][0]) / timedelta(days=1)
    result["basis_days"] = round(days, 1)
    if days >= 2:
        per_day = (rows[-1][1] - rows[0][1]) / days
        result["bytes_per_day"] = int(per_day)
        result["bytes_in_365_days"] = int(rows[-1][1] + 365 * per_day) if per_day > 0 else None
    return result


def warnings(now, disk_minimum: float = 0.1) -> list[dict]:
    """Sichtbare Betriebswarnungen aus vorhandenen Messwerten."""
    result = []
    values = host()
    if values["disk_total"] and values["disk_free"] / values["disk_total"] < disk_minimum:
        result.append(
            {
                "key": "disk",
                "text": "Auf dem Docker-Host sind weniger als 10 % des Speicherplatzes frei.",
            }
        )
    beats = heartbeats(now)
    if not beats["beat"]["ok"]:
        result.append({"key": "beat", "text": "Der Zeitgeber (Beat) meldet sich nicht."})
    if not beats["worker"]["ok"]:
        result.append({"key": "worker", "text": "Der Import-Worker meldet sich nicht."})
    if not beats["control_worker"]["ok"]:
        result.append(
            {
                "key": "control_worker",
                "text": "Der Steuerungs-Worker meldet sich nicht. Zeitpläne und YouTube-Abgleich "
                "ruhen; Start und Stop lokaler Ausgaben funktionieren weiter.",
            }
        )
    return result
