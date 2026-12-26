import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from apps.datasources.adapters.contracts import (
    SourceRateLimited,
    SourceRequestError,
    SourceSchemaError,
    SourceUnavailable,
    Validators,
)
from apps.datasources.adapters.pegelonline import parser
from apps.datasources.adapters.pegelonline.client import retry_after_seconds

from .helpers import NOW, UUID_A, UUID_B, current, points, reference, series, station


def test_network_is_blocked():
    with pytest.raises(AssertionError, match="gesperrt"):
        httpx.get("https://pegelonline.wsv.de/")


def test_window_parameters_are_encoded(adapter, upstream):
    adapter.fetch_window(UUID_A, "W", NOW - timedelta(hours=1), NOW)
    url = str(upstream.requests[0].url)
    assert f"/rest-api/v2/stations/{UUID_A}/W/measurements.json?" in url
    assert "start=2026-01-15T11%3A00%3A00%2B00%3A00" in url
    assert "+" not in url


def test_rejects_unexpected_station_identifier(adapter, upstream):
    with pytest.raises(ValueError):
        adapter.fetch_window("../../admin", "W", NOW - timedelta(hours=1), NOW)
    assert upstream.requests == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-07-01T12:00:00+02:00", datetime(2026, 7, 1, 10, tzinfo=UTC)),
        ("2026-01-01T12:00:00+01:00", datetime(2026, 1, 1, 11, tzinfo=UTC)),
        # Doppelte Stunde beim Ende der Sommerzeit bleibt unterscheidbar.
        ("2026-10-25T02:30:00+02:00", datetime(2026, 10, 25, 0, 30, tzinfo=UTC)),
        ("2026-10-25T02:30:00+01:00", datetime(2026, 10, 25, 1, 30, tzinfo=UTC)),
    ],
)
def test_timestamps_become_utc(text, expected):
    assert parser.parse_timestamp(text) == expected


@pytest.mark.parametrize("text", ["2026-07-01T12:00:00", "gestern", "", None, 5])
def test_timestamps_without_offset_are_rejected(text):
    with pytest.raises(ValueError):
        parser.parse_timestamp(text)


def test_non_finite_numbers_are_rejected():
    with pytest.raises(SourceSchemaError):
        parser.loads(b'[{"timestamp": "2026-01-01T00:00:00Z", "value": NaN}]')


def test_measurements_keep_negative_and_null_and_isolate_errors():
    payload = parser.loads(
        b"""[
        {"timestamp": "2026-01-01T00:00:00+01:00", "value": -12.5},
        {"timestamp": "2026-01-01T00:15:00+01:00", "value": null},
        {"timestamp": "2026-01-01T00:30:00+01:00", "value": 0},
        {"timestamp": "2026-01-01T00:45:00", "value": 5},
        {"timestamp": "2026-01-01T01:00:00+01:00"},
        {"timestamp": "2026-01-01T01:15:00+01:00", "value": "7"},
        {"timestamp": "2026-01-01T01:30:00+01:00", "value": 1e30}
        ]"""
    )
    batch = parser.parse_measurements(payload, "x")
    assert [r.value for r in batch.measurements] == [Decimal("-12.5"), None, Decimal(0)]
    assert len(batch.issues) == 4


def test_catalog_isolates_broken_records(adapter, upstream):
    upstream.stations = [
        station(ts=[series(), {"longname": "ohne Kürzel"}], unbekanntesFeld=1),
        {"shortname": "ohne UUID"},
        station(UUID_B, lon=999.0),
    ]
    batch = adapter.fetch_catalog()
    assert [s.external_id for s in batch.stations] == [UUID_A, UUID_B]
    assert [s.code for s in batch.stations[0].series] == ["W"]
    assert batch.stations[1].longitude is None
    assert len(batch.issues) == 3


def test_reference_validity_keeps_original_precision(adapter, upstream):
    upstream.stations = [
        station(
            ts=[series(characteristicValues=[reference("HHW", 900.0, occurrences=["1946-02"])])]
        )
    ]
    found = adapter.fetch_catalog().stations[0].series[0].references[0]
    assert found.validity == {"occurrences": ["1946-02"]}


