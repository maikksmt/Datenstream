"""FFmpeg-Aufruf aus geprüften Werten. Der Streamschlüssel erscheint nie in den Argumenten."""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

RESOLUTIONS = {"1920x1080", "1280x720"}
RATES = {25, 30}
PRESETS = {"ultrafast", "superfast", "veryfast"}
KEY = re.compile(r"[A-Za-z0-9_-]{8,128}")
AUDIO_KBPS = 128


class InvalidSpec(ValueError):
    """Der Auftrag enthält unzulässige Werte."""


@dataclass(frozen=True, slots=True)
class Ingest:
    """Geprüftes Ziel. relay nennt Host und Port, wenn TLS der Runner selbst übernimmt."""

    url: str
    key: str
    relay: tuple[str, int] | None = None


@dataclass(frozen=True, slots=True)
class Video:
    width: int
    height: int
    fps: int
    preset: str
    bitrate_kbps: int


def check_video(data: dict) -> Video:
    try:
        if (
            data["resolution"] not in RESOLUTIONS
            or data["fps"] not in RATES
            or data["preset"] not in PRESETS
            or not 1000 <= int(data["bitrate_kbps"]) <= 20000
        ):
            raise InvalidSpec("Unzulässige Videoeinstellung")
    except (KeyError, TypeError) as exc:
        raise InvalidSpec("Unvollständige Videoeinstellung") from exc
    width, height = map(int, data["resolution"].split("x"))
    return Video(width, height, data["fps"], data["preset"], int(data["bitrate_kbps"]))


def check_ingest(data: dict, test_url: str) -> Ingest:
    """Zweite, unabhängige Prüfung des Ziels: Testziel aus der Umgebung oder YouTube mit TLS."""
    key = str(data.get("key", ""))
    if not KEY.fullmatch(key):
        raise InvalidSpec("Unzulässiger Streamschlüssel")
    if data.get("kind") == "test":
        return Ingest(test_url, key)
    if data.get("kind") != "youtube":
        raise InvalidSpec("Unbekannte Zielart")
    parts = urlsplit(str(data.get("url", "")))
    host = parts.hostname or ""
    if (
        parts.scheme != "rtmps"
        or not host.endswith(".youtube.com")
        or parts.username is not None
        or parts.query
        or not re.fullmatch(r"/[A-Za-z0-9_/-]{1,60}", parts.path)
    ):
        raise InvalidSpec("Ziel gehört nicht zu YouTube")
    return Ingest(parts.geturl(), key, relay=(host, parts.port or 443))


def write_secret_options(path: Path, ingest: Ingest) -> None:
    """Optionsdatei statt Argument: Prozesslisten zeigen den Schlüssel damit nicht."""
    path.unlink(missing_ok=True)
    path.touch(mode=0o600)
    lines = [f"rtmp_playpath={ingest.key}"]
    if ingest.relay:
        lines.append(f"rtmp_tcurl={ingest.url}")
    path.write_text("\n".join(lines) + "\n")


def screen(video: Video, display: int, rate: str) -> list[str]:
    return [
        "-f", "x11grab", "-draw_mouse", "0", "-framerate", rate,
        "-video_size", f"{video.width}x{video.height}", "-i", f":{display}",
    ]  # fmt: skip


def preview_command(video: Video, *, display: int, target: Path) -> list[str]:
    """Eigener Prozess: Eine zweite Ausgabe im Encoder bremst dessen Tonspur, bis das
    nächste Standbild fällig ist, und verteilt den Stream dadurch in Schüben."""
    return [
        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        *screen(video, display, "1/5"), "-vf", "scale=640:-2", "-c:v", "mjpeg", "-q:v", "6",
        "-update", "1", "-atomic_writing", "1", "-f", "image2", str(target),
    ]  # fmt: skip


def command(video: Video, *, display: int, output: str, options: Path) -> list[str]:
    rate = f"{video.bitrate_kbps}k"
    # Schlüsselbild alle zwei Sekunden, konstante Rate und zwei B-Frames laut YouTube.
    x264 = [
        "-c:v", "libx264", "-preset", video.preset, "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-b:v", rate, "-minrate", rate, "-maxrate", rate, "-bufsize", f"{video.bitrate_kbps * 2}k",
        "-x264-params", "nal-hrd=cbr:force-cfr=1:scenecut=0",
        "-g", str(video.fps * 2), "-keyint_min", str(video.fps * 2), "-bf", "2",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    ]  # fmt: skip
    return [
        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats",
        "-progress", "pipe:1", "-stats_period", "1",
        "-thread_queue_size", "16", *screen(video, display, str(video.fps)),
        # YouTube erwartet eine Tonspur; diese ist bewusst still.
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-map", "0:v", "-map", "1:a", *x264,
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ar", "44100",
        "-fpre", str(options), "-flvflags", "no_duration_filesize", "-f", "flv", output,
    ]  # fmt: skip


def parse_progress(lines: list[str]) -> dict[str, float]:
    """Letzter vollständiger Block der FFmpeg-Fortschrittsausgabe."""
    result: dict[str, float] = {}
    names = {
        "frame": "frames",
        "fps": "fps",
        "drop_frames": "dropped_frames",
        "dup_frames": "duplicated_frames",
        "speed": "speed",
        "out_time_us": "seconds",
    }
    for line in lines:
        name, _, value = line.strip().partition("=")
        if name not in names:
            continue
        try:
            number = float(value.strip().removesuffix("x"))
        except ValueError:  # "N/A" vor dem ersten Bild
            continue
        result[names[name]] = number / 1e6 if name == "out_time_us" else number
    return result
