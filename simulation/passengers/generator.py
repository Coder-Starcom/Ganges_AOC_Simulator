"""Reproducible Poisson passenger-demand generation.

The generator models *demand requests*, not bookings. It advances the
deterministic simulation clock in fixed ticks and draws arrivals from a Poisson
process for every active route and passenger category.

Expected demand per route and day is:

    base_daily_rate * demand_intensity

because the time-of-day and day-of-week shapes are normalised to mean 1.0.
Category shares split that total, and each category's lead-time distribution
determines when its requests book relative to the requested departure.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np

from simulation.airport.network import AirportNetwork, NetworkPath
from simulation.core import clock as clock_module
from simulation.core.rng import RandomStreams
from simulation.passengers.categories import (
    LEAD_TIME_BUCKETS,
    effective_lead_time_weights,
    normalised_hour_weights,
    profile_for,
)
from simulation.passengers.models import (
    CandidateItinerary,
    GenerationMetadata,
    ItineraryLeg,
    Passenger,
    PassengerCategory,
    PassengerStatus,
    PassengerValidationError,
)
from simulation.scenario import Scenario, ScenarioValidationError

MIN_NOTICE_HOURS = 2.0
CATEGORY_ORDER = tuple(PassengerCategory)


def draw_poisson_count(
    rng: np.random.Generator, rate_per_day: float, interval_minutes: int
) -> int:
    """Draw N(t) ~ Poisson(rate_per_day * interval_minutes / 1440)."""
    if not math.isfinite(rate_per_day) or rate_per_day < 0:
        raise PassengerValidationError("rate_per_day must be finite and non-negative")
    if not isinstance(interval_minutes, int) or interval_minutes <= 0:
        raise PassengerValidationError("interval_minutes must be a positive integer")
    expected = rate_per_day * interval_minutes / 1440.0
    return int(rng.poisson(expected))


def _network_path_to_itinerary(path: NetworkPath) -> CandidateItinerary:
    return CandidateItinerary(
        legs=tuple(
            ItineraryLeg(
                origin=leg.origin,
                destination=leg.destination,
                distance_km=leg.distance_km,
            )
            for leg in path.legs
        )
    )


class PassengerDemandGenerator:
    """Generate a deterministic passenger population for one scenario/seed."""

    def __init__(
        self,
        scenario: Scenario,
        network: AirportNetwork,
        seed: int | None = None,
    ):
        self.scenario = scenario
        self.network = network
        self.seed = scenario.random_seed if seed is None else seed
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ScenarioValidationError("seed override must be an integer")
        if not 0 <= self.seed < 2**32:
            raise ScenarioValidationError("seed override must be in [0, 2**32)")

        missing = [
            f"{route.origin}->{route.destination}"
            for route in scenario.routes
            if not network.has_route(route.origin, route.destination)
        ]
        if missing:
            raise ScenarioValidationError(
                f"scenario routes are absent from the validated network: {missing}"
            )

        self.clock = clock_module.SimulationClock(scenario.clock_config)
        self._streams = RandomStreams.from_seed(self.seed)
        self._tod_mean = sum(scenario.time_of_day_multipliers) / 24.0
        self._dow_mean = sum(scenario.day_of_week_multipliers) / 7.0
        self._routes = tuple(
            sorted(scenario.routes, key=lambda route: (route.origin, route.destination))
        )
        self._lead_weights = {
            category: effective_lead_time_weights(
                profile_for(category), scenario.lead_time_multipliers
            )
            for category in CATEGORY_ORDER
        }
        self._hour_weights = {
            category: normalised_hour_weights(profile_for(category))
            for category in CATEGORY_ORDER
        }
        self._passengers: tuple[Passenger, ...] | None = None

    @property
    def passengers(self) -> tuple[Passenger, ...] | None:
        return self._passengers

    def generate(self) -> tuple[Passenger, ...]:
        """Run the full booking window and return passengers in stable ID order."""
        self.clock.reset()
        self._streams = RandomStreams.from_seed(self.seed)
        self._next_sequence = 0
        pending: list[Passenger] = []

        for step in self.clock.iter_steps():
            self._generate_step(step, pending)

        # Stable ordering: time, route, category, then original draw sequence.
        pending.sort(
            key=lambda p: (
                p.booking_time,
                p.origin,
                p.destination,
                p.category.value,
                p.metadata.sequence,
            )
        )
        if len(pending) > 999_999:
            raise PassengerValidationError("more than 999,999 passengers exceed the ID format")

        self._passengers = tuple(
            replace(
                passenger,
                passenger_id=f"PAX-{index:06d}",
                metadata=replace(passenger.metadata, sequence=index),
            )
            for index, passenger in enumerate(pending)
        )
        return self._passengers

    def _generate_step(self, step: clock_module.SimulationStep, pending: list[Passenger]) -> None:
        tod_factor = (
            self.scenario.time_of_day_multipliers[step.start.hour] / self._tod_mean
        )
        dow_factor = (
            self.scenario.day_of_week_multipliers[step.start.weekday()] / self._dow_mean
        )
        step_seconds = step.duration_minutes * 60

        for route in self._routes:
            for category in CATEGORY_ORDER:
                share = self.scenario.category_proportion(category)
                if share <= 0:
                    continue
                rate_per_day = (
                    route.base_daily_rate
                    * share
                    * self.scenario.demand_intensity
                    * tod_factor
                    * dow_factor
                )
                count = draw_poisson_count(
                    self._streams.arrivals, rate_per_day, step.duration_minutes
                )
                for _ in range(count):
                    pending.append(
                        self._build_passenger(
                            route=route,
                            category=category,
                            share=share,
                            rate_per_day=rate_per_day,
                            step=step,
                            step_seconds=step_seconds,
                        )
                    )

    def _build_passenger(
        self,
        *,
        route,
        category: PassengerCategory,
        share: float,
        rate_per_day: float,
        step: clock_module.SimulationStep,
        step_seconds: int,
    ) -> Passenger:
        profile = profile_for(category)
        attributes = self._streams.attributes

        booking_time = step.start + timedelta(
            seconds=float(self._streams.arrivals.random()) * step_seconds
        )
        lead_hours = self._sample_lead_time_hours(category)
        travel_date = (booking_time + timedelta(hours=lead_hours)).date()
        hour = int(attributes.choice(24, p=self._hour_weights[category]))
        minute = int(attributes.integers(0, 60))
        preferred = datetime(
            travel_date.year,
            travel_date.month,
            travel_date.day,
            hour,
            minute,
            tzinfo=step.start.tzinfo,
        )
        # Keep a small booking notice; roll forward rather than produce a past departure.
        notice = timedelta(hours=MIN_NOTICE_HOURS)
        guard = 0
        while preferred <= booking_time + notice:
            preferred += timedelta(days=1)
            guard += 1
            if guard > 400:
                raise PassengerValidationError("could not place a future preferred departure")
        requested_travel_date = preferred.date()

        mean_wtp = profile.wtp_mean_inr * self.scenario.willingness_to_pay_scale
        mu = math.log(mean_wtp) - (profile.wtp_sigma ** 2) / 2.0
        wtp = float(attributes.lognormal(mu, profile.wtp_sigma))
        price_sensitivity = profile.price_sensitivity * self.scenario.price_sensitivity_scale

        itinerary = None
        if profile.requires_connection:
            path = self.network.find_connection(route.origin, route.destination)
            if path is None:
                status = PassengerStatus.UNSERVED
                reason = "no_feasible_connection"
            else:
                itinerary = _network_path_to_itinerary(path)
                status = PassengerStatus.ITINERARY_AVAILABLE
                reason = None
        else:
            direct = self.network.route(route.origin, route.destination)
            if direct is None:  # guarded in __init__, defensive here
                status = PassengerStatus.UNSERVED
                reason = "no_direct_route"
            else:
                itinerary = CandidateItinerary(
                    legs=(
                        ItineraryLeg(
                            origin=direct.origin,
                            destination=direct.destination,
                            distance_km=direct.distance_km,
                        ),
                    )
                )
                status = PassengerStatus.ITINERARY_AVAILABLE
                reason = None

        sequence = self._sequence_counter()
        return Passenger(
            passenger_id=f"PAX-{sequence:06d}",
            origin=route.origin,
            destination=route.destination,
            requested_travel_date=requested_travel_date,
            preferred_departure_time=preferred,
            category=category,
            willingness_to_pay=wtp,
            booking_time=booking_time,
            baggage_required=bool(attributes.random() < profile.baggage_probability),
            connection_preference=profile.requires_connection,
            status=status,
            metadata=GenerationMetadata(
                scenario_id=self.scenario.scenario_id,
                seed=self.seed,
                sequence=sequence,
                tick_index=step.index,
                demand_rate_per_day=rate_per_day,
                category_probability=share,
            ),
            itinerary=itinerary,
            price_sensitivity=price_sensitivity,
            schedule_flexibility_minutes=profile.schedule_flexibility_minutes,
            unserved_reason=reason,
        )

    def _sample_lead_time_hours(self, category: PassengerCategory) -> float:
        weights = self._lead_weights[category]
        buckets = list(weights)
        probabilities = [weights[bucket] for bucket in buckets]
        bucket = str(self._streams.attributes.choice(buckets, p=probabilities))
        low, high = LEAD_TIME_BUCKETS[bucket]
        return float(self._streams.attributes.uniform(low, high))

    def _sequence_counter(self) -> int:
        value = getattr(self, "_next_sequence", 0)
        self._next_sequence = value + 1
        return value
