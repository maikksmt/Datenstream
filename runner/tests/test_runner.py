import contextlib
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from datenstream_runner import encoder, recordings
from datenstream_runner.browser import PageWatch, browser_command
from datenstream_runner.config import Config
from datenstream_runner.control import Control, NotLeased, Superseded, Unreachable
from datenstream_runner.processes import Process, Usage
from datenstream_runner.redact import clean
from datenstream_runner.relay import Relay
from datenstream_runner.session import Failure, Restart, Session
from datenstream_runner.supervisor import Supervisor

KEY = "abcd-efgh-ijkl-mnop"
VIDEO = {"resolution": "1920x1080", "fps": 30, "preset": "veryfast", "bitrate_kbps": 8000}


class EncoderTest(unittest.TestCase):
    def test_only_listed_video_settings_reach_ffmpeg(self):
        self.assertEqual(encoder.check_video(VIDEO).width, 1920)
        for change in (
            {"resolution": "1920x1080;rm"}, {"fps": 60}, {"preset": "-i /etc/passwd"},
            {"bitrate_kbps": 0}, {"bitrate_kbps": None},
        ):  # fmt: skip
            with self.subTest(change), self.assertRaises(encoder.InvalidSpec):
                encoder.check_video(VIDEO | change)
        with self.assertRaises(encoder.InvalidSpec):
            encoder.check_video({})

    def test_only_the_test_target_and_youtube_over_tls_are_accepted(self):
        test = encoder.check_ingest(
            {"kind": "test", "url": "rtmp://boese/", "key": KEY}, "rtmp://t/live"
        )
        self.assertEqual((test.url, test.relay), ("rtmp://t/live", None))
        good = "rtmps://a.rtmps.youtube.com:443/live2"
        ingest = encoder.check_ingest({"kind": "youtube", "url": good, "key": KEY}, "")
        self.assertEqual(ingest.relay, ("a.rtmps.youtube.com", 443))
        for url in (
            "rtmp://a.rtmp.youtube.com/live2", "rtmps://youtube.com.boese.example/live2",
            "rtmps://user@a.rtmps.youtube.com/live2", "rtmps://boese.example/live2",
            "rtmps://a.rtmps.youtube.com/live2?x=1", "rtmps://a.rtmps.youtube.com/../x", "",
        ):  # fmt: skip
            with self.subTest(url), self.assertRaises(encoder.InvalidSpec):
                encoder.check_ingest({"kind": "youtube", "url": url, "key": KEY}, "")
        for key in ("", "kurz", "mit leerzeichen", "abcdefgh\nrtmp_x=1"):
            with self.subTest(key), self.assertRaises(encoder.InvalidSpec):
                encoder.check_ingest({"kind": "test", "key": key}, "rtmp://t/live")

    def test_key_is_only_in_the_private_options_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "o.ffpreset"
            encoder.write_secret_options(path, encoder.Ingest("rtmp://t/live", KEY))
            self.assertIn(KEY, path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            args = encoder.command(
                encoder.check_video(VIDEO), display=90, output="rtmp://t/live", options=path
            )
        self.assertNotIn(KEY, " ".join(args))

    def test_encoder_has_a_single_output(self):
        # Regression: Eine zweite, langsame Ausgabe ließ den Ton und damit den Stream stocken.
        args = encoder.command(
            encoder.check_video(VIDEO), display=90, output="rtmp://t/live", options=Path("/o")
        )
        self.assertEqual(args.count("-f"), 3)  # Bildschirm, stille Tonspur, FLV
        self.assertEqual(args[-1], "rtmp://t/live")

    def test_progress_ignores_missing_values(self):
        lines = ["frame=60\n", "fps=29.97\n", "speed=1.0x\n", "drop_frames=N/A\n",
                 "out_time_us=2000000\n", "progress=continue\n"]  # fmt: skip
        self.assertEqual(
            encoder.parse_progress(lines), {"frames": 60, "fps": 29.97, "speed": 1, "seconds": 2}
        )


class RedactionTest(unittest.TestCase):
    def test_secrets_and_target_paths_disappear(self):
        text = (
            f"rtmps://a.rtmps.youtube.com/live2/{KEY} rtmp_playpath={KEY} Authorization: Bearer x.y"
        )
        result = clean(text)
        self.assertNotIn(KEY, result)
        self.assertNotIn("x.y", result)
        self.assertIn("a.rtmps.youtube.com", result)
        self.assertEqual(clean(f"foo {KEY} bar", (KEY,)), "foo [entfernt] bar")
        self.assertEqual(clean("a\x1b[31m\nb"), "a [31m b")


class BrowserTest(unittest.TestCase):
    def test_only_the_stage_host_resolves(self):
        args = browser_command("http://stage:8080/stage/run/1/", Path("/p"), 1280, 720)
        self.assertIn(
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE stage, EXCLUDE 127.0.0.1", args
        )

    def test_a_stuck_counter_is_no_sign_of_life(self):
        watch = PageWatch(Path("/nicht-da"))
        titles = iter(
            ["datenstream:ready:1", "datenstream:ready:1", "Fehlerseite", "datenstream:stale:2"]
        )
        with mock.patch.object(watch, "_title", lambda: next(titles)):
            watch.poll()
            first = watch._changed
            self.assertEqual(watch.state, "ready")
            watch.poll()
            watch.poll()
            self.assertEqual(watch._changed, first)
            watch.poll()
            self.assertEqual(watch.state, "stale")
            self.assertGreater(watch._changed, first)


class ProcessTest(unittest.TestCase):
    def test_token_is_not_inherited_and_descendants_end(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.dict("os.environ", RUNNER_TOKEN="geheim"),
        ):
            log = Path(folder) / "log"
            process = Process(
                "x", ["sh", "-c", "env; trap '' TERM; sleep 60 & wait"], log=log, env={}
            )
            time.sleep(0.3)
            self.assertGreater(Usage().measure({process.pid})["memory_bytes"], 0)
            process.stop(patience=0.2)
            self.assertIsNotNone(process.exit_code())
            self.assertEqual(Usage().measure({process.pid})["memory_bytes"], 0)
            self.assertNotIn("geheim", log.read_text())


@unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
class RelayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        root = Path(cls.folder.name)
        cls.cert, cls.private = root / "c.pem", root / "k.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", str(cls.private), "-out", str(cls.cert)],
            check=True, capture_output=True,
        )  # fmt: skip

    def test_both_directions_flow_at_the_same_time(self):
        # Regression: Ein wartender Leser sperrte früher das Schreiben auf derselben Verbindung.
        context = ssl.create_default_context(cafile=str(self.cert))
        for _ in range(20):
            _, client = self._connect(context)
            time.sleep(0.02)
            client.sendall(b"abc")
            self.assertEqual(client.recv(100), b"cba")

    def test_closing_an_unused_relay_does_not_hang(self):
        begin = time.monotonic()
        relay = Relay("localhost", 9)
        relay.close()
        relay.close()
        self.assertLess(time.monotonic() - begin, 2)

    def _echo_server(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert, self.private)
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)

        def serve():
            try:
                raw, _ = listener.accept()
                with context.wrap_socket(raw, server_side=True) as peer:
                    peer.sendall(peer.recv(100)[::-1])
            except OSError:
                pass

        threading.Thread(target=serve, daemon=True).start()
        return listener.getsockname()[1]

    def _connect(self, context):
        relay = Relay("localhost", self._echo_server(), context=context)
        self.addCleanup(relay.close)
        client = socket.create_connection(("127.0.0.1", relay.port), timeout=5)
        self.addCleanup(client.close)
        return relay, client

    def test_bytes_pass_when_the_certificate_is_trusted(self):
        _, client = self._connect(ssl.create_default_context(cafile=str(self.cert)))
        client.sendall(b"hallo")
        self.assertEqual(client.recv(100), b"ollah")

    def test_untrusted_certificate_ends_the_connection_before_any_data(self):
        relay, client = self._connect(None)
        client.sendall(b"schluessel")
        with contextlib.suppress(ConnectionResetError):
            self.assertEqual(client.recv(100), b"")
        relay._thread.join(5)
        self.assertIn("Zertifikat", relay.error)


