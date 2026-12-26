"""Eine Sendesitzung: Bildschirm, Browser und Encoder mit begrenzten Neustarts."""

import contextlib
import shutil
import signal
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from . import browser, encoder, recordings
from .config import Config
from .control import Control, NotLeased, Unreachable
from .processes import Process, Usage
from .redact import clean
from .relay import Relay

SPEC_TIMEOUT = 30
PAGE_START_TIMEOUT = 90
PAGE_FROZEN_AFTER = 45
PAGE_BROKEN_AFTER = 30
ENCODER_START_TIMEOUT = 40
ENCODER_STALLED_AFTER = 20
RESTART_WINDOW = 3600
# Wartezeiten 5, 10, 20 … höchstens 300 s: überbrücken auch eine längere Netzstörung.
FIRST_PAUSE, LONGEST_PAUSE = 5, 300
# Gilt nur, bis der erste Auftrag mit der eingestellten Grenze geladen ist.
RESTARTS_BEFORE_SPEC = 3
PREVIEW = "Vorschau"


class Failure(Exception):
    """Ausfall eines Bausteins; führt innerhalb der Grenze zu einem Neustart."""


class Restart(Exception):
    """Gewünschter Neustart mit neuen Videoeinstellungen; zählt nicht als Ausfall."""


class Session(threading.Thread):
    def __init__(self, config: Config, control: Control, run_id: str, lease: str, epoch: int,
                 display: int):  # fmt: skip
        super().__init__(name=f"run-{run_id[:8]}", daemon=True)
        self.config, self.control = config, control
        self.run_id, self.lease, self.display = run_id, lease, display
        self.wanted_epoch, self.paused = epoch, False
        self.phase, self.epoch, self.restarts, self.error = "starting", 0, 0, ""
        self.metrics: dict = {}
        self.probe: dict | None = None
        self.key = ""
        self._events: deque = deque(maxlen=200)
        self._halt = threading.Event()
        self._abort = False
        self._lock = threading.Lock()
        self._folder = config.work / run_id
        self._processes: list[Process] = []
        self._relay: Relay | None = None
        self._secrets: tuple[str, ...] = (config.token,)
        self._recorded, self._max_restarts = False, RESTARTS_BEFORE_SPEC

    # --- Schnittstelle für den Aufseher ------------------------------------------------

    def request_stop(self, *, abort: bool = False) -> None:
        """abort beendet sofort: Ohne gültige Lease darf nichts weitersenden."""
        self._abort = self._abort or abort
        self._halt.set()
        if abort:
            # Nicht auf den Ablauf warten: Er könnte gerade in einem Netzaufruf stehen.
            for process in list(self._processes):
                process.kill()

    def event(self, level: str, source: str, message: str) -> None:
        with self._lock:
            text = clean(message, self._secrets)
            self._events.append({"level": level, "source": source, "message": text or "–"})

    def report(self) -> dict:
        with self._lock:
            events = list(self._events)[:50]
        return {
            "id": self.run_id,
            "lease": self.lease,
            "phase": self.phase,
            "epoch": self.epoch,
            "restarts": self.restarts,
            "error": self.error,
            "metrics": self.metrics,
            "probe": self.probe,
            "events": events,
        }

    def acknowledge(self, report: dict) -> None:
        """Erst nach bestätigter Übertragung gelten Ereignisse als zugestellt."""
        with self._lock:
            for _ in report["events"]:
                self._events.popleft()

    # --- Ablauf -------------------------------------------------------------------------

    def run(self) -> None:
        final = "failed"
        try:
            final = self._supervise()
        except NotLeased:
            final = "stopped"
        except encoder.InvalidSpec as exc:
            self.error = str(exc)
        except Exception as exc:  # Der Aufseher und andere Sitzungen laufen weiter.
            self.error = f"Interner Fehler des Runners ({type(exc).__name__})"
        finally:
            # Der Endzustand muss in jedem Fall gemeldet werden, sonst bliebe der Platz belegt.
            try:
                self._finish()
            except Exception as exc:
                self.event("warning", "runner", f"Aufräumen unvollständig: {type(exc).__name__}")
            finally:
                self.phase = final

    def _finish(self) -> None:
        self._tear_down()
        shutil.rmtree(self._folder, ignore_errors=True)
        if self._recorded and not self._abort:
            self.phase = "stopping"
            try:
                self.probe = self._probe_recording()
            except Exception as exc:  # Eine unlesbare Aufnahme beendet nur die Prüfung.
                self.event("warning", "aufnahme", f"Prüfung nicht möglich: {type(exc).__name__}")

    def _supervise(self) -> str:
        failures: deque = deque()
        while not self._halt.is_set():
            if self.paused:
                self._rest()
                continue
            self.phase = "starting"
            try:
                self._attempt()
                return "stopped"
            except Restart:
                self._tear_down()
                continue
            except Failure as exc:
                self._tear_down()
                now = time.monotonic()
                self.error = clean(str(exc), self._secrets)
                self.event("error", "encoder", self.error)
                while failures and now - failures[0] > RESTART_WINDOW:
                    failures.popleft()
                if len(failures) >= self._max_restarts:
                    self.error = f"{self.error} Grenze von {self._max_restarts} Neustarts erreicht."
                    return "failed"
                failures.append(now)
                self.restarts += 1
                pause = min(LONGEST_PAUSE, FIRST_PAUSE * 2 ** (len(failures) - 1))
                self.event("warning", "encoder", f"Neustart {self.restarts} in {pause} s")
                self._halt.wait(pause)
        return "stopped"

    def _rest(self) -> None:
        """Angehalten: Platz und Sitzung bleiben belegt, aber nichts wird gesendet."""
        self.phase, self.error, self.metrics = "paused", "", {}
        self.event("info", "encoder", "Encoder angehalten")
        while self.paused and not self._halt.wait(1):
            pass

    def _load_spec(self) -> dict:
        deadline = time.monotonic() + SPEC_TIMEOUT
        while True:
            try:
                return self.control.spec(self.run_id, self.lease)
            except Unreachable as exc:
                if time.monotonic() > deadline:
                    raise Failure("Die Steuerung liefert keinen Startauftrag.") from exc
                if self._halt.wait(3):
                    raise Restart from exc

    def _attempt(self) -> None:
        spec = self._load_spec()
        self._max_restarts = int(spec["max_restarts"])
        video = encoder.check_video(spec["video"])
        ingest = encoder.check_ingest(spec["ingest"], self.config.test_url)
        self.key = ingest.key
        self._secrets = (self.config.token, ingest.key)
        # Hat sich der Wunsch während des Abrufs geändert, gilt der abgerufene Stand.
        self.wanted_epoch = max(self.wanted_epoch, int(spec["epoch"]))
        self._video, epoch = video, int(spec["epoch"])
        shutil.rmtree(self._folder, ignore_errors=True)
        self._folder.mkdir(parents=True, mode=0o700)

        self._launch("Bildschirm", browser.display_command(self.display, video.width, video.height))
        socket = Path(f"/tmp/.X11-unix/X{self.display}")  # noqa: S108
        self._wait(socket.exists, 10, "Der virtuelle Bildschirm startet nicht.")
        profile = self._folder / "profile"
        url = f"{self.config.stage_origin}/stage/run/{self.run_id}/"
        self._launch("Browser", browser.browser_command(url, profile, video.width, video.height))
        page = browser.PageWatch(profile)

        def ready() -> bool:
            page.poll()
            return page.state in ("ready", "stale")

        self._wait(ready, PAGE_START_TIMEOUT, "Die Videoansicht wird nicht fertig.", pause=0.5)

        options, preview = self._folder / "ausgabe.ffpreset", self._folder / "preview.jpg"
        encoder.write_secret_options(options, ingest)
        output = ingest.url
        if ingest.relay:
            self._relay = Relay(*ingest.relay)
            path = ingest.url.split("/", 3)[3]
            output = f"rtmp://127.0.0.1:{self._relay.port}/{path}"
        process = self._launch(
            "Encoder",
            encoder.command(video, display=self.display, output=output, options=options),
            stdout=subprocess.PIPE,
        )
        progress = Progress(process.stdout)
        self._recorded = self._recorded or bool(spec["record"])
        self._wait(
            lambda: progress.values.get("frames", 0) > video.fps,
            ENCODER_START_TIMEOUT,
            "Der Encoder liefert keine Bilder.",
        )
        self.epoch, self.phase, self.error = epoch, "running", ""
        self.event("info", "encoder", f"Sendet {video.width}x{video.height} mit {video.fps} fps")
        self._launch(PREVIEW, encoder.preview_command(video, display=self.display, target=preview))
        self._watch(progress, page, preview, epoch)

    def _launch(self, name: str, args: list[str], stdout=None) -> Process:
        environment = {"DISPLAY": f":{self.display}", "HOME": str(self._folder)}
        process = Process(name, args, env=environment, stdout=stdout)
        self._processes.append(process)
        if self._abort:  # Der Abbruch kam, während der Prozess startete.
            process.kill()
        return process

    def _check_processes(self) -> None:
        for process in self._processes:
            code = process.exit_code()
            # Ohne Standbild läuft die Sendung weiter.
            if code is not None and process.name != PREVIEW:
                reason = self._relay.error if self._relay and self._relay.error else ""
                raise Failure(
                    f"{process.name} beendet (Code {code}). {reason or process.last_line}"
                )

    def _wait(self, condition, timeout: float, problem: str, pause: float = 0.1) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            self._check_processes()
            if time.monotonic() > deadline:
                raise Failure(problem)
            if self._halt.wait(pause) or self.paused:
                raise Restart  # Die Hauptschleife erkennt Stop und Anhalten.

    def _watch(self, progress, page, preview: Path, epoch: int) -> None:
        usage, sent, seen = Usage(), 0.0, page.state
        healthy_since = whole_since = time.monotonic()
        while not self._halt.wait(2):
            self._check_processes()
            if self.paused:
                raise Restart
            if self.wanted_epoch > epoch:
                self.event("info", "encoder", "Neustart mit gespeicherten Videoeinstellungen")
                raise Restart
            if progress.age > ENCODER_STALLED_AFTER:
                raise Failure("Der Encoder kommt nicht mehr voran.")
            page.poll()
            if page.age > PAGE_FROZEN_AFTER:
                raise Failure("Die Videoansicht reagiert nicht mehr.")
            if page.state != "broken":
                whole_since = time.monotonic()
            elif time.monotonic() - whole_since > PAGE_BROKEN_AFTER:
                raise Failure("Die Karte wird nicht mehr gezeichnet (WebGL ausgefallen).")
            if page.state != seen and page.state in ("ready", "stale"):
                seen = page.state
                text = (
                    "Die Videoansicht erhält wieder Daten"
                    if seen == "ready"
                    else "Die Videoansicht erreicht keine aktuellen Daten"
                )
                self.event("info" if seen == "ready" else "warning", "anzeige", text)
            self.metrics = {
                **progress.values,
                **usage.measure({process.pid for process in self._processes}),
                "bitrate_kbps": float(self._video.bitrate_kbps + encoder.AUDIO_KBPS),
                "page_age_seconds": round(page.age, 1),
                "uptime_seconds": round(time.monotonic() - healthy_since, 1),
            }
            sent = self._send_preview(preview, sent)

    def _send_preview(self, preview: Path, sent: float) -> float:
        try:
            modified = preview.stat().st_mtime
            if modified <= sent:
                return sent
            content = preview.read_bytes()
        except OSError:
            return sent
        with contextlib.suppress(Unreachable):
            self.control.image(self.run_id, self.lease, content)
        return modified

    def _tear_down(self) -> None:
        """Encoder zuerst: Ein geordnetes Ende schließt die Verbindung sauber ab."""
        for process in reversed(self._processes):
            is_encoder = process.name == "Encoder"
            process.stop(
                first=signal.SIGINT if is_encoder else signal.SIGTERM,
                patience=0 if self._abort else 8 if is_encoder else 3,
            )
        self._processes.clear()
        if self._relay:
            self._relay.close()
            self._relay = None
        for rest in (f"/tmp/.X{self.display}-lock", f"/tmp/.X11-unix/X{self.display}"):  # noqa: S108
            Path(rest).unlink(missing_ok=True)

    def _probe_recording(self) -> dict:
        time.sleep(2)  # Das Testziel schließt die Datei nach dem Verbindungsende.
        return recordings.probe(
            self.config.recordings,
            self.key,
            width=self._video.width,
            height=self._video.height,
            fps=self._video.fps,
        )


