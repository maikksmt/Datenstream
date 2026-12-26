#!/usr/bin/env python3
"""Dauerlauftest: misst einen laufenden Produktions-Stack und wertet das Protokoll aus.

    scripts/soak_test.py start [--hours 24]    misst im Hintergrund weiter, auch nach dem Abmelden
    scripts/soak_test.py run --hours 0.1       misst im Vordergrund
    scripts/soak_test.py report DATEI          wertet aus; Rückgabewert 0 nur bei Bestehen

Der Test startet, stoppt und verändert nichts. Streams vorher im Control Center starten.
Nach einem Neustart des Rechners `start --resume DATEI` aufrufen; die Lücke bleibt sichtbar.
Benötigt nur Python und Docker. Enthält keine Zugangsdaten.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INTERVAL = 60
# Kriterien; bewusst hier festgelegt, damit ein Ergebnis nicht nachträglich passend wird.
MAX_GAP = 300  # Sekunden ohne Messung
MIN_READY = 0.995  # Anteil erreichbarer Messungen
MIN_VIDEO = 0.99  # Anteil der Streammessungen mit voller Bildrate
FPS_TOLERANCE = 0.95
MAX_MEMORY_GROWTH = 0.25  # letzter gegen zweiten Abschnitt des Laufs
MIN_DISK_FREE = 0.10
MIN_HEALTHY = 0.99  # Anteil der Messungen, in denen jeder Dienst da und gesund ist
MIN_UNDISTURBED = 0.95  # Anteil der Messungen ohne eine Störung aus FAULTS
FAULTS = ("data", "beat", "worker", "control_worker", "runner", "memory")
READY = (
    "import urllib.request as u; print(u.urlopen(u.Request('http://127.0.0.1:8000/health/ready/',"
    " headers={'Host': 'localhost'}), timeout=5).read().decode())"
)


def compose(*args: str, timeout: int = 50) -> str:
    result = subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode:
        lines = result.stderr.strip().splitlines() or ["ohne Meldung"]
        raise RuntimeError(lines[-1][:200])
    return result.stdout


def containers() -> dict:
    ids = compose("ps", "-q", "--all").split()
    if not ids:
        raise RuntimeError("Keine Container")
    template = (
        '{{index .Config.Labels "com.docker.compose.service"}}\t{{.RestartCount}}\t'
        "{{.State.StartedAt}}\t{{if not .State.Running}}beendet{{else if .State.Health}}{{.State.Health.Status}}{{end}}"
    )
    lines = subprocess.run(
        ["docker", "inspect", "-f", template, *ids],
        capture_output=True, text=True, timeout=20, check=True,
    ).stdout.splitlines()  # fmt: skip
    result = {}
    for line in lines:
        name, restarts, started, health = line.split("\t")
        if name in ("migrate", "demo-data"):  # enden planmäßig
            continue
        result[name] = {"restarts": int(restarts), "started": started, "health": health}
    stats = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.ID}}\t{{.CPUPerc}}\t{{.MemUsage}}\t"
         '{{.Name}}', *ids],
        capture_output=True, text=True, timeout=30, check=True,
    ).stdout.splitlines()  # fmt: skip
    for line in stats:
        _, cpu, memory, name = line.split("\t")
        service = next((key for key in result if f"-{key}-" in name), None)
        if service:
            result[service] |= {"cpu": float(cpu.strip("%")), "memory": size(memory.split("/")[0])}
    return result


def size(text: str) -> float:
    text = text.strip()
    for unit, factor in (("GiB", 2**30), ("MiB", 2**20), ("KiB", 2**10), ("B", 1)):
        if text.endswith(unit):
            return float(text.removesuffix(unit)) * factor
    raise ValueError(text)


def sample() -> dict:
    row: dict = {"at": datetime.now(UTC).isoformat()}
    for name, read in (
        ("containers", containers),
        ("app", lambda: json.loads(compose(
            "exec", "-T", "web", "python", "manage.py", "operations_sample"))),
        ("ready", lambda: json.loads(compose(
            "exec", "-T", "web", "python", "-c", READY))["status"] == "ok"),
    ):  # fmt: skip
        try:
            row[name] = read()
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            row[name] = None
            row.setdefault("errors", []).append(f"{name}: {type(exc).__name__} {exc}"[:200])
    return row


def measure(path: Path, hours: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        header = {"target_hours": hours, "started": datetime.now(UTC).isoformat()}
        path.write_text(json.dumps(header) + "\n")
    begin = datetime.fromisoformat(read(path)[0]["started"])
    while (datetime.now(UTC) - begin).total_seconds() < hours * 3600 + INTERVAL:
        tick = time.monotonic()
        with path.open("a") as target:
            target.write(json.dumps(sample()) + "\n")
        time.sleep(max(1, INTERVAL - (time.monotonic() - tick)))


def read(path: Path) -> tuple[dict, list[dict]]:
    lines = path.read_text().splitlines()
    rows = []
    for line in lines[1:]:
        try:
            rows.append(json.loads(line))
        except ValueError:  # beim Absturz halb geschriebene Zeile; zählt als Lücke
            continue
    return json.loads(lines[0]), rows


def video_ok(run: dict) -> bool:
    return run["state"] == "running" and (run["fps"] or 0) >= FPS_TOLERANCE * run["target_fps"]


def growth(values: list[float]) -> float | None:
    """Anstieg vom zweiten zum letzten Fünftel; der Anfang enthält das Aufwärmen."""
    part = len(values) // 5
    if part < 5:
        return None
    before = statistics.median(values[part : 2 * part])
    return statistics.median(values[-part:]) / before - 1 if before else None


def evaluate(header: dict, rows: list[dict]) -> tuple[bool, str]:
    times = [datetime.fromisoformat(row["at"]) for row in rows]
    hours = (times[-1] - times[0]).total_seconds() / 3600 if len(rows) > 1 else 0
    gaps = [
        (a, (b - a).total_seconds())
        for a, b in zip(times, times[1:], strict=False)
        if (b - a).total_seconds() > MAX_GAP
    ]
    ready = sum(row["ready"] is True for row in rows) / max(1, len(rows))
    apps = [row["app"] for row in rows if row["app"]]
    # Ohne Betriebsdaten ist unbekannt, ob Video floss; das zählt nicht als Erfolg.
    streaming = [
        (row, [run for run in row["app"]["runs"] if not run["paused"]] if row["app"] else None)
        for row in rows
    ]
    good = sum(bool(runs) and all(map(video_ok, runs)) for _, runs in streaming)
    video = good / max(1, len(rows))
    checks = [
        ("Laufzeit", hours >= header["target_hours"],
         f"{hours:.2f} h von {header['target_hours']} h"),
        ("Messlücken über 5 min", not gaps, f"{len(gaps)}"),
        ("Anwendung bereit", ready >= MIN_READY, f"{ready:.2%} von {len(rows)} Messungen"),
        ("Video mit voller Bildrate", video >= MIN_VIDEO, f"{video:.2%} der Messungen"),
    ]  # fmt: skip

    services: dict[str, list[dict]] = {}
    for row in rows:
        for name, item in (row["containers"] or {}).items():
            services.setdefault(name, []).append(item)
    restarts = {
        name: len({item["started"] for item in items}) - 1 for name, items in services.items()
    }
    checks.append(
        ("Containerneustarts", not any(restarts.values()),
         ", ".join(f"{k}: {v}" for k, v in restarts.items() if v) or "keine")
    )  # fmt: skip
    table = ["| Dienst | CPU Median | CPU Maximum | Speicher Median | Maximum | Anstieg |",
             "| --- | --- | --- | --- | --- | --- |"]  # fmt: skip
    leaks = []
    for name, items in sorted(services.items()):
        cpu = [item["cpu"] for item in items if "cpu" in item]
        memory = [item["memory"] / 2**20 for item in items if "memory" in item]
        if not cpu:
            continue
        rise = growth(memory)
        # Kleine Dienste schwanken um wenige MB; erst nennenswerter Zuwachs zählt.
        if rise and rise > MAX_MEMORY_GROWTH and max(memory) - memory[0] > 100:
            leaks.append(name)
        table.append(
            f"| {name} | {statistics.median(cpu):.0f} % | {max(cpu):.0f} % "
            f"| {statistics.median(memory):.0f} MB | {max(memory):.0f} MB "
            f"| {'zu kurz' if rise is None else f'{rise:+.0%}'} |"
        )
    known = {name for name, items in services.items() if items}
    healthy = sum(
        bool(row["containers"])
        and set(row["containers"]) >= known
        and all(item["health"] in ("healthy", "") for item in row["containers"].values())
        for row in rows
    ) / max(1, len(rows))
    checks.append(("Alle Dienste vorhanden und gesund", healthy >= MIN_HEALTHY, f"{healthy:.2%}"))
    faults = [
        [key for key in app["conditions"] if key in FAULTS or key.startswith(("stream:", "youtube:"))]
        for app in apps
    ]
    quiet = sum(not keys for keys in faults) / max(1, len(rows))
    seen = sorted({key for keys in faults for key in keys})
    checks.append(
        ("Betrieb ohne Störung", quiet >= MIN_UNDISTURBED,
         f"{quiet:.2%}" + (f", aufgetreten: {', '.join(seen)}" if seen else ""))
    )  # fmt: skip
    kinds = {run["kind"] for app in apps for run in app["runs"]}
    checks.append(("Kein anhaltender Speicherzuwachs", not leaks, ", ".join(leaks) or "keiner"))
    free = [
        app["host"]["disk_free"] / app["host"]["disk_total"]
        for app in apps
        if app["host"]["disk_total"]
    ]
    lowest = min(free, default=0)
    checks.append(("Freier Speicherplatz", lowest >= MIN_DISK_FREE, f"mindestens {lowest:.0%}"))

    lines = ["# Dauerlauftest", "", f"Beginn {header['started']}, {len(rows)} Messungen.", ""]
    passed = all(ok for _, ok, _ in checks)
    lines += [f"**Ergebnis: {'bestanden' if passed else 'nicht bestanden'}**", ""]
    if kinds and "broadcast" not in kinds:
        lines += ["Nur lokale Teststreams; kein Nachweis für die Übertragung zu YouTube.", ""]
    lines += ["| Kriterium | Ergebnis | Wert |", "| --- | --- | --- |"]
    lines += [f"| {name} | {'ja' if ok else 'NEIN'} | {text} |" for name, ok, text in checks]
    lines += ["", "## Streams", ""]
    runs: dict[str, list[dict]] = {}
    for app in apps:
        for run in app["runs"]:
            runs.setdefault(run["id"], []).append(run)
    for items in runs.values():
        fps = [run["fps"] for run in items if run["fps"]]
        youtube = {run["youtube"]["life_cycle"] for run in items if run["youtube"]}
        lines.append(
            f"- {items[0]['profile']} ({items[0]['kind']}): {len(items)} Messungen, Bildrate Median "
            f"{statistics.median(fps) if fps else 'keine'} bei Ziel {items[0]['target_fps']}, "
            f"Encoder-Neustarts {items[-1]['encoder_restarts'] - items[0]['encoder_restarts']}, "
            f"Fortsetzungen {items[-1]['resumes'] - items[0]['resumes']}"
            + (f", YouTube-Zustände {', '.join(sorted(youtube))}" if youtube else "")
        )
    if not runs:
        lines.append("Es lief kein Stream.")
    lines += ["", "## Ressourcen", "", *table, "", "## Störungen und Wiederanläufe", ""]
    lines += events(rows, gaps) or ["Keine."]
    return passed, "\n".join(lines) + "\n"


def events(rows: list[dict], gaps: list) -> list[str]:
    result = [f"- {at.isoformat()} Messlücke von {length / 60:.0f} min" for at, length in gaps]
    before: dict = {}
    for row in rows:
        state: dict = {"Anwendung": "bereit" if row["ready"] else "nicht bereit"}
        for name, item in (row["containers"] or {}).items():
            state[f"Container {name}"] = f"gestartet {item['started'][:19]}, {item['health']}"
        if row["app"]:
            state["Störungen"] = ", ".join(sorted(row["app"]["conditions"])) or "keine"
            for run in row["app"]["runs"]:
                state[f"Stream {run['profile']}"] = (
                    f"{run['state']}, Neustarts {run['encoder_restarts']}, "
                    f"Fortsetzungen {run['resumes']}, "
                    f"{'volle Bildrate' if video_ok(run) else 'ohne volle Bildrate'}"
                )
        for name, value in state.items():
            if name in before and before[name] != value:
                result.append(f"- {row['at'][:19]} {name}: {before[name]} → {value}")
        before |= state
        result += [f"- {row['at'][:19]} {error}" for error in row.get("errors", [])]
    return sorted(result, key=lambda line: line[2:21])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "run"):
        item = commands.add_parser(name)
        item.add_argument("--hours", type=float, default=24)
        item.add_argument("--resume", type=Path, metavar="DATEI")
    commands.add_parser("report").add_argument("file", type=Path)
    args = parser.parse_args()
    if args.command == "report":
        passed, text = evaluate(*read(args.file))
        print(text, end="")
        return 0 if passed else 1
    # Wie scripts/deploy.sh: ohne andere Angabe gilt der Produktions-Stack.
    if not os.environ.get("COMPOSE_FILE"):
        env_file = ROOT / ".env"
        lines = env_file.read_text().splitlines() if env_file.is_file() else []
        chosen = [line.partition("=")[2] for line in lines if line.startswith("COMPOSE_FILE=")]
        os.environ["COMPOSE_FILE"] = (chosen or ["compose.yaml:compose.production.yaml"])[-1]
    if errors := sample().get("errors"):
        print("Messung nicht möglich:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = args.resume or ROOT / "backups" / "soak" / f"{stamp}.jsonl"
    if args.command == "start":
        command = [sys.executable, __file__, "run", "--hours", str(args.hours)]
        path = path.resolve()
        subprocess.Popen(
            [*command, "--resume", str(path)],
            start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=os.environ,
        )  # fmt: skip
        print(f"Misst im Hintergrund. Auswertung: scripts/soak_test.py report {path}")
        return 0
    measure(path, args.hours)
    print(f"Protokoll: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
