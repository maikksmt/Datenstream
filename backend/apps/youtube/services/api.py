"""HTTP-Zugriff auf Google OAuth und die YouTube Live Streaming API.

Fehlertexte enthalten nie Anfrageinhalte, weil diese Token und Streamschlüssel tragen.
Schreibende Aufrufe werden hier nicht wiederholt: Nach unklarem Ausgang muss der
Aufrufer zuerst abgleichen.
"""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings
from django.db.models import F
from django.utils import timezone

from ..models import QuotaUsage

PACIFIC = ZoneInfo("America/Los_Angeles")
RETRYABLE = {"userRequestsExceedRateLimit", "rateLimitExceeded", "backendError"}
QUOTA = {"quotaExceeded", "dailyLimitExceeded"}


class YouTubeError(Exception):
    def __init__(self, message: str, *, reason: str = "", status: int | None = None):
        super().__init__(message)
        self.reason = reason
        self.status = status


class Rejected(YouTubeError):
    """Eindeutig abgelehnt; der Aufruf hatte keine Wirkung."""


class Transient(YouTubeError):
    """Abgelehnt, später erneut möglich."""


class QuotaExceeded(YouTubeError):
    """Tageskontingent erschöpft."""


class Unclear(YouTubeError):
    """Keine verwertbare Antwort. Der Aufruf kann gewirkt haben."""


class AuthorizationLost(YouTubeError):
    """Token widerrufen oder abgelaufen; der Betreiber muss neu autorisieren."""


@dataclass(frozen=True, slots=True)
class Tokens:
    access: str
    expires_in: int
    refresh: str | None
    scopes: list[str]


def quota_day(now: datetime | None = None):
    return (now or timezone.now()).astimezone(PACIFIC).date()


def count_usage(units: int = 1) -> None:
    day = quota_day()
    QuotaUsage.objects.get_or_create(day=day)
    QuotaUsage.objects.filter(day=day).update(units=F("units") + units, calls=F("calls") + 1)


def _reason(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        return ""
    if isinstance(error, str):  # OAuth-Endpunkte
        return error[:60]
    details = error.get("errors") or [{}]
    return str(details[0].get("reason", "") or error.get("status", ""))[:60]


MESSAGES = {
    "liveStreamingNotEnabled": "Der Kanal ist nicht für Livestreams freigeschaltet.",
    "livePermissionBlocked": "Der Kanal darf derzeit keine Livestreams senden.",
    "insufficientLivePermissions": "Die Berechtigung reicht für diese Aktion nicht aus.",
    "insufficientPermissions": "Die Berechtigung reicht für diese Aktion nicht aus.",
    "errorStreamInactive": "YouTube empfängt noch kein Video.",
    "invalidTransition": "Dieser Zustandswechsel ist laut YouTube nicht möglich.",
    "redundantTransition": "Die Sendung ist bereits in diesem Zustand.",
    "liveBroadcastNotFound": "Die Sendung existiert auf YouTube nicht mehr.",
    "userBroadcastsExceedLimit": "Der Kanal hat zu viele geplante oder laufende Sendungen.",
    "concurrentBroadcastsExceedLimit": "Der Kanal hat zu viele gleichzeitige Sendungen.",
}


class GoogleClient:
    def __init__(self, *, transport: httpx.BaseTransport | None = None):
        config = settings.YOUTUBE
        self._config = config
        self._http = httpx.Client(
            timeout=httpx.Timeout(20, connect=5),
            headers={"Accept": "application/json", "User-Agent": "Datenstream/0.2"},
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self._http.close()

    # --- OAuth --------------------------------------------------------------------

    def _token(self, data: dict) -> Tokens:
        payload = {
            "client_id": self._config["CLIENT_ID"],
            "client_secret": self._config["CLIENT_SECRET"],
            **data,
        }
        try:
            response = self._http.post(self._config["TOKEN_URL"], data=payload)
        except httpx.TransportError as exc:
            raise Transient(f"Google ist nicht erreichbar ({type(exc).__name__}).") from exc
        if response.status_code >= 500 or response.status_code == 429:
            raise Transient(f"Google antwortete mit HTTP {response.status_code}.")
        if response.status_code != 200:
            reason = _reason(response)
            if reason in ("invalid_grant", "admin_policy_enforced"):
                raise AuthorizationLost(
                    "Google hat die Berechtigung widerrufen oder sie ist abgelaufen.",
                    reason=reason,
                )
            raise Rejected(
                f"Google hat die Anfrage abgelehnt ({reason or response.status_code}).",
                reason=reason,
                status=response.status_code,
            )
        try:
            body = response.json()
            return Tokens(
                access=body["access_token"],
                expires_in=int(body["expires_in"]),
                refresh=body.get("refresh_token"),
                scopes=str(body.get("scope", "")).split(),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise Rejected("Unerwartete Antwort von Google.") from exc

    def exchange(self, code: str, verifier: str) -> Tokens:
        return self._token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self._config["REDIRECT_URI"],
            }
        )

    def refresh(self, refresh_token: str) -> Tokens:
        return self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def revoke(self, token: str) -> bool:
        """True, wenn Google den Widerruf bestätigt oder das Token schon ungültig war."""
        try:
            response = self._http.post(self._config["REVOKE_URL"], data={"token": token})
        except httpx.TransportError:
            return False
        return response.status_code == 200 or _reason(response) == "invalid_token"

    # --- Data API -----------------------------------------------------------------

    def call(self, method: str, path: str, access: str, *, params: dict, body: dict | None = None):
        count_usage()
        try:
            response = self._http.request(
                method,
                f"{self._config['API_URL']}/{path}",
                params=params,
                json=body,
                headers={"Authorization": f"Bearer {access}"},
            )
        except httpx.TransportError as exc:
            text = f"Keine Antwort von YouTube ({type(exc).__name__})."
            # Ohne Verbindung kam der Auftrag sicher nicht an.
            unsent = isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout)
            raise (Transient if method == "GET" or unsent else Unclear)(text) from exc
        status, reason = response.status_code, ""
        if status == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise Unclear("Unlesbare Antwort von YouTube.") from exc
        if status == 204:
            return {}
        reason = _reason(response)
        text = MESSAGES.get(reason, f"YouTube meldet {reason or 'einen Fehler'} (HTTP {status}).")
        if status == 401:
            raise AuthorizationLost(text, reason=reason, status=status)
        if reason in QUOTA:
            QuotaUsage.objects.filter(day=quota_day()).update(exhausted_at=timezone.now())
            raise QuotaExceeded("Das YouTube-Tageskontingent ist erschöpft.", reason=reason)
        if status == 429 or reason in RETRYABLE:
            raise Transient(text, reason=reason, status=status)
        if status >= 500:
            raise (Transient if method == "GET" else Unclear)(text, reason=reason, status=status)
        raise Rejected(text, reason=reason, status=status)
