"""Prozessgruppen starten, messen und sicher beenden."""

import contextlib
import os
import signal
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

TICKS = os.sysconf("SC_CLK_TCK")
SAFE_ENV = ("PATH", "LANG", "LC_ALL", "TZ")
KEPT_LINES, LINE_LENGTH = 60, 400


class Process:
    """Kindprozess mit eigener Sitzung, damit auch seine Nachfahren erfasst werden."""

    def __init__(self, name: str, args: list[str], *, env: dict, stdout=None):
        self.name = name
        # Begrenzt: Wochenlange Ausgaben dürfen weder Speicher noch /tmp füllen.
        self._lines: deque[str] = deque(maxlen=KEPT_LINES)
        # Das Runner-Token gehört nicht in die Umgebung von Browser und Encoder.
        environment = {key: os.environ[key] for key in SAFE_ENV if key in os.environ} | env
        self._child = subprocess.Popen(  # noqa: S603 - feste Programme, geprüfte Werte
            args,
            stdin=subprocess.DEVNULL,
            stdout=stdout or subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=environment,
            start_new_session=True,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    @property
    def pid(self) -> int:
        return self._child.pid

    @property
    def stdout(self):
        return self._child.stdout

    def _read(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            # Begrenzte Stücke: Auch eine Ausgabe ohne Zeilenende bleibt klein.
            while raw := self._child.stderr.readline(LINE_LENGTH):
                if line := raw.decode(errors="replace").strip():
                    self._lines.append(line)

    @property
    def last_line(self) -> str:
        if self.exit_code() is not None:
            self._reader.join(1)
        return self._lines[-1] if self._lines else ""

    def kill(self) -> None:
        """Beendet die ganze Gruppe sofort; aus jedem Thread aufrufbar."""
        self._signal(signal.SIGKILL)

    def exit_code(self) -> int | None:
        return self._child.poll()

    def _signal(self, number: int) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.pid, number)

    def stop(self, *, first: int = signal.SIGTERM, patience: float = 5) -> None:
        if self.exit_code() is None:
            self._signal(first)
            with contextlib.suppress(subprocess.TimeoutExpired):
                self._child.wait(patience)
        # Auch verwaiste Nachfahren der Gruppe enden sicher.
        self._signal(signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            self._child.wait(5)
        if self._child.stdout:
            self._child.stdout.close()
        self._reader.join(1)
        self._child.stderr.close()


def _sessions(sessions: set[int]):
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text().rpartition(")")[2].split()
        except OSError:
            continue
        if int(fields[3]) in sessions:
            yield entry, fields


class Usage:
    """CPU- und Speicherverbrauch mehrerer Prozesssitzungen."""

    def __init__(self):
        self._before: tuple[float, float] | None = None

    def measure(self, sessions: set[int]) -> dict[str, float | None]:
        ticks, memory = 0, 0
        for entry, fields in _sessions(sessions):
            ticks += int(fields[11]) + int(fields[12])
            with contextlib.suppress(OSError):
                for line in (entry / "smaps_rollup").read_text().splitlines():
                    if line.startswith("Pss:"):  # geteilte Seiten nur anteilig
                        memory += int(line.split()[1]) * 1024
        now, seconds = time.monotonic(), ticks / TICKS
        percent = None
        if self._before and now > self._before[0] and seconds >= self._before[1]:
            percent = round((seconds - self._before[1]) / (now - self._before[0]) * 100, 1)
        self._before = (now, seconds)
        return {"cpu_percent": percent, "memory_bytes": memory}
