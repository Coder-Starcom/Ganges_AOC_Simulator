from pathlib import Path

import pytest

from simulation.flights.runner import run_flights
from simulation.scenario import Scenario

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def load(name):
    return Scenario.load(SCENARIO_DIR / f"{name}.json")


@pytest.fixture(scope="module")
def normal():
    return run_flights(load("flight_normal"))


@pytest.fixture(scope="module")
def gate_constrained():
    return run_flights(load("flight_gate_constrained"))


@pytest.fixture(scope="module")
def bottleneck():
    return run_flights(load("flight_bottleneck"))


@pytest.fixture(scope="module")
def overbooked():
    return run_flights(load("flight_overbooked"))


@pytest.fixture(scope="module")
def unmatched():
    return run_flights(load("flight_unmatched"))


def test_normal_operations_allocate_every_flight(normal):
    summary = normal.summary
    assert summary["schedule"]["scheduled_flights"] == 13
    assert summary["gates"]["allocated_flights"] == 13
    assert summary["gates"]["unallocated_flights"] == []
    assert summary["gates"]["conflict_count"] == 0
    assert summary["flights"]["unallocated"] == 0
    assert summary["passengers"]["outcomes"]["no_gate"] == 0
    assert summary["passengers"]["outcomes"]["no_seat"] == 0
    assert summary["passengers"]["boarded"] > 0
    assert summary["flights"]["load_factor"] is not None


def test_outcomes_partition_admitted_passengers(normal):
    passengers = normal.summary["passengers"]
    assert sum(passengers["outcomes"].values()) == passengers["admitted_to_processing"]
    assert passengers["boarded"] == passengers["outcomes"]["boarded"]
    assert passengers["boarded"] <= passengers["post_security_passengers"]


def test_gate_constraints_create_unallocated_flights_and_no_gate_outcomes(gate_constrained):
    gates = gate_constrained.summary["gates"]
    outcomes = gate_constrained.summary["passengers"]["outcomes"]
    assert gates["gate_count"] == 3
    assert gates["unallocated_flights"]
    assert gates["conflict_count"] == 0
    assert outcomes["no_gate"] > 0
    assert gate_constrained.summary["flights"]["unallocated"] == len(
        gates["unallocated_flights"]
    )


def test_processing_bottleneck_reduces_boarding(normal, bottleneck):
    assert bottleneck.summary["passengers"]["demand_requests"] == normal.summary[
        "passengers"
    ]["demand_requests"]
    assert (
        bottleneck.summary["passengers"]["outcomes"]["not_processed"]
        > normal.summary["passengers"]["outcomes"]["not_processed"]
    )
    assert bottleneck.summary["passengers"]["boarded"] < normal.summary["passengers"][
        "boarded"
    ]
    assert bottleneck.summary["passengers"]["outcomes"]["not_processed"] > 0


def test_overbooked_destination_reports_no_seat(overbooked):
    outcomes = overbooked.summary["passengers"]["outcomes"]
    assert outcomes["no_seat"] > 0
    blr_flights = [
        row
        for row in overbooked.summary["flights"]["rows"]
        if row["destination"] == "BLR"
    ]
    assert len(blr_flights) == 2
    assert all(row["seat_capacity"] == 10 for row in blr_flights)
    assert sum(row["boarded"] for row in blr_flights) == 20


def test_unmatched_destination_is_reported(unmatched):
    outcomes = unmatched.summary["passengers"]["outcomes"]
    assert outcomes["no_scheduled_flight"] > 0
    destinations = {
        row["destination"] for row in unmatched.summary["flights"]["rows"]
    }
    assert "VIE" not in destinations
    assert unmatched.summary["schedule"]["scheduled_flights"] == 12


def test_same_demand_and_infrastructure_produce_same_flow(normal, gate_constrained, overbooked, unmatched):
    reference = normal.summary["flow_fingerprint"]
    for run in (gate_constrained, overbooked, unmatched):
        assert run.summary["flow_fingerprint"] == reference
        assert (
            run.summary["passengers"]["admitted_to_processing"]
            == normal.summary["passengers"]["admitted_to_processing"]
        )


def test_boarding_is_reproducible(normal):
    again = run_flights(load("flight_normal"))
    assert again.summary["boarding_fingerprint"] == normal.summary["boarding_fingerprint"]
    assert again.summary["gates"] == normal.summary["gates"]
    assert again.summary["passengers"]["outcomes"] == normal.summary["passengers"]["outcomes"]


def test_end_to_end_counts_are_consistent(normal):
    end = normal.summary["end_to_end"]
    assert end["boarded"] == normal.summary["passengers"]["boarded"]
    assert end["demand_requests"] >= end["admitted_to_processing"]
    assert (
        end["admitted_to_processing"]
        == end["completed_processing"] + end["still_in_airport_at_horizon"]
    )
    assert normal.summary["passengers"]["outcomes"]["not_processed"] == end[
        "still_in_airport_at_horizon"
    ]
