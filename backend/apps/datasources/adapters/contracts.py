"""Vertrag zwischen Quelladaptern und Fachservices: DTOs, Fehler und Schnittstelle."""

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Protocol


class SourceError(Exception):
    """Basisklasse aller Quellfehler. Meldungen enthalten keine Geheimnisse."""


class SourceUnavailable(SourceError):
    """Transportfehler, 5xx oder Budgetpause; ein späterer Versuch ist sinnvoll."""


class SourceRateLimited(SourceUnavailable):
    """Die Quelle verlangt eine Pause (429/Retry-After)."""


class SourceRequestError(SourceError):
    """4xx: die Anfrage selbst ist falsch oder das Objekt unbekannt."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


class SourceSchemaError(SourceError):
    """Antwort ist grundsätzlich nicht wie dokumentiert aufgebaut."""


@dataclass(frozen=True, slots=True)
class Issue:
    """Isolierter Fehler eines einzelnen Datensatzes."""

    subject: str
    message: str


@dataclass(frozen=True, slots=True)
class MeasurementRecord:
    measured_at: datetime
    value: Decimal | None
    state_mnw_mhw: str | None = None
    state_nsw_hsw: str | None = None


@dataclass(frozen=True, slots=True)
class ReferenceRecord:
    code: str
    name: str
    unit: str
    value: Decimal
    validity: dict


@dataclass(frozen=True, slots=True)
class SeriesRecord:
    code: str
    name: str
    unit: str
    equidistance_minutes: int | None
    gauge_zero: dict | None = None
    comment: dict | None = None
    references: tuple[ReferenceRecord, ...] = ()
    current: MeasurementRecord | None = None


@dataclass(frozen=True, slots=True)
class StationRecord:
    external_id: str
    number: str
    shortname: str
    longname: str
    river_km: Decimal | None
    longitude: float | None
    latitude: float | None
    agency: str
    remark: str
    water_key: str
    water_shortname: str
    water_longname: str
    series: tuple[SeriesRecord, ...] = ()


@dataclass(frozen=True, slots=True)
class Validators:
    etag: str = ""
    last_modified: str = ""


@dataclass(frozen=True, slots=True)
class StationBatch:
    stations: tuple[StationRecord, ...] = ()
    issues: tuple[Issue, ...] = ()
    not_modified: bool = False
    validators: Validators = field(default_factory=Validators)


@dataclass(frozen=True, slots=True)
class MeasurementBatch:
    measurements: tuple[MeasurementRecord, ...] = ()
    issues: tuple[Issue, ...] = ()


class RequestGate(Protocol):
    """Abrufbudget: Der Adapter fragt vor jeder Anfrage um Erlaubnis."""

    def slot(self) -> AbstractContextManager[None]: ...

    def pause(self, seconds: float) -> None: ...


class HydrologyAdapter(Protocol):
    def fetch_catalog(self, validators: Validators | None = None) -> StationBatch: ...

    def fetch_current(
        self, parameter: str, validators: Validators | None = None
    ) -> StationBatch: ...

    def fetch_window(
        self, external_station_id: str, parameter: str, start: datetime, end: datetime
    ) -> MeasurementBatch: ...
