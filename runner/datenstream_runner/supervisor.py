"""Hauptschleife: Istzustand melden, Sollzustand abholen, Sitzungen angleichen."""

import logging
import os
import shutil
import signal
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from . import VERSION, recordings
from .config import Config
from .control import Control, Superseded, Unreachable
from .session import Session

logger = logging.getLogger("runner")
FIRST_DISPLAY = 90
CLEAN_EVERY = 3600


class Supervisor:
    def __init__(self, config: Config, control: Control, *, session_class=Session):
        self.config, self.control, self._session_class = config, control, session_class
        self.instance, self.started_at = str(uuid.uuid4()), datetime.now(UTC).isoformat()
        self.sessions: dict[str, Session] = {}
        self.lease_seconds = 60
        self.superseded = False
        self._last_contact: float | None = None
        self._cleaned = 0.0
        self._stop = threading.Event()
        self._reachable = True
        self.alive = config.work / "alive"

    def run(self) -> None:
        shutil.rmtree(self.config.work, ignore_errors=True)
        self.config.work.mkdir(parents=True, exist_ok=True)
        # /tmp ist flüchtig; gleichzeitig startende Bildschirme sollen den Ordner vorfinden.
        sockets = Path("/tmp/.X11-unix")  # noqa: S108
        sockets.mkdir(exist_ok=True)
        sockets.chmod(0o1777)
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, lambda *_: self._stop.set())
        logger.info("Runner %s %s bereit", self.config.name, VERSION)
        while not self._stop.is_set():
            self.step()
            self._stop.wait(self.config.sync_seconds)
        # Die Steuerung entscheidet nach dem Neustart, ob eine Sitzung fortgesetzt wird.
        self._stop_all("Der Runner wird beendet", abort=False)

    def step(self) -> None:
        if self.superseded:
            return
        for session in self.sessions.values():
            if not session.is_alive() and session.phase not in ("stopped", "failed"):
                session.phase, session.error = "failed", "Die Sitzung wurde unerwartet beendet."
        reports = {key: session.report() for key, session in self.sessions.items()}
        try:
            answer = self.control.sync(
                {
                    "name": self.config.name,
                    "instance": self.instance,
                    "version": VERSION,
                    "started_at": self.started_at,
                    "capacity": self.config.capacity,
                    "accepting": len(self.sessions) < self.config.capacity,
                    "metrics": self.metrics(),
                    "runs": list(reports.values()),
                }
            )
        except Superseded:
            logger.error("Eine jüngere Instanz von %s ist aktiv; dieser Runner ruht.",
                         self.config.name)  # fmt: skip
            self.superseded = True
            self._stop_all("Abgelöst durch eine jüngere Instanz", abort=True)
            return
        except Unreachable as exc:
            self._lost_contact(exc)
            return
        if not self._reachable:
            logger.info("Steuerung wieder erreichbar")
        self._reachable = True
        self._last_contact = time.monotonic()
        self.alive.touch()
        self.lease_seconds = answer["lease_seconds"]
        for key, report in reports.items():
            self.sessions[key].acknowledge(report)
            if report["phase"] in ("stopped", "failed"):
                self.sessions.pop(key).join(5)
        self._reconcile(answer["runs"])
        self._clean_recordings(answer["artifact_days"])

    def _lost_contact(self, exc: Exception) -> None:
        if self._reachable:
            logger.warning("%s", exc)
        self._reachable = False
        # Selbstabschaltung: Die Steuerung vergibt die Sitzung nach Ablauf der Lease neu.
        if self._last_contact and time.monotonic() - self._last_contact > self.lease_seconds:
            self._stop_all("Keine Verbindung zur Steuerung", abort=True)
            self.sessions.clear()

    def _reconcile(self, wanted: list[dict]) -> None:
        leases = {row["id"]: row for row in wanted}
        for run_id, session in self.sessions.items():
            row = leases.get(run_id)
            if row is None or row["lease"] != session.lease:
                session.request_stop()
            else:
                session.wanted_epoch = max(session.wanted_epoch, row["epoch"])
                session.paused = bool(row.get("paused"))
        used = {session.display for session in self.sessions.values()}
        for run_id, row in leases.items():
            if run_id in self.sessions:
                continue
            display = next(n for n in range(FIRST_DISPLAY, FIRST_DISPLAY + 99) if n not in used)
            used.add(display)
            session = self._session_class(
                self.config, self.control, run_id, row["lease"], row["epoch"], display
            )
            session.paused = bool(row.get("paused"))
            self.sessions[run_id] = session
            session.start()
            logger.info("Sitzung %s beginnt", run_id)

    def _stop_all(self, reason: str, *, abort: bool) -> None:
        if self.sessions:
            logger.warning("%s: %d Sitzung(en) werden beendet", reason, len(self.sessions))
        for session in self.sessions.values():
            session.request_stop(abort=abort)
        for session in self.sessions.values():
            session.join(20)

    def _clean_recordings(self, days: int) -> None:
        if time.monotonic() - self._cleaned < CLEAN_EVERY and self._cleaned:
            return
        self._cleaned = time.monotonic()
        busy = {session.key for session in self.sessions.values()} | set(self.sessions)
        try:
            removed = recordings.clean_up(
                self.config.recordings,
                days=days,
                max_bytes=self.config.recordings_max_bytes,
                busy=busy,
            )
        except OSError as exc:
            logger.warning("Aufräumen der Testaufnahmen: %s", type(exc).__name__)
            return
        if removed:
            logger.info("%d alte Testaufnahmen gelöscht", removed)

    def metrics(self) -> dict:
        result: dict[str, float | None] = {
            "cpu_count": os.cpu_count(),
            "load_1m": os.getloadavg()[0],
        }
        for name, paths in {
            "memory_bytes": ("memory.current", "memory/memory.usage_in_bytes"),
            "memory_limit": ("memory.max",),
        }.items():
            result[name] = next(filter(None, map(_number, paths)), None)
        try:
            disk = shutil.disk_usage(self.config.recordings)
            result |= {"recordings_free_bytes": disk.free}
        except OSError:
            pass
        return result


def _number(name: str) -> int | None:
    try:
        return int((Path("/sys/fs/cgroup") / name).read_text())
    except (OSError, ValueError):  # "max" bedeutet unbegrenzt
        return None


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = Config.from_environment()
    Supervisor(config, Control(config.control_url, config.token)).run()
