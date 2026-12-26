import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.youtube.simulator import YouTubeSimulator, sink_receives


class Command(BaseCommand):
    help = "Testprovider anstelle von Google/YouTube. Nur mit YOUTUBE_PROVIDER=test."
    requires_system_checks = []

    def handle(self, *args, **options):
        if not settings.YOUTUBE["TEST_PROVIDER"]:
            raise CommandError("Nur mit YOUTUBE_PROVIDER=test erlaubt.")
        simulator = YouTubeSimulator(
            sink_receives(os.environ.get("RTMP_SINK_API", "http://rtmp-sink:9997"))
        )
        simulator.live_enabled = os.environ.get("SIMULATE_LIVE_NOT_ENABLED") != "true"

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                headers = {key.lower(): value for key, value in self.headers.items()}
                status, result = simulator.handle(self.command, self.path, headers, body)
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", result)
                    self.end_headers()
                    return
                content = json.dumps(result).encode()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            do_GET = do_POST = do_PUT = _serve

            def log_message(self, *args):
                """Anfragen enthalten Token und werden nicht protokolliert."""

        ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()  # noqa: S104
