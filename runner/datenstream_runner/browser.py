"""Chromium auf virtuellem Bildschirm mit Rückmeldung aus der Seite."""

import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

# Die Videoansicht zählt im Seitentitel weiter, solange sie arbeitet.
TITLE = re.compile(r"datenstream:(loading|ready|stale):(\d+)")
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def display_command(display: int, width: int, height: int) -> list[str]:
    return [
        "Xvfb", f":{display}", "-screen", "0", f"{width}x{height}x24",
        "-nolisten", "tcp", "-noreset", "-dpi", "96",
    ]  # fmt: skip


def browser_command(url: str, profile: Path, width: int, height: int) -> list[str]:
    host = urlsplit(url).hostname
    return [
        "chromium",
        # Die Chromium-Sandbox braucht Rechte, die dieser Container bewusst nicht hat. Dafür
        # lädt der Browser nur die eigene Anzeige: Alle anderen Hosts sind nicht auflösbar.
        "--no-sandbox",
        f"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE {host}, EXCLUDE 127.0.0.1",
        "--kiosk", "--no-first-run", "--no-default-browser-check", "--incognito",
        f"--window-size={width},{height}", "--window-position=0,0",
        "--force-device-scale-factor=1", "--hide-scrollbars", "--lang=de",
        f"--user-data-dir={profile}", "--remote-debugging-port=0",
        "--remote-debugging-address=127.0.0.1",
        # Ohne Grafikkarte zeichnet SwiftShader die WebGL-Karte auf der CPU.
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--disable-background-networking", "--disable-component-update", "--disable-sync",
        "--disable-default-apps", "--disable-extensions", "--disable-translate",
        "--disable-features=Translate,MediaRouter,OptimizationHints",
        "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows", "--disable-dev-shm-usage",
        "--disable-breakpad", "--disable-crash-reporter", "--password-store=basic",
        "--mute-audio", "--autoplay-policy=user-gesture-required",
        url,
    ]  # fmt: skip


class PageWatch:
    """Liest den Seitentitel über die nur lokal erreichbare Diagnoseschnittstelle."""

    def __init__(self, profile: Path):
        self._port_file = profile / "DevToolsActivePort"
        self._beat: str | None = None
        self._changed = time.monotonic()
        self.state = "starting"

    def poll(self) -> None:
        match = TITLE.fullmatch(self._title())
        if match and match.group(2) != self._beat:
            self._beat, self._changed = match.group(2), time.monotonic()
            self.state = match.group(1)

    def _title(self) -> str:
        try:
            port = int(self._port_file.read_text().splitlines()[0])
            with _opener.open(f"http://127.0.0.1:{port}/json/list", timeout=3) as response:
                pages = json.load(response)
        except (OSError, ValueError, IndexError):
            return ""
        return next((page.get("title", "") for page in pages if page.get("type") == "page"), "")

    @property
    def age(self) -> float:
        """Sekunden seit dem letzten Lebenszeichen der Seite."""
        return time.monotonic() - self._changed
