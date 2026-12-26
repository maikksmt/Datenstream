"""Synthetische Quellantworten in der dokumentierten PEGELONLINE-Struktur."""

import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import httpx

CONFIG = {
    "BASE_URL": "https://quelle.invalid/rest-api/v2",
    "CONNECT_TIMEOUT": 1,
    "READ_TIMEOUT": 1,
    "MAX_RETRIES": 3,
}
NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
UUID_A = "00000000-0000-4000-8000-00000000000a"
UUID_B = "00000000-0000-4000-8000-00000000000b"
UUID_C = "00000000-0000-4000-8000-00000000000c"


class NoGate:
    def __init__(self):
        self.pauses = []
        self.requests = 0

    @contextmanager
    def slot(self):
        self.requests += 1
        yield

    def pause(self, seconds):
        self.pauses.append(seconds)


def reference(code, value, **validity):
    return {"shortname": code, "longname": code, "unit": "cm", "value": value, **validity}


def current(at=NOW, value=100.0, mnw="normal", nsw="unknown"):
    return {
        "timestamp": at.isoformat() if isinstance(at, datetime) else at,
        "value": value,
        "stateMnwMhw": mnw,
        "stateNswHsw": nsw,
    }


def series(code="W", unit="cm", interval=15, **extra):
    return {"shortname": code, "longname": code, "unit": unit, "equidistance": interval, **extra}


def station(uuid=UUID_A, name="TESTPEGEL A", water="TESTFLUSS", lon=7.0, lat=51.0, ts=None, **more):
    data = {
        "uuid": uuid,
        "number": "123",
        "shortname": name,
        "longname": name,
        "km": 12.5,
        "agency": "TESTAMT",
        "water": {"shortname": water, "longname": water},
        "timeseries": [series()] if ts is None else ts,
        **more,
    }
    if lon is not None:
        data |= {"longitude": lon, "latitude": lat}
    return data


def points(start, values, step=15):
    return [
        {"timestamp": (start + timedelta(minutes=step * i)).isoformat(), "value": value}
        for i, value in enumerate(values)
    ]


class FakeSource:
    """Steuerbare Gegenstelle für httpx.MockTransport."""

    def __init__(self):
        self.stations = []
        self.history = {}
        self.etag = ""
        self.requests = []
        self.failures = []  # nacheinander zu liefernde Antworten oder Ausnahmen

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            if failure is not None:
                return failure
        if request.url.path.endswith("/measurements.json"):
            uuid = request.url.path.split("/")[-3]
            data = self.history.get(uuid, [])
            if isinstance(data, httpx.Response):
                return data
            start = datetime.fromisoformat(request.url.params["start"])
            end = datetime.fromisoformat(request.url.params["end"])
            data = [
                p
                for p in data
                if "timestamp" not in p
                or p["timestamp"] == "kaputt"
                or start <= datetime.fromisoformat(p["timestamp"]) <= end
            ]
            return httpx.Response(200, content=json.dumps(data))
        if self.etag and request.headers.get("If-None-Match") == self.etag:
            return httpx.Response(304)
        headers = {"ETag": self.etag} if self.etag else {}
        return httpx.Response(200, content=json.dumps(self.stations), headers=headers)