class Progress(threading.Thread):
    """Liest die Fortschrittsausgabe des Encoders fortlaufend."""

    def __init__(self, stream):
        super().__init__(daemon=True)
        self._stream = stream
        self.values: dict = {}
        self._recent: deque = deque(maxlen=6)
        self._changed = time.monotonic()
        self.start()

    @property
    def age(self) -> float:
        return time.monotonic() - self._changed

    def run(self) -> None:
        block: list[str] = []
        with contextlib.suppress(OSError, ValueError):
            for raw in self._stream:
                line = raw.decode(errors="replace")
                block.append(line)
                if line.startswith("progress="):
                    values = encoder.parse_progress(block)
                    if values.get("frames", 0) > self.values.get("frames", 0):
                        self._changed = time.monotonic()
                    self.values, block = self._with_current_rate(values), []

    def _with_current_rate(self, values: dict) -> dict:
        """FFmpeg mittelt seit dem Start; für den Betrieb zählen die letzten Sekunden."""
        self._recent.append((time.monotonic(), values.get("frames", 0), values.get("seconds", 0)))
        (begin, frames, position), (end, *last) = self._recent[0], self._recent[-1]
        if end - begin < 1:
            return values
        return values | {
            "fps": round((last[0] - frames) / (end - begin), 1),
            "speed": round((last[1] - position) / (end - begin), 2),
        }
