from dataclasses import replace

import numpy as np
import pytest

from simulation.airport.network import Airport, AirportNetwork, Route
from simulation.passengers.generator import PassengerDemandGenerator, draw_poisson_count
from simulation.passengers.models import (
    PassengerCategory,
    PassengerStatus,
    PassengerValidationError,
)
from simulation.passengers.summaries import passenger_fingerprint
from simulation.runner import run_scenario
from simulation.scenario import Scenario, ScenarioValidationError


def test_generated_passengers_are_unique_and_stably_ordered(normal_run):
    passengers = normal_run.passengers
    assert len(passengers) > 500
    assert len({p.passenger_id for p in passengers}) == len(passengers)
    assert [p.passenger_id for p in passengers] == [
        f"PAX-{index:06d}" for index in range(len(passengers))
    ]
    times = [p.booking_time for p in passengers]
    assert times == sorted(times)
    assert all(p.willingness_to_pay > 0 for p in passengers)
    assert all(p.status is not PassengerStatus.DEMAND_REQUESTED for p in passengers)


def test_same_seed_reproduces_identical_records(normal_scenario, network):
    first = run_scenario(normal_scenario, network=network, seed_override=9876)
    second = run_scenario(normal_scenario, network=network, seed_override=9876)
    assert [p.to_record() for p in first.passengers] == [
        p.to_record() for p in second.passengers
    ]
    assert first.summary["passenger_fingerprint"] == second.summary["passenger_fingerprint"]


def test_different_seed_changes_demand(normal_scenario, network):
    first = run_scenario(normal_scenario, network=network, seed_override=1)
    second = run_scenario(normal_scenario, network=network, seed_override=2)
    assert first.summary["passenger_fingerprint"] != second.summary["passenger_fingerprint"]


def test_category_proportions_are_close_to_configuration(normal_run):
    scenario = normal_run.scenario
    total = normal_run.summary["total_passengers"]
    for row in normal_run.summary["by_category"]:
        configured = scenario.category_proportions[row["category"]]
        observed = row["count"] / total
        assert abs(observed - configured) < 0.05, (row["category"], observed, configured)
    assert sum(row["count"] for row in normal_run.summary["by_category"]) == total


def test_categories_have_distinct_economic_and_lead_time_behaviour(normal_run):
    by_category = {}
    for passenger in normal_run.passengers:
        by_category.setdefault(passenger.category, []).append(passenger)

    def mean(values):
        return sum(values) / len(values)

    leisure = by_category[PassengerCategory.LEISURE]
    business = by_category[PassengerCategory.BUSINESS]
    early = by_category[PassengerCategory.EARLY_BOOKER]
    late = by_category[PassengerCategory.LATE_BOOKER]

    assert mean([p.willingness_to_pay for p in business]) > mean(
        [p.willingness_to_pay for p in leisure]
    )
    assert mean([p.price_sensitivity for p in business]) < mean(
        [p.price_sensitivity for p in leisure]
    )
    assert mean([p.lead_time_hours for p in early]) > mean(
        [p.lead_time_hours for p in late]
    )
    assert mean([p.schedule_flexibility_minutes for p in early]) > mean(
        [p.schedule_flexibility_minutes for p in business]
    )


def test_connecting_passengers_receive_a_one_stop_itinerary(normal_run):
    connecting = [
        p for p in normal_run.passengers if p.category is PassengerCategory.CONNECTING
    ]
    assert connecting
    for passenger in connecting:
        assert passenger.connection_preference is True
        if passenger.status is PassengerStatus.ITINERARY_AVAILABLE:
            assert passenger.itinerary is not None
            assert passenger.itinerary.connections == 1
            assert passenger.itinerary.origin == passenger.origin
            assert passenger.itinerary.destination == passenger.destination
        else:
            assert passenger.status is PassengerStatus.UNSERVED
            assert passenger.unserved_reason == "no_feasible_connection"


def test_non_connecting_passengers_receive_direct_itineraries(normal_run):
    for passenger in normal_run.passengers:
        if passenger.category is not PassengerCategory.CONNECTING:
            assert passenger.status is PassengerStatus.ITINERARY_AVAILABLE
            assert passenger.itinerary is not None
            assert passenger.itinerary.connections == 0


def test_demand_requests_are_not_bookings(normal_run):
    assert not hasattr(PassengerStatus, "BOOKED")
    assert {p.status for p in normal_run.passengers} <= {
        PassengerStatus.ITINERARY_AVAILABLE,
        PassengerStatus.UNSERVED,
    }


def test_poisson_count_matches_expected_mean_and_variance():
    rng = np.random.default_rng(12345)
    samples = np.array([draw_poisson_count(rng, 100.0, 1440) for _ in range(20_000)])
    assert abs(samples.mean() - 100.0) < 2.0
    assert abs(samples.var() - 100.0) < 8.0


def test_poisson_count_scales_with_rate_and_interval():
    rng = np.random.default_rng(7)
    base = np.mean([draw_poisson_count(rng, 50.0, 1440) for _ in range(5_000)])
    doubled = np.mean([draw_poisson_count(rng, 100.0, 1440) for _ in range(5_000)])
    quarter = np.mean([draw_poisson_count(rng, 50.0, 360) for _ in range(5_000)])
    assert abs(doubled / base - 2.0) < 0.08
    assert abs(quarter / base - 0.25) < 0.05


@pytest.mark.parametrize("rate", [-1, float("nan")])
def test_poisson_count_rejects_invalid_rate(rate):
    with pytest.raises(PassengerValidationError):
        draw_poisson_count(np.random.default_rng(1), rate, 60)


def test_scenario_routes_must_exist_in_network(normal_scenario, network):
    bad = replace(
        normal_scenario,
        routes=(replace(normal_scenario.routes[0], origin="AAA", destination="BBB"),),
    )
    with pytest.raises(ScenarioValidationError, match="absent from the validated network"):
        PassengerDemandGenerator(bad, network)


def _tiny_network_without_connections() -> AirportNetwork:
    airports = {
        "AAA": Airport("AAA", "A", "A", "AA", 10.0, 10.0),
        "BBB": Airport("BBB", "B", "B", "BB", 11.0, 11.0),
    }
    routes = {("AAA", "BBB"): Route("AAA", "BBB", 150.0)}
    return AirportNetwork(airports, routes)


def test_unserved_connecting_demand_when_no_connection_exists(normal_scenario):
    scenario = Scenario.from_dict(
        {
            **normal_scenario.to_dict(),
            "scenario_id": "no_connections",
            "simulation": {
                "start_time": "2026-06-01T00:00:00+00:00",
                "duration_hours": 24,
                "time_step_minutes": 60,
            },
            "demand_intensity": 10.0,
            "routes": [
                {"origin": "AAA", "destination": "BBB", "base_daily_rate": 100.0}
            ],
            "category_proportions": {
                "leisure": 0.0,
                "business": 0.0,
                "early_booker": 0.0,
                "late_booker": 0.0,
                "connecting": 1.0,
            },
        }
    )
    passengers = PassengerDemandGenerator(
        scenario, _tiny_network_without_connections(), seed=5
    ).generate()
    assert passengers
    assert all(p.status is PassengerStatus.UNSERVED for p in passengers)
    assert all(p.unserved_reason == "no_feasible_connection" for p in passengers)
    assert passenger_fingerprint(passengers)
