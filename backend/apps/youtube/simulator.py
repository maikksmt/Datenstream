"""Testprovider: Nachbildung der verwendeten Google-Endpunkte mit eigenem Zustand.

Nur für Tests und den lokalen Betrieb ohne Google-Konto. Der echte Client spricht mit
dieser Gegenstelle über dieselben Aufrufe wie mit YouTube. Ob Video ankommt, erfährt der
Testprovider vom lokalen RTMP-Testziel, nicht aus einer Annahme.
"""

import base64
import hashlib
import json
import secrets
import threading
import urllib.request
from collections.abc import Callable
from urllib.parse import parse_qs, urlencode, urlsplit

CHANNEL = {"id": "UCtestkanal0000000000000", "title": "Testkanal (kein echtes YouTube)"}


class Reply(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


class YouTubeSimulator:
    def __init__(self, receiving: Callable[[str], bool] = lambda key: False):
        self.receiving = receiving
        self.broadcasts: dict[str, dict] = {}
        self.streams: dict[str, dict] = {}
        self.codes: dict[str, dict] = {}
        self.refresh_tokens: set[str] = set()
        self.access_tokens: set[str] = set()
        self.calls: list[tuple[str, str]] = []
        self.live_enabled = True  # Freischaltung des Kanals für Livestreams
        self.auto_settle = True  # „…Starting“ beim nächsten Lesen abschließen
        self._lock = threading.Lock()

    # --- Einstieg -----------------------------------------------------------------

    def handle(self, method: str, url: str, headers: dict, body: bytes) -> tuple[int, dict | str]:
        parts = urlsplit(url)
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        with self._lock:
            try:
                return self._route(method, parts.path, query, headers, body)
            except Reply as exc:
                error = {"code": exc.status, "errors": [{"reason": exc.reason}]}
                return exc.status, {"error": error}

    def _route(self, method, path, query, headers, body):
        if path.endswith(("/authorize", "/auth")):
            return self._authorize(query)
        if path.endswith("/token"):
            return self._token({k: v[0] for k, v in parse_qs(body.decode()).items()})
        if path.endswith("/revoke"):
            self.refresh_tokens.clear()
            self.access_tokens.clear()
            return 200, {}
        self.calls.append((method, path.rsplit("/v3/", 1)[-1]))
        token = headers.get("authorization", "").removeprefix("Bearer ")
        if token not in self.access_tokens:
            raise Reply(401, "authError")
        payload = json.loads(body) if body else {}
        if not self.live_enabled and "liveBroadcasts" in path:
            raise Reply(403, "liveStreamingNotEnabled")
        name = path.rsplit("/v3/", 1)[-1]
        actions = {
            ("GET", "channels"): self._channels,
            ("GET", "videos"): self._videos,
            ("GET", "liveBroadcasts"): self._list_broadcasts,
            ("POST", "liveBroadcasts"): self._insert_broadcast,
            ("PUT", "liveBroadcasts"): self._update_broadcast,
            ("POST", "liveBroadcasts/bind"): self._bind,
            ("POST", "liveBroadcasts/transition"): self._transition,
            ("GET", "liveStreams"): self._list_streams,
            ("POST", "liveStreams"): self._insert_stream,
        }
        if (method, name) not in actions:
            raise Reply(404, "notFound")
        return 200, actions[method, name](query, payload)

    # --- OAuth --------------------------------------------------------------------

    def _authorize(self, query):
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"challenge": query["code_challenge"], "scope": query["scope"]}
        target = f"{query['redirect_uri']}?{urlencode({'code': code, 'state': query['state']})}"
        return 302, target

    def _token(self, form):
        if form["grant_type"] == "authorization_code":
            entry = self.codes.pop(form["code"], None)
            digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
            if entry is None or entry["challenge"] != challenge:
                return 400, {"error": "invalid_grant"}
            refresh = "refresh-" + secrets.token_urlsafe(16)
            self.refresh_tokens.add(refresh)
            extra = {"refresh_token": refresh, "scope": entry["scope"]}
        elif form["refresh_token"] in self.refresh_tokens:
            extra = {"scope": "https://www.googleapis.com/auth/youtube.force-ssl"}
        else:
            return 400, {"error": "invalid_grant"}
        access = "access-" + secrets.token_urlsafe(16)
        self.access_tokens.add(access)
        return 200, {"access_token": access, "expires_in": 3600, "token_type": "Bearer", **extra}

    # --- Data API -----------------------------------------------------------------

    def _channels(self, query, body):
        return {"items": [{"id": CHANNEL["id"], "snippet": {"title": CHANNEL["title"]}}]}

    def _videos(self, query, body):
        return {
            "items": [
                {"id": i, "liveStreamingDetails": {"concurrentViewers": "3"}}
                for i in query["id"].split(",")
                if self.broadcasts.get(i, {}).get("status", {}).get("lifeCycleStatus") == "live"
            ]
        }

    def _list_broadcasts(self, query, body):
        rows = list(self.broadcasts.values())
        if "id" in query:
            rows = [row for row in rows if row["id"] in query["id"].split(",")]
        elif query.get("broadcastStatus") == "upcoming":
            rows = [r for r in rows if r["status"]["lifeCycleStatus"] in ("created", "ready")]
        result = {"items": json.loads(json.dumps(rows))}
        if self.auto_settle:
            for row in rows:
                state = row["status"]["lifeCycleStatus"]
                row["status"]["lifeCycleStatus"] = {
                    "testStarting": "testing",
                    "liveStarting": "live",
                }.get(state, state)
        return result

    def _insert_broadcast(self, query, body):
        broadcast_id = "sim-" + secrets.token_hex(4)
        self.broadcasts[broadcast_id] = {
            "id": broadcast_id,
            "snippet": {**body["snippet"], "channelId": CHANNEL["id"]},
            "status": {**body["status"], "lifeCycleStatus": "created"},
            "contentDetails": {**body["contentDetails"]},
        }
        return json.loads(json.dumps(self.broadcasts[broadcast_id]))

    def _get(self, query) -> dict:
        row = self.broadcasts.get(query["id"])
        if row is None:
            raise Reply(404, "liveBroadcastNotFound")
        return row

    def _update_broadcast(self, query, body):
        row = self._get(body)
        row["snippet"].update(body["snippet"])
        row["status"].update(body["status"])
        return row

    def _bind(self, query, body):
        row = self._get(query)
        if query["streamId"] not in self.streams:
            raise Reply(404, "liveStreamNotFound")
        row["contentDetails"]["boundStreamId"] = query["streamId"]
        row["status"]["lifeCycleStatus"] = "ready"
        return row

    def _transition(self, query, body):
        row, target = self._get(query), query["broadcastStatus"]
        current = row["status"]["lifeCycleStatus"]
        monitor = row["contentDetails"]["monitorStream"]["enableMonitorStream"]
        if current == target:
            raise Reply(403, "redundantTransition")
        allowed = {
            "testing": monitor and current == "ready",
            "live": current == ("testing" if monitor else "ready"),
            "complete": current in ("testing", "live"),
        }
        if not allowed[target]:
            raise Reply(403, "invalidTransition")
        if target != "complete" and not self._active(row["contentDetails"]["boundStreamId"]):
            raise Reply(403, "errorStreamInactive")
        row["status"]["lifeCycleStatus"] = {
            "testing": "testStarting",
            "live": "liveStarting",
            "complete": "complete",
        }[target]
        return row

    def _active(self, stream_id) -> bool:
        return self.receiving(self.streams[stream_id]["cdn"]["ingestionInfo"]["streamName"])

    def _list_streams(self, query, body):
        rows = list(self.streams.values())
        if "id" in query:
            rows = [row for row in rows if row["id"] in query["id"].split(",")]
        for row in rows:
            active = self._active(row["id"])
            row["status"] = {
                "streamStatus": "active" if active else "ready",
                "healthStatus": {"status": "good" if active else "noData"},
            }
        return {"items": rows}

    def _insert_stream(self, query, body):
        stream_id = "simstream-" + secrets.token_hex(4)
        self.streams[stream_id] = {
            "id": stream_id,
            "snippet": body["snippet"],
            "cdn": {
                **body["cdn"],
                "ingestionInfo": {
                    "streamName": "simkey-" + secrets.token_hex(8),
                    "ingestionAddress": "rtmp://a.rtmp.youtube.com/live2",
                    "rtmpsIngestionAddress": "rtmps://a.rtmps.youtube.com/live2",
                },
            },
        }
        return self.streams[stream_id]


def sink_receives(api: str) -> Callable[[str], bool]:
    """Fragt das lokale Testziel, ob unter diesem Schlüssel gerade Video ankommt."""

    def check(key: str) -> bool:
        try:
            with urllib.request.urlopen(f"{api}/v3/paths/list", timeout=2) as response:  # noqa: S310
                items = json.load(response)["items"]
        except (OSError, ValueError, KeyError):
            return False
        return any(item["name"].endswith(f"/{key}") and item["ready"] for item in items)

    return check
