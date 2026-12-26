"""Prüfung und Aufräumen der Aufnahmen des lokalen Testziels."""

import json
import re
import subprocess
import time
from pathlib import Path

PLAYABLE = {".mp4", ".ts"}


def files_of(root: Path, key: str) -> list[Path]:
    folder = root / "live" / key
    return sorted(p for p in folder.glob("*") if p.suffix in PLAYABLE) if folder.is_dir() else []


def _run(args: list[str], timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603 - feste Programme
        args, capture_output=True, text=True, timeout=timeout, check=False
    )


def _luma_range(file: Path, second: float) -> float | None:
    """Helligkeitsumfang eines Standbilds. Ein leeres oder einfarbiges Bild hat fast keinen."""
    result = _run(
        [
            "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{second:.1f}",
            "-i", str(file), "-frames:v", "1",
            "-vf", "signalstats,metadata=mode=print:file=-", "-f", "null", "-",
        ],
        60,
    )  # fmt: skip
    values = dict(re.findall(r"signalstats\.(YLOW|YHIGH|YMIN|YMAX)=([\d.]+)", result.stdout))
    if not {"YMIN", "YMAX"} <= values.keys():
        return None
    return float(values["YMAX"]) - float(values["YMIN"])


def probe(root: Path, key: str, *, width: int, height: int, fps: int) -> dict:
    """Untersucht, was beim Testziel tatsächlich angekommen ist."""
    files = files_of(root, key)
    if not files:
        return {"ok": False, "problem": "Am Testziel ist keine Aufnahme angekommen."}
    duration = size = frames = 0.0
    video: dict = {}
    audio: dict = {}
    for file in files:
        result = _run(
            [
                "ffprobe", "-v", "error", "-count_packets", "-show_streams", "-show_format",
                "-of", "json", str(file),
            ],
            120,
        )  # fmt: skip
        try:
            data = json.loads(result.stdout)
            duration += float(data["format"]["duration"])
        except (ValueError, KeyError):
            return {"ok": False, "problem": "Eine Aufnahme ist nicht lesbar."}
        size += file.stat().st_size
        for stream in data["streams"]:
            if stream["codec_type"] == "video":
                video = stream
                frames += int(stream.get("nb_read_packets") or 0)
            elif stream["codec_type"] == "audio":
                audio = stream
    spread = _luma_range(files[-1], max(0.0, float(duration) / len(files) / 2))
    problems = []
    if video.get("codec_name") != "h264":
        problems.append("Kein H.264-Video.")
    if (video.get("width"), video.get("height")) != (width, height):
        problems.append("Abweichende Auflösung.")
    if audio.get("codec_name") != "aac":
        problems.append("Keine AAC-Tonspur.")
    if not duration or frames / duration < fps * 0.9:
        problems.append("Zu wenige Bilder pro Sekunde.")
    if spread is None or spread < 40:
        problems.append("Das Bild ist leer.")
    return {
        "ok": not problems,
        "problem": " ".join(problems),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
        "duration_seconds": round(duration, 1),
        "average_fps": round(frames / duration, 2) if duration else None,
        "average_kbps": round(size * 8 / duration / 1000) if duration else None,
        "bytes": int(size),
        "files": len(files),
        "luma_range": spread,
    }


def clean_up(root: Path, *, days: int, max_bytes: int, busy: set[str]) -> int:
    """Entfernt abgelaufene Aufnahmen und bei Platzmangel die ältesten. Liefert die Anzahl."""
    if not (root / "live").is_dir():
        return 0
    now = time.time()
    rows = []
    for file in (root / "live").glob("*/*"):
        if file.is_file() and not file.is_symlink() and file.parent.name not in busy:
            info = file.stat()
            rows.append((info.st_mtime, info.st_size, file))
    rows.sort()
    total, removed = sum(row[1] for row in rows), 0
    for modified, size, file in rows:
        if now - modified < days * 86400 and total <= max_bytes:
            break
        file.unlink(missing_ok=True)
        total -= size
        removed += 1
    for folder in (root / "live").iterdir():
        if folder.is_dir() and folder.name not in busy and not any(folder.iterdir()):
            folder.rmdir()
    return removed
