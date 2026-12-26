"""HTTP-Adapter für PEGELONLINE REST-API v2. Kennt weder ORM noch Fachmodelle."""

import logging
import random
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from ..contracts import (
    MeasurementBatch,
    RequestGate,
    SourceRateLimited,
    SourceRequestError,
    SourceSchemaError,
    SourceUnavailable,
    StationBatch,
    Validators,
)
from . import parser

logger = logging.getLogger(__name__)

# Längere Pausen werden nicht im Prozess abgewartet, sondern im Budget vermerkt.
MAX_INLINE_WAIT = 30.0
DEFAULT_RATE_LIMIT_PAUSE = 60.0
MAX_PAUSE = 3600.0


def retry_after_seconds(header: str | None, now: datetime) -> float | None:
    if not header:
        return None
    try:
        seconds = float(header)
    except ValueError:
        try:
            target = parsedate_to_datetime(header)
        except (TypeError, ValueError):
            return None
        if target.tzinfo is None:
            target = target.replace(tzinfo=UTC)
        seconds = (target - now).total_seconds()
    if seconds != seconds:  # NaN
        return None
    return min(max(seconds, 0.0), MAX_PAUSE)


class PegelonlineAdapter:
    def __init__(
        self,
        config: dict,
        gate: RequestGate,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ):
        self._gate = gate
        self._sleep = sleep
        self._jitter = jitter
        self._max_retries = config["MAX_RETRIES"]
        read = config["READ_TIMEOUT"]
        self._client = httpx.Client(
            base_url=config["BASE_URL"].rstrip("/") + "/",
            timeout=httpx.Timeout(read, connect=config["CONNECT_TIMEOUT"]),
            headers={"Accept": "application/json", "User-Agent": "Datenstream/0.1"},
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self._client.close()

    # --- öffentliche Schnittstelle ------------------------------------------------

    def fetch_catalog(self, validators: Validators | None = None) -> StationBatch:
        return self._stations(
            {"includeTimeseries": "true", "includeCharacteristicValues": "true"}, validators
        )

    def fetch_current(self, parameter: str, validators: Validators | None = None) -> StationBatch:
        return self._stations(
            {
                "timeseries": parameter,
                "includeTimeseries": "true",
                "includeCurrentMeasurement": "true",
            },
            validators,
        )

    def fetch_window(
        self, external_station_id: str, parameter: str, start: datetime, end: datetime
    ) -> MeasurementBatch:
        station = str(uuid.UUID(external_station_id))
        if not parameter.isalnum():
            raise ValueError("Ungültige Parameterkennung")
        response = self._get(
            f"stations/{station}/{parameter}/measurements.json",
            {
                "start": start.astimezone(UTC).isoformat(timespec="seconds"),
                "end": end.astimezone(UTC).isoformat(timespec="seconds"),
            },
        )
        return parser.parse_measurements(parser.loads(response.content), f"{station}/{parameter}")

    # --- Transport ----------------------------------------------------------------

    def _stations(self, params: dict, validators: Validators | None) -> StationBatch:
        headers = {}
        if validators and validators.etag:
            headers["If-None-Match"] = validators.etag
        if validators and validators.last_modified:
            headers["If-Modified-Since"] = validators.last_modified
        response = self._get("stations.json", params, headers)
        if response.status_code == 304:
            if not headers:
                raise SourceSchemaError("Unerwartete 304-Antwort ohne bedingte Anfrage.")
            return StationBatch(not_modified=True, validators=validators)
        batch = parser.parse_stations(parser.loads(response.content))
        return StationBatch(
            stations=batch.stations,
            issues=batch.issues,
            validators=Validators(
                etag=response.headers.get("ETag", "")[:200],
                last_modified=response.headers.get("Last-Modified", "")[:100],
            ),
        )

    def _get(self, path: str, params: dict, headers: dict | None = None) -> httpx.Response:
        failure = "unbekannter Fehler"
        for attempt in range(self._max_retries + 1):
            wait = 2.0**attempt * (0.5 + self._jitter())
            with self._gate.slot():
                try:
                    response = self._client.get(path, params=params, headers=headers)
                except httpx.TransportError as exc:
                    response, failure = None, type(exc).__name__
            if response is not None:
                status = response.status_code
                if status in (200, 304):
                    return response
                failure = f"HTTP {status}"
                if status != 429 and status < 500:
                    raise SourceRequestError(f"Quelle antwortete mit {failure}.", status)
                retry_after = retry_after_seconds(
                    response.headers.get("Retry-After"), datetime.now(UTC)
                )
                if status == 429 or retry_after:
                    pause = DEFAULT_RATE_LIMIT_PAUSE if retry_after is None else retry_after
                    self._gate.pause(pause)
                    if pause > MAX_INLINE_WAIT:
                        raise SourceRateLimited(f"Quelle verlangt Pause ({failure}).")
                    wait = max(wait, pause)
            if attempt < self._max_retries:
                logger.info("Quellabruf fehlgeschlagen (%s), Versuch %d", failure, attempt + 1)
                self._sleep(wait)
        raise SourceUnavailable(f"Quelle nicht erreichbar ({failure}).")