class ControlTest(unittest.TestCase):
    def setUp(self):
        test = self
        self.status, self.seen = 200, []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                test.seen.append((self.path, self.headers["Authorization"]))
                self.send_response(test.status)
                if test.status == 302:
                    self.send_header("Location", "/anders/")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode())

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.control = Control(f"http://127.0.0.1:{server.server_port}", "t" * 32)

    def test_answers_and_failures(self):
        self.assertEqual(self.control.sync({}), {"ok": True})
        for status, error in ((409, Superseded), (500, Unreachable), (302, Unreachable)):
            self.status = status
            with self.subTest(status), self.assertRaises(error):
                self.control.sync({})
        self.assertEqual({path for path, _ in self.seen}, {"/internal/runner/sync/"})
        self.status = 404
        with self.assertRaises(NotLeased):
            self.control.spec("1", "lease")


class FakeSession:
    def __init__(self, config, control, run_id, lease, epoch, display):
        self.run_id, self.lease, self.wanted_epoch, self.display = run_id, lease, epoch, display
        self.phase, self.key, self.stops, self.acknowledged = "starting", "", [], 0

    def start(self):
        pass

    def join(self, timeout=None):
        pass

    def request_stop(self, *, abort=False):
        self.stops.append(abort)

    def report(self):
        return {"id": self.run_id, "phase": self.phase, "events": []}

    def acknowledge(self, report):
        self.acknowledged += 1


