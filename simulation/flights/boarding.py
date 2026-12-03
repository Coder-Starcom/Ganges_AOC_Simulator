"""Passenger-to-flight matching and boarding outcomes.

Matching rule (deliberate and explicit): a post-security passenger is eligible
for a scheduled flight when the flight's destination equals the passenger's
demand destination and the passenger reached the post-security area at or before
the flight's boarding close. Flights are processed in scheduled-departure order;
each flight boards eligible, not-yet-boarded passengers in post-security arrival
order (earlier entry first, then passenger ID). Seats are finite.

Milestone 2's ``preferred_departure_time`` is not used for matching because it is
not a verified schedule. Passengers are not bookings and have no guaranteed seat.

Outcomes are distinct: no scheduled flight to the destination, no gate allocated
to any flight to the destination, arrival after every allocated boarding window
closed, no seat remaining on any open allocated flight, and still in airport
processing at the horizon. Unmatched passengers are never dropped silently.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from simulation.flights.gates import GateAllocationResult
from simulation.flights.schedule import Flight, FlightOperationsConfig, FlightStatus
from simulation.operations.flow import FlowResult, ProcessingState


class BoardingError(ValueError):
    """Raised when boarding input is invalid."""


class PassengerOutcome(str, Enum):
    BOARDED = "boarded"
    NO_SCHEDULED_FLIGHT = "no_scheduled_flight"
    NO_GATE = "no_gate"
    LATE_BOARDING = "late_boarding"
    NO_SEAT = "no_seat"
    NOT_PROCESSED = "not_processed"


@dataclass(frozen=True, slots=True)
class PassengerBoarding:
    passenger_id: str
    destination: str
    outcome: PassengerOutcome
    flight_id: str | None
    post_security_at: datetime | None
    boarded_at: datetime | None

    def to_dict(self) -> dict:
        return {
            "passenger_id": self.passenger_id,
            "destination": self.destination,
            "outcome": self.outcome.value,
            "flight_id": self.flight_id or "",
            "post_security_at": (
                self.post_security_at.isoformat() if self.post_security_at else ""
            ),
            "boarded_at": self.boarded_at.isoformat() if self.boarded_at else "",
        }


@dataclass(frozen=True, slots=True)
class FlightOutcome:
    flight_id: str
    destination: str
    scheduled_departure: datetime
    boarding_start: datetime
    boarding_close: datetime
    seat_capacity: int
    gate_id: str | None
    status: FlightStatus
    eligible: int
    boarded: int
    still_processing_at_close: int
    last_boarded_at: datetime | None = None

    @property
    def load_factor(self) -> float:
        return round(self.boarded / self.seat_capacity, 6)

    @property
    def boarding_minutes_before_departure(self) -> float | None:
        if self.last_boarded_at is None:
            return None
        return round(
            (self.scheduled_departure - self.last_boarded_at).total_seconds() / 60.0, 3
        )

    def to_dict(self) -> dict:
        return {
            "flight_id": self.flight_id,
            "destination": self.destination,
            "scheduled_departure": self.scheduled_departure.isoformat(),
            "boarding_start": self.boarding_start.isoformat(),
            "boarding_close": self.boarding_close.isoformat(),
            "seat_capacity": self.seat_capacity,
            "gate_id": self.gate_id or "",
            "status": self.status.value,
            "eligible": self.eligible,
            "boarded": self.boarded,
            "load_factor": self.load_factor,
            "still_processing_at_close": self.still_processing_at_close,
            "last_boarded_at": (
                self.last_boarded_at.isoformat() if self.last_boarded_at else ""
            ),
            "boarding_minutes_before_departure": self.boarding_minutes_before_departure,
        }


@dataclass(frozen=True, slots=True)
class BoardingResult:
    passengers: tuple[PassengerBoarding, ...]
    flights: tuple[FlightOutcome, ...]
    post_security_passengers: int
    last_boarded_at: datetime | None

    def outcome_counts(self) -> dict[str, int]:
        counts = Counter(passenger.outcome.value for passenger in self.passengers)
        return {outcome.value: counts.get(outcome.value, 0) for outcome in PassengerOutcome}

    def to_dict(self) -> dict:
        return {
            "passengers": [passenger.to_dict() for passenger in self.passengers],
            "flights": [flight.to_dict() for flight in self.flights],
            "outcome_counts": self.outcome_counts(),
            "post_security_passengers": self.post_security_passengers,
            "last_boarded_at": self.last_boarded_at.isoformat() if self.last_boarded_at else None,
        }


def boarding_fingerprint(result: BoardingResult) -> str:
    payload = json.dumps(
        [passenger.to_dict() for passenger in result.passengers],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def board_passengers(
    flow_result: FlowResult,
    config: FlightOperationsConfig,
    allocation: GateAllocationResult,
) -> BoardingResult:
    if not isinstance(flow_result, FlowResult):
        raise BoardingError("flow_result must be a FlowResult")
    if not isinstance(config, FlightOperationsConfig):
        raise BoardingError("config must be a FlightOperationsConfig")
    if not isinstance(allocation, GateAllocationResult):
        raise BoardingError("allocation must be a GateAllocationResult")

    flights = config.ordered_flights()
    allocated_ids = {
        allocation.flight_id for allocation in allocation.allocations
    }
    post_security = [
        passenger
        for passenger in flow_result.passengers
        if passenger.waiting_area_entered is not None
    ]
    unresolved = [
        passenger
        for passenger in flow_result.passengers
        if passenger.state is ProcessingState.UNRESOLVED
    ]

    flights_by_destination: dict[str, list[Flight]] = {}
    for flight in flights:
        flights_by_destination.setdefault(flight.destination, []).append(flight)

    assigned: dict[str, str] = {}
    boarded_at: dict[str, datetime] = {}
    flight_board_times: dict[str, datetime] = {}
    eligible_counts: dict[str, int] = {}

    for flight in flights:
        if flight.flight_id not in allocated_ids:
            eligible_counts[flight.flight_id] = 0
            continue
        candidates = [
            passenger
            for passenger in post_security
            if passenger.passenger.passenger_id not in assigned
            if passenger.passenger.destination == flight.destination
            if passenger.waiting_area_entered is not None
            and passenger.waiting_area_entered <= flight.boarding_close
        ]
        candidates.sort(
            key=lambda passenger: (
                passenger.waiting_area_entered,
                passenger.passenger_id,
            )
        )
        eligible_counts[flight.flight_id] = len(candidates)
        seats = flight.seat_capacity
        for passenger in candidates[:seats]:
            assigned[passenger.passenger_id] = flight.flight_id
            entry = passenger.waiting_area_entered
            assert entry is not None
            boarded_at[passenger.passenger_id] = max(entry, flight.boarding_start)
            previous = flight_board_times.get(flight.flight_id)
            if previous is None or boarded_at[passenger.passenger_id] > previous:
                flight_board_times[flight.flight_id] = boarded_at[passenger.passenger_id]

    outcomes: list[PassengerBoarding] = []
    for passenger in post_security:
        passenger_id = passenger.passenger_id
        destination = passenger.passenger.destination
        entry = passenger.waiting_area_entered
        flight_id = assigned.get(passenger_id)
        if flight_id is not None:
            outcome = PassengerOutcome.BOARDED
        else:
            destination_flights = flights_by_destination.get(destination, [])
            if not destination_flights:
                outcome = PassengerOutcome.NO_SCHEDULED_FLIGHT
            else:
                gated = [f for f in destination_flights if f.flight_id in allocated_ids]
                if not gated:
                    outcome = PassengerOutcome.NO_GATE
                elif not any(entry <= f.boarding_close for f in gated):
                    outcome = PassengerOutcome.LATE_BOARDING
                else:
                    outcome = PassengerOutcome.NO_SEAT
        outcomes.append(
            PassengerBoarding(
                passenger_id=passenger_id,
                destination=destination,
                outcome=outcome,
                flight_id=flight_id,
                post_security_at=entry,
                boarded_at=boarded_at.get(passenger_id),
            )
        )

    for passenger in unresolved:
        outcomes.append(
            PassengerBoarding(
                passenger_id=passenger.passenger_id,
                destination=passenger.passenger.destination,
                outcome=PassengerOutcome.NOT_PROCESSED,
                flight_id=None,
                post_security_at=None,
                boarded_at=None,
            )
        )

    outcomes.sort(key=lambda outcome: outcome.passenger_id)
    boarded_by_flight = Counter(assigned.values())
    still_processing: dict[str, int] = {}
    for flight in flights:
        still_processing[flight.flight_id] = sum(
            1
            for passenger in unresolved
            if passenger.passenger.destination == flight.destination
        )

    flight_outcomes = []
    for flight in flights:
        gate = allocation.allocation_for(flight.flight_id)
        flight_outcomes.append(
            FlightOutcome(
                flight_id=flight.flight_id,
                destination=flight.destination,
                scheduled_departure=flight.scheduled_departure,
                boarding_start=flight.boarding_start,
                boarding_close=flight.boarding_close,
                seat_capacity=flight.seat_capacity,
                gate_id=gate.gate_id if gate else None,
                status=(
                    FlightStatus.BOARDED
                    if flight.flight_id in allocated_ids
                    else FlightStatus.UNALLOCATED
                ),
                eligible=eligible_counts.get(flight.flight_id, 0),
                boarded=boarded_by_flight.get(flight.flight_id, 0),
                still_processing_at_close=still_processing[flight.flight_id],
                last_boarded_at=flight_board_times.get(flight.flight_id),
            )
        )

    board_times = [time for time in boarded_at.values()]
    return BoardingResult(
        passengers=tuple(outcomes),
        flights=tuple(flight_outcomes),
        post_security_passengers=len(post_security),
        last_boarded_at=max(board_times) if board_times else None,
    )
