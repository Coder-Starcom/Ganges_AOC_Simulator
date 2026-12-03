"""Typed passenger entities with explicit validation.

A passenger demand request is not a booking. These models stop at the request
and candidate-itinerary stage; revenue management and travel processes belong to
later milestones.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

AIRPORT_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")
PASSENGER_ID_PATTERN = re.compile(r"^PAX-\d{6}$")


class PassengerValidationError(ValueError):
    """Raised when a passenger entity is internally inconsistent."""


class PassengerCategory(str, Enum):
    LEISURE = "leisure"
    BUSINESS = "business"
    EARLY_BOOKER = "early_booker"
    LATE_BOOKER = "late_booker"
    CONNECTING = "connecting"


class PassengerStatus(str, Enum):
    DEMAND_REQUESTED = "demand_requested"
    ITINERARY_AVAILABLE = "itinerary_available"
    UNSERVED = "unserved"


def _validate_airport_code(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not AIRPORT_CODE_PATTERN.fullmatch(value):
        raise PassengerValidationError(
            f"{field_name} must be a three-letter uppercase airport code, got {value!r}"
        )


def _validate_aware_datetime(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise PassengerValidationError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise PassengerValidationError(f"{field_name} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ItineraryLeg:
    origin: str
    destination: str
    distance_km: float

    def __post_init__(self):
        _validate_airport_code(self.origin, "leg origin")
        _validate_airport_code(self.destination, "leg destination")
        if self.origin == self.destination:
            raise PassengerValidationError("an itinerary leg cannot start and end at the same airport")
        if not isinstance(self.distance_km, (int, float)) or not math.isfinite(self.distance_km):
            raise PassengerValidationError("leg distance must be a finite number")
        if self.distance_km <= 0:
            raise PassengerValidationError("leg distance must be positive")


@dataclass(frozen=True, slots=True)
class CandidateItinerary:
    """A basic candidate itinerary attached to a demand request."""

    legs: tuple[ItineraryLeg, ...]

    def __post_init__(self):
        if not isinstance(self.legs, tuple) or not self.legs:
            raise PassengerValidationError("a candidate itinerary needs at least one leg")
        for first, second in zip(self.legs, self.legs[1:]):
            if first.destination != second.origin:
                raise PassengerValidationError("itinerary legs must be contiguous")

    @property
    def origin(self) -> str:
        return self.legs[0].origin

    @property
    def destination(self) -> str:
        return self.legs[-1].destination

    @property
    def connections(self) -> int:
        return len(self.legs) - 1

    @property
    def total_distance_km(self) -> float:
        return round(sum(leg.distance_km for leg in self.legs), 2)

    def route_text(self) -> str:
        return "|".join(f"{leg.origin}>{leg.destination}" for leg in self.legs)


@dataclass(frozen=True, slots=True)
class GenerationMetadata:
    """Reproducibility metadata for a generated request."""

    scenario_id: str
    seed: int
    sequence: int
    tick_index: int
    demand_rate_per_day: float
    category_probability: float

    def __post_init__(self):
        if not isinstance(self.scenario_id, str) or not self.scenario_id:
            raise PassengerValidationError("scenario_id must be a non-empty string")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise PassengerValidationError("seed must be an integer")
        if not isinstance(self.sequence, int) or self.sequence < 0:
            raise PassengerValidationError("sequence must be a non-negative integer")
        if not isinstance(self.tick_index, int) or self.tick_index < 0:
            raise PassengerValidationError("tick_index must be a non-negative integer")
        if not math.isfinite(self.demand_rate_per_day) or self.demand_rate_per_day < 0:
            raise PassengerValidationError("demand_rate_per_day must be finite and non-negative")
        if not 0.0 <= self.category_probability <= 1.0:
            raise PassengerValidationError("category_probability must be in [0, 1]")


@dataclass(frozen=True, slots=True)
class Passenger:
    passenger_id: str
    origin: str
    destination: str
    requested_travel_date: date
    preferred_departure_time: datetime
    category: PassengerCategory
    willingness_to_pay: float
    booking_time: datetime
    baggage_required: bool
    connection_preference: bool
    status: PassengerStatus
    metadata: GenerationMetadata
    itinerary: CandidateItinerary | None = None
    price_sensitivity: float = 1.0
    schedule_flexibility_minutes: int = 120
    unserved_reason: str | None = None

    def __post_init__(self):
        if not isinstance(self.passenger_id, str) or not PASSENGER_ID_PATTERN.fullmatch(
            self.passenger_id
        ):
            raise PassengerValidationError(
                f"passenger_id must look like PAX-000001, got {self.passenger_id!r}"
            )
        _validate_airport_code(self.origin, "origin")
        _validate_airport_code(self.destination, "destination")
        if self.origin == self.destination:
            raise PassengerValidationError("origin and destination must differ")
        if not isinstance(self.requested_travel_date, date) or isinstance(
            self.requested_travel_date, datetime
        ):
            raise PassengerValidationError("requested_travel_date must be a date")
        _validate_aware_datetime(self.preferred_departure_time, "preferred_departure_time")
        _validate_aware_datetime(self.booking_time, "booking_time")
        if self.preferred_departure_time.date() != self.requested_travel_date:
            raise PassengerValidationError(
                "requested_travel_date must match preferred_departure_time's date"
            )
        if self.preferred_departure_time <= self.booking_time:
            raise PassengerValidationError("preferred departure must be after booking time")
        if not isinstance(self.category, PassengerCategory):
            raise PassengerValidationError("category must be a PassengerCategory")
        if not isinstance(self.status, PassengerStatus):
            raise PassengerValidationError("status must be a PassengerStatus")
        if not isinstance(self.baggage_required, bool):
            raise PassengerValidationError("baggage_required must be a bool")
        if not isinstance(self.connection_preference, bool):
            raise PassengerValidationError("connection_preference must be a bool")
        if self.category is PassengerCategory.CONNECTING and not self.connection_preference:
            raise PassengerValidationError("connecting passengers must prefer a connection")
        if not isinstance(self.willingness_to_pay, (int, float)) or isinstance(
            self.willingness_to_pay, bool
        ):
            raise PassengerValidationError("willingness_to_pay must be numeric")
        if not math.isfinite(self.willingness_to_pay) or self.willingness_to_pay <= 0:
            raise PassengerValidationError("willingness_to_pay must be finite and positive")
        if not math.isfinite(self.price_sensitivity) or self.price_sensitivity <= 0:
            raise PassengerValidationError("price_sensitivity must be finite and positive")
        if not isinstance(self.schedule_flexibility_minutes, int) or self.schedule_flexibility_minutes < 0:
            raise PassengerValidationError("schedule_flexibility_minutes must be non-negative")
        if not isinstance(self.metadata, GenerationMetadata):
            raise PassengerValidationError("metadata must be GenerationMetadata")
        if self.itinerary is not None:
            if not isinstance(self.itinerary, CandidateItinerary):
                raise PassengerValidationError("itinerary must be CandidateItinerary or None")
            if self.itinerary.origin != self.origin or self.itinerary.destination != self.destination:
                raise PassengerValidationError("itinerary endpoints must match the demand request")
        if self.status is PassengerStatus.ITINERARY_AVAILABLE and self.itinerary is None:
            raise PassengerValidationError(
                "itinerary_available status requires a candidate itinerary"
            )
        if self.status is PassengerStatus.UNSERVED:
            if not self.unserved_reason:
                raise PassengerValidationError("unserved status requires a reason")
            if self.itinerary is not None:
                raise PassengerValidationError("unserved demand must not carry an itinerary")
        elif self.unserved_reason is not None:
            raise PassengerValidationError("unserved_reason is only valid for unserved demand")

    @property
    def lead_time_hours(self) -> float:
        """Time between booking request and preferred departure."""
        return round(
            (self.preferred_departure_time - self.booking_time).total_seconds() / 3600.0,
            3,
        )

    def to_record(self) -> dict[str, object]:
        """Flatten the entity for CSV/JSON output."""
        itinerary = self.itinerary
        return {
            "passenger_id": self.passenger_id,
            "origin": self.origin,
            "destination": self.destination,
            "requested_travel_date": self.requested_travel_date.isoformat(),
            "preferred_departure_time": self.preferred_departure_time.isoformat(),
            "category": self.category.value,
            "willingness_to_pay": round(float(self.willingness_to_pay), 2),
            "booking_time": self.booking_time.isoformat(),
            "baggage_required": self.baggage_required,
            "connection_preference": self.connection_preference,
            "status": self.status.value,
            "price_sensitivity": round(float(self.price_sensitivity), 4),
            "schedule_flexibility_minutes": self.schedule_flexibility_minutes,
            "lead_time_hours": self.lead_time_hours,
            "itinerary": itinerary.route_text() if itinerary else "",
            "connections": itinerary.connections if itinerary else "",
            "itinerary_distance_km": itinerary.total_distance_km if itinerary else "",
            "unserved_reason": self.unserved_reason or "",
            "scenario_id": self.metadata.scenario_id,
            "seed": self.metadata.seed,
            "sequence": self.metadata.sequence,
            "tick_index": self.metadata.tick_index,
            "demand_rate_per_day": round(float(self.metadata.demand_rate_per_day), 6),
            "category_probability": round(float(self.metadata.category_probability), 6),
        }
