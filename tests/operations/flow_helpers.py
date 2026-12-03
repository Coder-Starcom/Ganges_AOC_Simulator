"""Small, explicit builders for Milestone 4 tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.facilities import FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.arrivals import AirportArrival
from simulation.operations.flow import AirportFlowSimulator
from simulation.operations.flow_config import (
    ArrivalConfig,
    ArrivalMode,
    FlowConfig,
    ServiceDistribution,
    ServiceTimeConfig,
)
from simulation.passengers.models import (
    CandidateItinerary,
    GenerationMetadata,
    ItineraryLeg,
    Passenger,
    PassengerCategory,
    PassengerStatus,
)

START = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)


def arrival_config(sd_minutes: float = 0.0) -> ArrivalConfig:
    return ArrivalConfig(
        mode=ArrivalMode.REQUEST_TIME,
        offset_mean_minutes=0.0,
        offset_sd_minutes=sd_minutes,
        offset_min_minutes=-5.0,
        offset_max_minutes=5.0,
    )


def make_flow_config(
    *,
    check_in_probability: float = 1.0,
    check_in_if_baggage: bool = True,
    security_required: bool = True,
    waiting_area_required: bool = True,
    lognormal: bool = False,
) -> FlowConfig:
    distribution = (
        ServiceDistribution.LOGNORMAL if lognormal else ServiceDistribution.DETERMINISTIC
    )
    cv = 0.3 if lognormal else 0.0
    return FlowConfig(
        arrivals=arrival_config(),
        service_times={
            FacilityType.CHECK_IN_COUNTER: ServiceTimeConfig(distribution, cv),
            FacilityType.SECURITY_LANE: ServiceTimeConfig(distribution, cv),
        },
        check_in_probability=check_in_probability,
        check_in_if_baggage=check_in_if_baggage,
        security_required=security_required,
        waiting_area_required=waiting_area_required,
    )


def make_infrastructure(
    *,
    counters: int = 1,
    lanes: int = 1,
    waiting_units: int = 1,
    gates: int = 1,
    budget: float = 10_000_000,
) -> AirportInfrastructure:
    facilities = []
    for facility_type, units in (
        ("check_in_counter", counters),
        ("security_lane", lanes),
        ("gate", gates),
        ("waiting_area", waiting_units),
    ):
        if units > 0:
            facilities.append({"facility_type": facility_type, "units": units})
    config = InfrastructureConfig.from_dict(
        {
            "airport": {"code": "DEL", "name": "Test Airport"},
            "starting_capital_inr": budget,
            "operating_cost_period_hours": 8,
            "initial_facilities": facilities,
        }
    )
    return AirportInfrastructure.from_config(config)


def make_passenger(
    index: int,
    arrival: datetime,
    *,
    baggage_required: bool = False,
    origin: str = "DEL",
    destination: str = "BLR",
) -> Passenger:
    preferred = (arrival + timedelta(hours=3)).replace(microsecond=0)
    return Passenger(
        passenger_id=f"PAX-{index:06d}",
        origin=origin,
        destination=destination,
        requested_travel_date=preferred.date(),
        preferred_departure_time=preferred,
        category=PassengerCategory.LEISURE,
        willingness_to_pay=9000.0,
        booking_time=arrival,
        baggage_required=baggage_required,
        connection_preference=False,
        status=PassengerStatus.ITINERARY_AVAILABLE,
        metadata=GenerationMetadata(
            scenario_id="test_flow",
            seed=1,
            sequence=index,
            tick_index=0,
            demand_rate_per_day=1.0,
            category_probability=0.4,
        ),
        itinerary=CandidateItinerary(
            legs=(ItineraryLeg(origin=origin, destination=destination, distance_km=1200.0),)
        ),
    )


def make_arrivals(count: int, *, start: datetime | None = None, spacing_seconds: int = 0):
    start = start or START
    return tuple(
        AirportArrival(
            passenger=make_passenger(index, start + timedelta(seconds=index * spacing_seconds)),
            arrival_time=start + timedelta(seconds=index * spacing_seconds),
        )
        for index in range(count)
    )


def make_simulator(
    *,
    arrivals,
    infrastructure=None,
    config=None,
    start: datetime = START,
    end: datetime | None = None,
    seed: int = 1,
) -> AirportFlowSimulator:
    return AirportFlowSimulator(
        infrastructure=infrastructure or make_infrastructure(),
        arrivals=arrivals,
        config=config or make_flow_config(),
        start=start,
        end=end or start + timedelta(hours=2),
        seed=seed,
        scenario_id="test_flow",
    )
