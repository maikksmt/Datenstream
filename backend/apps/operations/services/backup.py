"""Sicherung der Datenbank: Archiv, verschlüsselte Kopie außerhalb des Servers, Restore-Probe.

Läuft in einem eigenen Container. Eine Sicherung gilt erst dann als geprüft, wenn sie in
eine leere, eigene Datenbank eingespielt und mit dem gesicherten Stand verglichen wurde.
"""

import contextlib
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from psycopg import sql

from ..models import BackupRun

logger = logging.getLogger(__name__)
State = BackupRun.State
ZONE = ZoneInfo("Europe/Berlin")
# Mindestens diese Tabellen müssen im Archiv stehen und beim Restore übereinstimmen.
TABLES = (
    "hydrology_station",
    "hydrology_measurement",
    "hydrology_dailyaggregate",
    "streams_streamprofile",
    "auth_user",
)
CHECK_PREFIX = "backup_check_"
SPARE_BYTES = 1 << 30
COMMAND_LIMIT = 4 * 3600
NO_REPOSITORY = 10  # Rückgabewert von restic
LOCK = 7215001  # Advisory Lock: höchstens eine Sicherung zugleich
SECRETS = ("POSTGRES_PASSWORD", "RESTIC_PASSWORD", "AWS_SECRET_ACCESS_KEY", "AWS_ACCESS_KEY_ID")


class BackupFailed(Exception):
    """Text ohne Zugangsdaten, für Oberfläche und Meldung bestimmt."""


def _clean(text: str) -> str:
    for name in SECRETS:
        if value := os.environ.get(name):
            text = text.replace(value, "***")
    return re.sub(r"//[^/@\s]+@", "//***@", text)


def _run(args: list[str], *, allowed=(0,), stdout=subprocess.PIPE) -> subprocess.CompletedProcess:
    database = connection.settings_dict
    env = os.environ | {
        "PGHOST": database["HOST"],
        "PGPORT": str(database["PORT"]),
        "PGUSER": database["USER"],
        "PGPASSWORD": database["PASSWORD"],
    }
    try:
        result = subprocess.run(  # noqa: S603 - feste Programme, keine Eingaben aus der Oberfläche
            args,
            env=env,
            stdout=stdout,
            stderr=subprocess.PIPE,
            timeout=COMMAND_LIMIT,
            umask=0o077,  # Archive enthalten Zugangsdaten und Konten.
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BackupFailed(f"{args[0]}: {type(exc).__name__}") from exc
    if result.returncode not in allowed:
        lines = result.stderr.decode(errors="replace").strip().splitlines() or ["ohne Meldung"]
        raise BackupFailed(_clean(f"{args[0]} (Code {result.returncode}): {lines[-1]}")[:300])
    return result


# --- Zeitplan ---------------------------------------------------------------------


def due(now: datetime) -> bool:
    """Täglich zur eingestellten Zeit; nach Ausfall sofort. Fehlschlag: neuer Versuch je Stunde."""
    local = now.astimezone(ZONE)
    hour, minute = map(int, settings.BACKUP["TIME"].split(":"))
    slot = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot > local:
        slot -= timedelta(days=1)
    if BackupRun.objects.filter(state=State.SUCCEEDED, started_at__gte=slot).exists():
        return False
    return not BackupRun.objects.filter(
        state=State.FAILED, started_at__gte=max(slot, now - timedelta(hours=1))
    ).exists()


def request(user) -> bool:
    """Merkt eine Sicherung vor; ausführen kann sie nur der eigene Container."""
    try:
        with transaction.atomic():
            BackupRun.objects.create(requested_by=user)
        return True
    except IntegrityError:
        return False


def abandon() -> None:
    """Schließt Läufe, die ein Neustart von Container oder Datenbank abgebrochen hat."""
    BackupRun.objects.filter(state=State.RUNNING).update(
        state=State.FAILED, finished_at=timezone.now(), error="Durch Neustart abgebrochen."
    )


@contextlib.contextmanager
def exclusive(*, wait: bool):
    """Die Sperre endet spätestens mit der Verbindung, auch nach einem Absturz."""
    with connection.cursor() as cursor:
        if wait:
            cursor.execute("SELECT pg_advisory_lock(%s)", [LOCK])
            got = True
        else:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [LOCK])
            got = cursor.fetchone()[0]
    try:
        yield got
    finally:
        if got and connection.is_usable():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK])


