"""Typed, validated synthetic flight schedule.

The repository's staged flight file is synthetic (fixed 180 seats, departures in
one hour, no provenance) and does not align with the flow simulation window, so
Milestone 5 uses an explicit schedule supplied by the scenario. Nothing here is
presented as a real airline timetable.

Times are timezone-aware simulation timestamps. Boarding start/close are derived
from the scheduled departure and validated to lie in a coherent window.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

FLIGHT_ID_PATTERN = re.compile(r"^[A-Z]{2,3}[0-9]{1,4}$")
AIRPORT_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")

FLIGHT_KEYS = {"flight_id", "origin", "destination", "scheduled_departure", "seat_capacity"}
CONFIG_KEYS = {
    "flights",
    "boarding_lead_minutes",
    "boarding_close_minutes",
    "gate_occupancy_before_minutes",
    "gate_occupancy_after_minutes",
}


class FlightScheduleError(ValueError):
    """Raised when a flight schedule is missing fields or internally inconsistent."""


class FlightStatus(str, Enum):
    SCHEDULED = "scheduled"
    BOARDED = "boarded"
    UNALLOCATED = "unallocated"


def _aware(value: object, name: str) -> datetime:
    if not isinstance(value, datetime):
        raise FlightScheduleError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise FlightScheduleError(f"{name} must be timezone-aware")
    return value


@dataclass(frozen=True, slots=True)
class Flight:
    flight_id: str
    origin: str
    destination: str
    scheduled_departure: datetime
    seat_capacity: int
    boarding_start: datetime
    boarding_close: datetime

    def __post_init__(self):
        if not isinstance(self.flight_id, str) or not FLIGHT_ID_PATTERN.fullmatch(
            self.flight_id
        ):
            raise FlightScheduleError(
                f"flight_id must look like GA101, got {self.flight_id!r}"
            )
        for label in ("origin", "destination"):
            value = getattr(self, label)
            if not isinstance(value, str) or not AIRPORT_CODE_PATTERN.fullmatch(value):
                raise FlightScheduleError(
                    f"{label} must be a three-letter uppercase airport code, got {value!r}"
                )
        if self.origin == self.destination:
            raise FlightScheduleError("flight origin and destination must differ")
        _aware(self.scheduled_departure, "scheduled_departure")
        _aware(self.boarding_start, "boarding_start")
        _aware(self.boarding_close, "boarding_close")
        if (
            isinstance(self.seat_capacity, bool)
            or not isinstance(self.seat_capacity, int)
            or self.seat_capacity <= 0
        ):
            raise FlightScheduleError("seat_capacity must be a positive integer")
        if not self.boarding_start < self.boarding_close < self.scheduled_departure:
            raise FlightScheduleError(
                "boarding must satisfy boarding_start < boarding_close < departure"
            )

    @property
    def boarding_minutes(self) -> float:
        return (self.boarding_close - self.boarding_start).total_seconds() / 60.0

    def to_dict(self) -> dict:
        return {
            "flight_id": self.flight_id,
            "origin": self.origin,
            "destination": self.destination,
            "scheduled_departure": self.scheduled_departure.isoformat(),
            "seat_capacity": self.seat_capacity,
            "boarding_start": self.boarding_start.isoformat(),
            "boarding_close": self.boarding_close.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class FlightOperationsConfig:
    """Synthetic schedule plus boarding and gate-occupancy assumptions."""

    flights: tuple[Flight, ...]
    boarding_lead_minutes: int
    boarding_close_minutes: int
    gate_occupancy_before_minutes: int
    gate_occupancy_after_minutes: int

    def __post_init__(self):
        for name in (
            "boarding_lead_minutes",
            "boarding_close_minutes",
            "gate_occupancy_before_minutes",
            "gate_occupancy_after_minutes",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise FlightScheduleError(f"{name} must be a non-negative integer")
        if self.boarding_lead_minutes <= 0:
            raise FlightScheduleError("boarding_lead_minutes must be positive")
        if not 0 <= self.boarding_close_minutes < self.boarding_lead_minutes:
            raise FlightScheduleError(
                "boarding_close_minutes must be non-negative and below boarding_lead_minutes"
            )
        if not isinstance(self.flights, tuple) or not self.flights:
            raise FlightScheduleError("flights must be a non-empty tuple")
        seen: set[str] = set()
        for flight in self.flights:
            if not isinstance(flight, Flight):
                raise FlightScheduleError("every flight must be a Flight")
            if flight.flight_id in seen:
                raise FlightScheduleError(f"duplicate flight id: {flight.flight_id}")
            seen.add(flight.flight_id)

    def ordered_flights(self) -> tuple[Flight, ...]:
        return tuple(
            sorted(self.flights, key=lambda f: (f.scheduled_departure, f.flight_id))
        )

    def to_dict(self) -> dict:
        return {
            "flights": [
                {
                    "flight_id": flight.flight_id,
                    "origin": flight.origin,
                    "destination": flight.destination,
                    "scheduled_departure": flight.scheduled_departure.isoformat(),
                    "seat_capacity": flight.seat_capacity,
                }
                for flight in self.flights
            ],
            "boarding_lead_minutes": self.boarding_lead_minutes,
            "boarding_close_minutes": self.boarding_close_minutes,
            "gate_occupancy_before_minutes": self.gate_occupancy_before_minutes,
            "gate_occupancy_after_minutes": self.gate_occupancy_after_minutes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FlightOperationsConfig":
        if not isinstance(data, dict):
            raise FlightScheduleError("flights must be a JSON object")
        unknown = set(data) - CONFIG_KEYS
        if unknown:
            raise FlightScheduleError(f"unknown flights keys: {sorted(unknown)}")
        missing = CONFIG_KEYS - set(data)
        if missing:
            raise FlightScheduleError(f"missing flights keys: {sorted(missing)}")
        lead = data["boarding_lead_minutes"]
        close = data["boarding_close_minutes"]
        before = data["gate_occupancy_before_minutes"]
        after = data["gate_occupancy_after_minutes"]
        for label, value in (
            ("boarding_lead_minutes", lead),
            ("boarding_close_minutes", close),
            ("gate_occupancy_before_minutes", before),
            ("gate_occupancy_after_minutes", after),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise FlightScheduleError(f"{label} must be an integer")
        if lead <= 0:
            raise FlightScheduleError("boarding_lead_minutes must be positive")
        if close < 0:
            raise FlightScheduleError("boarding_close_minutes must be non-negative")
        if close >= lead:
            raise FlightScheduleError(
                "boarding_close_minutes must be below boarding_lead_minutes"
            )

        raw_flights = data["flights"]
        if not isinstance(raw_flights, list) or not raw_flights:
            raise FlightScheduleError("flights must be a non-empty list")
        flights: list[Flight] = []
        for index, raw in enumerate(raw_flights):
            if not isinstance(raw, dict):
                raise FlightScheduleError(f"flights[{index}] must be an object")
            unknown_flight = set(raw) - FLIGHT_KEYS
            if unknown_flight:
                raise FlightScheduleError(
                    f"unknown keys in flights[{index}]: {sorted(unknown_flight)}"
                )
            missing_flight = FLIGHT_KEYS - set(raw)
            if missing_flight:
                raise FlightScheduleError(
                    f"missing keys in flights[{index}]: {sorted(missing_flight)}"
                )
            try:
                departure = datetime.fromisoformat(raw["scheduled_departure"])
            except (TypeError, ValueError) as exc:
                raise FlightScheduleError(
                    f"invalid scheduled_departure in flights[{index}]: {exc}"
                ) from exc
            flights.append(
                Flight(
                    flight_id=raw["flight_id"],
                    origin=raw["origin"],
                    destination=raw["destination"],
                    scheduled_departure=departure,
                    seat_capacity=raw["seat_capacity"],
                    boarding_start=departure - timedelta(minutes=lead),
                    boarding_close=departure - timedelta(minutes=close),
                )
            )
        return cls(
            flights=tuple(flights),
            boarding_lead_minutes=lead,
            boarding_close_minutes=close,
            gate_occupancy_before_minutes=before,
            gate_occupancy_after_minutes=after,
        )

    def validate_within_window(self, start: datetime, end: datetime) -> None:
        """Require every boarding window and departure to lie inside the run."""
        for flight in self.flights:
            if flight.boarding_start < start:
                raise FlightScheduleError(
                    f"{flight.flight_id} boarding starts before the simulation window"
                )
            if flight.scheduled_departure > end:
                raise FlightScheduleError(
                    f"{flight.flight_id} departs after the simulation window"
                )
