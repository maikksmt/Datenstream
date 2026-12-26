"""Verbindung zur Steuerung. Der Runner fragt; er nimmt selbst keine Verbindungen an."""

import json
import urllib.error
import urllib.request


class Unreachable(Exception):
    """Die Steuerung antwortet nicht oder nicht verwertbar."""


class Superseded(Exception):
    """Eine jüngere Instanz mit demselben Namen ist aktiv."""


class NotLeased(Exception):
    """Die Sitzung gehört diesem Runner nicht mehr."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Das Token folgt nie einer Weiterleitung.


class Control:
    def __init__(self, url: str, token: str, *, timeout: float = 8):
        self._url, self._token, self._timeout = url, token, timeout
        # Ohne Proxy aus der Umgebung: Die Steuerung steht im internen Netz.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)

    def _post(self, path: str, data: bytes, kind: str, lease: str = "") -> bytes:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": kind,
            "Accept": "application/json",
            "Host": "localhost",
        }
        if lease:
            headers["X-Lease"] = lease
        request = urllib.request.Request(  # noqa: S310 - feste Adresse aus der Umgebung
            f"{self._url}/internal/runner/{path}", data=data, headers=headers, method="POST"
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                raise Superseded from exc
            if exc.code == 404 and lease:
                raise NotLeased from exc
            raise Unreachable(f"Steuerung antwortet mit HTTP {exc.code}") from exc
        except (OSError, ValueError) as exc:
            raise Unreachable(f"Steuerung nicht erreichbar ({type(exc).__name__})") from exc

    def _json(self, path: str, body: dict, lease: str = "") -> dict:
        try:
            return json.loads(
                self._post(path, json.dumps(body).encode(), "application/json", lease)
            )
        except ValueError as exc:
            raise Unreachable("Unlesbare Antwort der Steuerung") from exc

    def sync(self, body: dict) -> dict:
        return self._json("sync/", body)

    def spec(self, run_id: str, lease: str) -> dict:
        return self._json(f"runs/{run_id}/spec/", {}, lease)

    def image(self, run_id: str, lease: str, content: bytes) -> None:
        self._post(f"runs/{run_id}/image/", content, "image/jpeg", lease)