def step(now: datetime | None = None) -> BackupRun | None:
    with exclusive(wait=False) as free:
        if not free:
            return None
        # Mit der Sperre in der Hand kann kein anderer Lauf aktiv sein.
        abandon()
        now = now or timezone.now()
        row = BackupRun.objects.filter(state=State.REQUESTED).first()
        if row is None:
            if not due(now):
                return None
            row = BackupRun()
        return execute(row, now)


def run_now(*, verify: bool = False) -> BackupRun:
    """Sofortige Sicherung von der Kommandozeile; wartet auf einen laufenden Vorgang."""
    with exclusive(wait=True):
        abandon()
        return execute(BackupRun(), timezone.now(), verify=verify)


# --- Ablauf -----------------------------------------------------------------------


def execute(row: BackupRun, now: datetime, *, verify: bool = False) -> BackupRun:
    row.state, row.started_at = State.RUNNING, now
    row.save()
    try:
        # Vor und nach dem Archiv aufräumen, unabhängig davon, ob die weiteren Schritte
        # gelingen: Sonst füllte ein nicht erreichbares externes Ziel den Datenträger.
        _rotate(settings.BACKUP["KEEP_LOCAL"])
        path = _dump(row, now)
        _rotate(settings.BACKUP["KEEP_LOCAL"])
        row.save()
        external = bool(settings.BACKUP["REPOSITORY"])
        if external:
            _upload(path)
            row.external_at = timezone.now()
            row.save()
        if verify or _verification_due(now, external):
            _verify(row, path, external)
            row.verified_at = timezone.now()
            row.verified_from = "external" if external else "local"
        row.state = State.SUCCEEDED
    except BackupFailed as exc:
        row.state, row.error = State.FAILED, str(exc)[:300]
    except Exception as exc:
        logger.exception("Sicherung abgebrochen")
        row.state, row.error = State.FAILED, f"Interner Fehler ({type(exc).__name__})."
    row.finished_at = timezone.now()
    row.save()
    level = logging.INFO if row.state == State.SUCCEEDED else logging.ERROR
    logger.log(level, "%s: %s %s", row, row.get_state_display(), row.error)
    return row


def _database_size() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        return cursor.fetchone()[0]


def _count(cursor, table: str) -> int:
    cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table)))
    return cursor.fetchone()[0]


def _connect(name: str, **options):
    database = connection.settings_dict
    return psycopg.connect(
        dbname=name,
        host=database["HOST"],
        port=database["PORT"],
        user=database["USER"],
        password=database["PASSWORD"],
        connect_timeout=10,
        **options,
    )


def _dump(row: BackupRun, now: datetime) -> Path:
    folder = Path(settings.BACKUP["DIR"])
    if shutil.disk_usage(folder).free < _database_size() // 2 + SPARE_BYTES:
        raise BackupFailed("Zu wenig freier Speicherplatz für eine Sicherung.")
    row.file = f"datenstream-{now.astimezone(ZoneInfo('UTC')):%Y%m%dT%H%M%SZ}.dump"
    path, partial = folder / row.file, folder / f"{row.file}.partial"
    for rest in folder.glob("datenstream-*.partial"):
        rest.unlink()
    try:
        # Derselbe Schnappschuss für Zählung und Archiv, auch während Importe laufen.
        with _connect(connection.settings_dict["NAME"]) as snapshot, snapshot.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cursor.execute("SELECT pg_export_snapshot()")
            name = cursor.fetchone()[0]
            row.counts = {table: _count(cursor, table) for table in TABLES}
            _run([
                "pg_dump", "--format=custom", f"--snapshot={name}", f"--file={partial}",
                connection.settings_dict["NAME"],
            ])  # fmt: skip
        listing = _run(["pg_restore", "--list", str(partial)]).stdout.decode(errors="replace")
        missing = [table for table in TABLES if f"TABLE DATA public {table} " not in listing]
        if missing:
            raise BackupFailed(f"Im Archiv fehlen Tabellen: {', '.join(missing)}.")
        partial.rename(path)
    finally:
        partial.unlink(missing_ok=True)
    row.size_bytes = path.stat().st_size
    return path


