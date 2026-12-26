"""Tests für Dauerlaufauswertung und SSH-Sperre. Ohne Docker und Netzwerk ausführbar."""

import importlib.util
import os
import subprocess
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("soak_test", ROOT / "scripts" / "soak_test.py")
soak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soak)

BEGIN = datetime(2026, 1, 1, tzinfo=UTC)


def rows(minutes: int = 120, **run) -> list[dict]:
    stream = {
        "id": "a", "profile": "pegel", "kind": "broadcast", "state": "running", "paused": False,
        "encoder_restarts": 0, "resumes": 0, "target_fps": 30, "fps": 30.0, "youtube": None,
    } | run  # fmt: skip
    return [
        {
            "at": (BEGIN + timedelta(minutes=minute)).isoformat(),
            "ready": True,
            "containers": {
                "web": {
                    "restarts": 0, "started": "2026-01-01T00:00:00Z", "health": "healthy",
                    "cpu": 1.0, "memory": 200 * 2**20,
                }
            },
            "app": {
                "host": {"disk_free": 50, "disk_total": 100},
                "conditions": [],
                "runs": [dict(stream)],
            },
        }
        for minute in range(minutes + 1)
    ]  # fmt: skip


class SoakTests(unittest.TestCase):
    header = {"target_hours": 2, "started": BEGIN.isoformat()}

    def failed(self, data: list[dict]) -> list[str]:
        passed, text = soak.evaluate(self.header, data)
        lines = [line.split(" | ")[0].strip("| ") for line in text.splitlines() if "| NEIN |" in line]
        self.assertEqual(passed, not lines)
        return lines

    def test_complete_run_passes(self) -> None:
        self.assertEqual(self.failed(rows()), [])

    def test_short_run_never_passes(self) -> None:
        self.assertEqual(self.failed(rows(119)), ["Laufzeit"])

    def test_gap_is_a_failure(self) -> None:
        data = rows()
        self.assertEqual(self.failed(data[:30] + data[45:]), ["Messlücken über 5 min"])

    def test_missing_video_or_unknown_state_is_a_failure(self) -> None:
        name = ["Video mit voller Bildrate"]
        self.assertEqual(self.failed(rows(fps=20.0)), name)
        self.assertEqual(self.failed(rows(state="starting")), name)
        data = rows()
        for row in data[:10]:
            row["app"] = None
        self.assertEqual(self.failed(data), [*name, "Betrieb ohne Störung"])

    def test_run_without_streams_is_a_failure(self) -> None:
        data = rows()
        for row in data:
            row["app"]["runs"] = []
        self.assertEqual(self.failed(data), ["Video mit voller Bildrate"])

    def test_container_restart_is_reported(self) -> None:
        data = rows()
        for row in data[60:]:
            row["containers"]["web"]["started"] = "2026-01-01T01:00:00Z"
        self.assertEqual(self.failed(data), ["Containerneustarts"])
        self.assertIn("Container web: gestartet", soak.evaluate(self.header, data)[1])

    def test_stopped_or_unhealthy_service_is_a_failure(self) -> None:
        name = ["Alle Dienste vorhanden und gesund"]
        data = rows()
        for row in data[60:]:
            row["containers"]["web"]["health"] = "beendet"
        self.assertEqual(self.failed(data), name)
        data = rows()
        for row in data[60:]:
            row["containers"] = {"db": row["containers"]["web"]}
        self.assertEqual(self.failed(data), name)

    def test_lasting_fault_is_a_failure(self) -> None:
        for key in ("data", "stream:1"):
            data = rows()
            for row in data[60:]:
                row["app"]["conditions"] = [key]
            self.assertEqual(self.failed(data), ["Betrieb ohne Störung"])

    def test_local_streams_are_named(self) -> None:
        text = soak.evaluate(self.header, rows(kind="local_test"))[1]
        self.assertIn("kein Nachweis für die Übertragung zu YouTube", text)

    def test_growing_memory_is_a_failure(self) -> None:
        data = rows()
        for index, row in enumerate(data):
            row["containers"]["web"]["memory"] = (200 + 3 * index) * 2**20
        self.assertEqual(self.failed(data), ["Kein anhaltender Speicherzuwachs"])


class DeploySshTests(unittest.TestCase):
    def test_only_a_full_commit_is_accepted(self) -> None:
        for command in ("", "deploy", "deploy main", "bash", "deploy $(id)", f"deploy {'a' * 40};id",
                        f"deploy {'a' * 40}\nid", f"rm {'a' * 40}", "deploy --help"):  # fmt: skip
            with self.subTest(command=command):
                result = subprocess.run(
                    ["sh", str(ROOT / "scripts" / "deploy_ssh.sh")],
                    env={"PATH": os.environ["PATH"], "SSH_ORIGINAL_COMMAND": command},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual((result.returncode, result.stderr), (2, "Nicht erlaubt.\n"))


class SharedHostTests(unittest.TestCase):
    """Unzulässige Angaben enden, bevor das Skript den Server ansieht oder verändert."""

    def refused(self, *arguments: str) -> str:
        result = subprocess.run(
            [ROOT / "scripts" / "setup_shared_host.sh", *arguments],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        return result.stderr

    def test_account_needs_exactly_one_public_key(self) -> None:
        self.assertIn("SSH-Schlüssel", self.refused("konto"))
        self.assertIn("SSH-Schlüssel", self.refused("konto", "-----BEGIN OPENSSH PRIVATE KEY-----"))
        self.assertIn("genau einen", self.refused("konto", "ssh-ed25519 AAAA a\nssh-ed25519 BBBB b"))

    def test_site_rejects_anything_but_a_hostname(self) -> None:
        for host in ("", "localhost", "a.example; include /etc/passwd", "a.example\nb.example", "A.example"):
            with self.subTest(host=host):
                self.assertIn("Hostnamen", self.refused("webseite", host, "a@example.org"))

    def test_unknown_command_explains_usage(self) -> None:
        self.assertIn("setup_shared_host.sh pruefen", self.refused("weg"))


if __name__ == "__main__":
    unittest.main()
