"""Adapter from Milestone 2 demand requests to airport-local arrivals.

Milestone 2 generates route-level demand requests with a booking time and a
preferred departure time, but no airport arrival timetable. This module makes
that gap explicit:

* Only requests whose ``origin`` is the playable airport are admitted to the
  terminal. Requests originating elsewhere are counted, not silently dropped.
* Arrival time is the request's ``booking_time`` plus a configurable synthetic
  offset. The preferred departure time is deliberately **not** used, because
  Milestone 2 does not verify that those departures exist.
* Arrivals before the simulation start are clamped to the start and counted;
  arrivals at or after the horizon are excluded and counted.

The offsets are drawn from a dedicated flow RNG stream, so adding flow logic
cannot change Milestone 2 demand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from simulation.operations.flow_config import ArrivalConfig, FlowError
from simulation.operations.random import FlowRandomStreams
from simulation.passengers.models import Passenger

AIRPORT_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")


@dataclass(frozen=True, slots=True)
class AirportArrival:
    passenger: Passenger
    arrival_time: datetime

    def __post_init__(self):
        if not isinstance(self.passenger, Passenger):
            raise FlowError("arrival passenger must be a Passenger")
        if not isinstance(self.arrival_time, datetime):
            raise FlowError("arrival_time must be a datetime")
        if self.arrival_time.tzinfo is None or self.arrival_time.utcoffset() is None:
            raise FlowError("arrival_time must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ArrivalBuildResult:
    arrivals: tuple[AirportArrival, ...]
    total_requests: int
    departing_requests: int
    excluded_not_originating: int
    not_admitted_after_horizon: int
    clamped_to_start: int

    def to_dict(self) -> dict:
        return {
            "total_demand_requests": self.total_requests,
            "departing_requests": self.departing_requests,
            "excluded_not_originating": self.excluded_not_originating,
            "not_admitted_after_horizon": self.not_admitted_after_horizon,
            "clamped_to_start": self.clamped_to_start,
            "admitted_to_processing": len(self.arrivals),
        }


def build_airport_arrivals(
    passengers: tuple[Passenger, ...],
    airport_code: str,
    config: ArrivalConfig,
    start: datetime,
    end: datetime,
    seed: int,
) -> ArrivalBuildResult:
    """Convert demand requests into deterministic airport arrival events."""
    if not isinstance(config, ArrivalConfig):
        raise FlowError("config must be an ArrivalConfig")
    if not isinstance(airport_code, str) or not AIRPORT_CODE_PATTERN.fullmatch(airport_code):
        raise FlowError("airport_code must be a three-letter uppercase code")
    for label, value in (("start", start), ("end", end)):
        if not isinstance(value, datetime):
            raise FlowError(f"{label} must be a datetime")
        if value.tzinfo is None or value.utcoffset() is None:
            raise FlowError(f"{label} must be timezone-aware")
    if end <= start:
        raise FlowError("end must be after start")

    streams = FlowRandomStreams.from_seed(seed)
    departing = sorted(
        (passenger for passenger in passengers if passenger.origin == airport_code),
        key=lambda passenger: (passenger.booking_time, passenger.passenger_id),
    )
    arrivals: list[AirportArrival] = []
    clamped = 0
    after_horizon = 0
    for passenger in departing:
        # Draw exactly once per departing request, in stable order.
        offset = float(
            streams.arrival_offsets.normal(
                float(config.offset_mean_minutes), float(config.offset_sd_minutes)
            )
        )
        offset = min(max(offset, config.offset_min_minutes), config.offset_max_minutes)
        arrival_time = passenger.booking_time + timedelta(minutes=offset)
        if arrival_time < start:
            arrival_time = start
            clamped += 1
        if arrival_time >= end:
            after_horizon += 1
            continue
        arrivals.append(AirportArrival(passenger=passenger, arrival_time=arrival_time))

    arrivals.sort(key=lambda item: (item.arrival_time, item.passenger.passenger_id))
    return ArrivalBuildResult(
        arrivals=tuple(arrivals),
        total_requests=len(passengers),
        departing_requests=len(departing),
        excluded_not_originating=len(passengers) - len(departing),
        not_admitted_after_horizon=after_horizon,
        clamped_to_start=clamped,
    )