def _upload(path: Path) -> None:
    if _run(["restic", "cat", "config"], allowed=(0, NO_REPOSITORY)).returncode == NO_REPOSITORY:
        _run(["restic", "init"])
    _run(["restic", "unlock"])  # entfernt nur verwaiste Sperren
    _run(["restic", "backup", "--host=datenstream", "--tag=datenbank", str(path)])
    _run([
        "restic", "forget", "--host=datenstream", "--tag=datenbank", "--group-by=host,tags",
        *(f"--keep-{period}={count}" for period, count in settings.BACKUP["KEEP"].items()),
        "--prune",
    ])  # fmt: skip


def _verification_due(now: datetime, external: bool) -> bool:
    since = now - timedelta(days=settings.BACKUP["VERIFY_DAYS"]) + timedelta(hours=1)
    rows = BackupRun.objects.filter(state=State.SUCCEEDED, verified_at__gte=since)
    # Eine Probe der lokalen Datei belegt nicht, dass auch die externe Kopie lesbar ist.
    return not (rows.filter(verified_from="external") if external else rows).exists()


def _drop(cursor, name: str) -> None:
    if not name.startswith(CHECK_PREFIX):  # nie eine andere Datenbank
        raise BackupFailed("Unzulässiger Name der Prüfdatenbank.")
    cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def _verify(row: BackupRun, path: Path, external: bool) -> None:
    folder = Path(settings.BACKUP["DIR"])
    source = path
    fetched = folder / "probe.dump"
    name = f"{CHECK_PREFIX}{row.pk}"
    # Die Probe braucht eine zweite Datenbank samt WAL; die echte darf nie in Platznot geraten.
    needed = 2 * _database_size() + path.stat().st_size + SPARE_BYTES
    if shutil.disk_usage(folder).free < needed:
        raise BackupFailed("Zu wenig freier Speicherplatz für die Restore-Probe.")
    with _connect("postgres", autocommit=True) as admin, admin.cursor() as cursor:
        cursor.execute(
            "SELECT datname FROM pg_database WHERE datname LIKE %s", [CHECK_PREFIX + "%"]
        )
        for (rest,) in cursor.fetchall():
            _drop(cursor, rest)
        try:
            if external:
                _run(["restic", "check"])
                with fetched.open("wb") as target:
                    _run(
                        ["restic", "dump", "--host=datenstream", "latest", str(path)],
                        stdout=target,
                    )
                source = fetched
            cursor.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name))
            )
            _run(["pg_restore", "--no-owner", "--exit-on-error", f"--dbname={name}", str(source)])
            with _connect(name) as restored, restored.cursor() as check:
                found = {table: _count(check, table) for table in TABLES}
            if found != row.counts:
                raise BackupFailed("Die Restore-Probe weicht vom gesicherten Stand ab.")
        finally:
            _drop(cursor, name)
            fetched.unlink(missing_ok=True)


def _rotate(keep: int) -> None:
    """Löscht nur eigene ältere Archive in diesem Ordner."""
    files = sorted(Path(settings.BACKUP["DIR"]).glob("datenstream-*Z.dump"), reverse=True)
    for file in files[keep:]:
        file.unlink()