class FakeControl:
    def __init__(self):
        self.runs, self.error = [], None

    def sync(self, body):
        if self.error:
            raise self.error
        self.body = body
        return {"lease_seconds": 60, "artifact_days": 7, "runs": self.runs}


def row(run_id, lease="a", epoch=0):
    return {"id": run_id, "lease": lease, "epoch": epoch}


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = {"RUNNER_TOKEN": "t" * 32, "WORK_DIR": folder.name, "RECORDINGS_DIR": folder.name}
        self.control = FakeControl()
        self.supervisor = Supervisor(
            Config.from_environment(env), self.control, session_class=FakeSession
        )

    def test_short_token_is_refused(self):
        with self.assertRaises(SystemExit):
            Config.from_environment({"RUNNER_TOKEN": "kurz"})

    def test_runs_start_once_with_separate_displays_and_end_independently(self):
        self.control.runs = [row("1"), row("2")]
        self.supervisor.step()
        first, second = self.supervisor.sessions.values()
        self.assertNotEqual(first.display, second.display)
        self.supervisor.step()
        self.assertIs(self.supervisor.sessions["1"], first)
        self.assertFalse(self.control.body["accepting"])
        self.control.runs = [row("2", epoch=3)]
        self.supervisor.step()
        self.assertEqual((first.stops, second.stops, second.wanted_epoch), ([False], [], 3))
        first.phase = "stopped"
        self.supervisor.step()
        self.assertEqual(list(self.supervisor.sessions), ["2"])

    def test_a_foreign_lease_ends_the_old_session(self):
        self.control.runs = [row("1")]
        self.supervisor.step()
        self.control.runs = [row("1", lease="b")]
        self.supervisor.step()
        self.assertEqual(self.supervisor.sessions["1"].stops, [False])

    def test_a_newer_instance_silences_this_runner_for_good(self):
        self.control.runs = [row("1")]
        self.supervisor.step()
        session = self.supervisor.sessions["1"]
        self.control.error = Superseded()
        self.supervisor.step()
        self.assertEqual(session.stops, [True])
        self.control.error = None
        self.supervisor.step()
        self.assertEqual(session.stops, [True])

    def test_streams_survive_a_short_outage_but_not_an_expired_lease(self):
        self.control.runs = [row("1")]
        self.supervisor.step()
        session = self.supervisor.sessions["1"]
        self.control.error = Unreachable("weg")
        self.supervisor.step()
        self.assertEqual(session.stops, [])
        self.supervisor._last_contact -= 61
        self.supervisor.step()
        self.assertEqual((session.stops, self.supervisor.sessions), ([True], {}))