def test_unknown_source_state_is_preserved(adapter, upstream):
    upstream.stations = [station(ts=[series(currentMeasurement=current(mnw="neuer-status"))])]
    record = adapter.fetch_current("W").stations[0].series[0].current
    assert record.state_mnw_mhw == "neuer-status"


@pytest.mark.parametrize("body", [b"<html>", b"{}", b'[{"kaputt": 1}]'])
def test_schema_errors_are_not_retried(adapter, upstream, body):
    upstream.failures = [httpx.Response(200, content=body)]
    with pytest.raises(SourceSchemaError):
        adapter.fetch_catalog()
    assert len(upstream.requests) == 1


def test_conditional_request(adapter, upstream):
    upstream.stations, upstream.etag = [station()], '"abc"'
    first = adapter.fetch_catalog()
    assert first.validators == Validators(etag='"abc"')
    assert adapter.fetch_catalog(first.validators).not_modified
    assert upstream.requests[1].headers["If-None-Match"] == '"abc"'


@pytest.mark.parametrize(
    "failure", [httpx.ReadTimeout("t"), httpx.ConnectError("c"), httpx.Response(503)]
)
def test_transient_errors_are_retried(adapter, upstream, failure):
    upstream.history[UUID_A] = points(NOW, [1.0])
    upstream.failures = [failure]
    batch = adapter.fetch_window(UUID_A, "W", NOW, NOW + timedelta(hours=1))
    assert len(batch.measurements) == 1
    assert len(upstream.requests) == 2


def test_retries_are_limited(adapter, upstream):
    upstream.failures = [httpx.ReadTimeout("t")] * 10
    with pytest.raises(SourceUnavailable):
        adapter.fetch_catalog()
    assert len(upstream.requests) == 4


@pytest.mark.parametrize("status", [400, 404, 302])
def test_client_errors_are_not_retried(adapter, upstream, status):
    upstream.failures = [httpx.Response(status)]
    with pytest.raises(SourceRequestError) as info:
        adapter.fetch_window(UUID_A, "W", NOW - timedelta(hours=1), NOW)
    assert info.value.status_code == status
    assert len(upstream.requests) == 1


def test_long_retry_after_pauses_the_budget(adapter, upstream):
    upstream.failures = [httpx.Response(429, headers={"Retry-After": "600"})]
    with pytest.raises(SourceRateLimited):
        adapter.fetch_catalog()
    assert adapter._gate.pauses == [600.0]
    assert len(upstream.requests) == 1


def test_short_retry_after_is_awaited(adapter, upstream):
    upstream.stations = [station()]
    upstream.failures = [httpx.Response(429, headers={"Retry-After": "7"})]
    waits = []
    adapter._sleep = waits.append
    assert adapter.fetch_catalog().stations
    assert waits == [7.0]


def test_retry_after_formats():
    assert retry_after_seconds("Thu, 15 Jan 2026 12:01:00 GMT", NOW) == 60
    assert retry_after_seconds("999999", NOW) == 3600
    assert retry_after_seconds("-5", NOW) == 0
    assert retry_after_seconds("nan", NOW) is None
    assert retry_after_seconds("Unsinn", NOW) is None


def test_values_and_texts_fit_the_database():
    batch = parser.parse_measurements(
        [{"timestamp": "2026-01-15T12:00:00Z", "value": Decimal("99999999.9999999")}], "x"
    )
    assert not batch.measurements and len(batch.issues) == 1
    comment = {"shortDescription": "a\x00b", "longDescription": "\x00"}
    data = station(ts=[series(comment=comment, gaugeZero={"unit": "m\x00"})])
    parsed = parser.parse_stations(parser.loads(json.dumps([data]).encode())).stations[0]
    assert parsed.series[0].comment == {"short": "ab", "long": ""}
    assert parsed.series[0].gauge_zero == {"unit": "m"}
