#!/usr/bin/env python3
"""Prüft die Videopipeline eines laufenden lokalen Stacks über die echte Steuerung.

Startet lokale Tests für alle genannten Profile gleichzeitig, misst Encoder und Runner,
stoppt sie und wertet die am Testziel gespeicherten Aufnahmen aus. Kein Zugriff auf
YouTube. Anmeldung über CONTROL_USER und CONTROL_PASSWORD.
"""

import argparse
import http.cookiejar
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        jar = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), jar)
        self._csrf = ""

    def raw(self, method: str, path: str, body=None) -> bytes:
        request = urllib.request.Request(  # noqa: S310 - selbst angegebene Adresse
            f"{self.base}/api/control/{path}",
            data=None if body is None else json.dumps(body).encode(),
            method=method,
            headers={
                "Content-Type": "application/json",
                "X-CSRFToken": self._csrf,
                # Über HTTPS verlangt Django die Herkunft, wie Browser sie senden.
                "Origin": self.base,
            },
        )
        try:
            with self._opener.open(request, timeout=20) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise SystemExit(f"{method} {path}: HTTP {exc.code} {exc.read()[:300]!r}") from exc

    def call(self, method: str, path: str, body=None):
        return json.loads(self.raw(method, path, body) or b"null")

    def login(self) -> None:
        self._csrf = self.call("GET", "session/")["csrf_token"]
        data = {"username": os.environ["CONTROL_USER"], "password": os.environ["CONTROL_PASSWORD"]}
        self._csrf = self.call("POST", "login/", data)["csrf_token"]


def wait(what: str, check, timeout: float):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (value := check()) is not None:
            return value
        time.sleep(1)
    raise SystemExit(f"Zeitüberschreitung: {what}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://localhost:8081")
    parser.add_argument("--seconds", type=int, default=20, help="Messdauer")
    parser.add_argument("--images", type=Path, help="Ordner für Standbilder aus dem Encoder")
    parser.add_argument("profiles", nargs="*", default=["pegel-deutschland", "pegel-rhein"])
    args = parser.parse_args()
    api = Api(args.base)
    api.login()
    known = {row["slug"]: row["id"] for row in api.call("GET", "profiles/")["results"]}
    wanted = {slug: known[slug] for slug in args.profiles}
    runs = {}
    for slug, profile in wanted.items():
        body = {"kind": "local_test", "key": str(uuid.uuid4())}
        runs[slug] = api.call("POST", f"profiles/{profile}/start/", body)["run_id"]

    def all_running():
        rows = {slug: api.call("GET", f"runs/{run}/") for slug, run in runs.items()}
        if failed := [slug for slug, row in rows.items() if not row["active"]]:
            raise SystemExit(f"Nicht gestartet: {failed}: {rows[failed[0]]['error']}")
        return rows if all(row["state"] == "running" for row in rows.values()) else None

    begin = time.monotonic()
    wait("Start der Encoder", all_running, 150)
    print(f"{len(runs)} Encoder senden nach {time.monotonic() - begin:.0f} s")
    samples: dict[str, list] = {slug: [] for slug in runs}
    end = time.monotonic() + args.seconds
    while time.monotonic() < end:
        time.sleep(3)
        for slug, run in runs.items():
            row = api.call("GET", f"runs/{run}/")
            samples[slug].append({**row["metrics"], "restarts": row["encoder_restarts"]})
    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
        for slug, run in runs.items():
            (args.images / f"{slug}.jpg").write_bytes(api.raw("GET", f"runs/{run}/image/"))
    for profile in wanted.values():
        api.call("POST", f"profiles/{profile}/stop/", {"key": str(uuid.uuid4())})

    def all_ended():
        rows = {slug: api.call("GET", f"runs/{run}/") for slug, run in runs.items()}
        return None if any(row["active"] for row in rows.values()) else rows

    result = {}
    for slug, row in wait("Ende der Sitzungen", all_ended, 90).items():
        rows = [item for item in samples[slug] if item.get("fps")]

        def values(name, rows=rows):
            return [item[name] for item in rows if item.get(name) is not None]

        result[slug] = {
            "state": row["state"],
            "restarts": rows[-1]["restarts"] if rows else None,
            "fps_median": statistics.median(values("fps") or [0]),
            "speed_min": min(values("speed") or [0]),
            "dropped_frames": max(values("dropped_frames") or [0]),
            "duplicated_frames": max(values("duplicated_frames") or [0]),
            "cpu_percent_median": statistics.median(values("cpu_percent") or [0]),
            "memory_mb_max": round(max(values("memory_bytes") or [0]) / 1e6),
            "probe": row["probe"],
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    good = all(r["state"] == "ended" and (r["probe"] or {}).get("ok") for r in result.values())
    print("Bestanden" if good else "Nicht bestanden", file=sys.stderr)
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