class SessionTest(unittest.TestCase):
    def session(self, outcomes, restarts=2):
        config = Config.from_environment({"RUNNER_TOKEN": "t" * 32})
        session = Session(config, FakeControl(), "11111111", "a", 0, 90)
        session._max_restarts = restarts
        session._attempt = mock.Mock(side_effect=outcomes)
        session._halt.wait = lambda pause=0: session._halt.is_set()
        return session

    def test_failures_are_limited_and_wanted_restarts_do_not_count(self):
        session = self.session([Failure("x"), Restart(), Failure("x"), Failure("x")])
        self.assertEqual(session._supervise(), "failed")
        self.assertEqual(session.restarts, 2)
        self.assertIn("Grenze von 2", session.error)

    def test_stop_during_an_attempt_ends_without_restart(self):
        session = self.session([])

        def stop():
            session.request_stop()
            raise Restart

        session._attempt = stop
        self.assertEqual(session._supervise(), "stopped")

    def test_events_are_kept_until_the_control_confirmed_them(self):
        session = self.session([])
        session.event("info", "x", "eins")
        report = session.report()
        session.event("info", "x", "zwei")
        self.assertEqual(len(session.report()["events"]), 2)
        session.acknowledge(report)
        self.assertEqual([e["message"] for e in session.report()["events"]], ["zwei"])


class RecordingsTest(unittest.TestCase):
    def test_clean_up_keeps_active_and_recent_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, age in (("alt", 9), ("neu", 1), ("laeuft", 9)):
                file = root / "live" / name / "a.mp4"
                file.parent.mkdir(parents=True)
                file.write_bytes(b"x" * 100)
                stamp = time.time() - age * 86400
                os.utime(file, (stamp, stamp))
            self.assertEqual(recordings.clean_up(root, days=7, max_bytes=10**6, busy={"laeuft"}), 1)
            self.assertEqual({p.name for p in (root / "live").iterdir()}, {"neu", "laeuft"})
            self.assertEqual(recordings.clean_up(root, days=7, max_bytes=10, busy={"laeuft"}), 1)
            self.assertTrue((root / "live/laeuft/a.mp4").exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg fehlt")
    def test_probe_tells_a_picture_from_a_black_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, source in (("bild", "testsrc2"), ("schwarz", "color=black")):
                target = Path(folder) / "live" / name
                target.mkdir(parents=True)
                size = "s=320x180:r=30"
                subprocess.run(
                    ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-t", "2", "-i",
                     f"{source}{'=' if '=' not in source else ':'}{size}", "-f", "lavfi", "-t", "2",
                     "-i", "anullsrc=r=44100:cl=stereo", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", str(target / "a.mp4")],
                    check=True,
                )  # fmt: skip
            good = recordings.probe(Path(folder), "bild", width=320, height=180, fps=30)
            self.assertTrue(good["ok"], good)
            slow = recordings.probe(Path(folder), "bild", width=320, height=180, fps=60)
            self.assertIn("Bilder pro Sekunde", slow["problem"])
            black = recordings.probe(Path(folder), "schwarz", width=320, height=180, fps=30)
            self.assertIn("leer", black["problem"])
            self.assertFalse(
                recordings.probe(Path(folder), "fehlt", width=1, height=1, fps=30)["ok"]
            )


if __name__ == "__main__":
    unittest.main()
