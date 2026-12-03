import pytest

from simulation.operations.runner import run_flow
from simulation.scenario import Scenario
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def load(name):
    return Scenario.load(SCENARIO_DIR / f"{name}.json")


@pytest.fixture(scope="module")
def constrained():
    return run_flow(load("flow_constrained"))


@pytest.fixture(scope="module")
def expanded():
    return run_flow(load("flow_expanded"))


@pytest.fixture(scope="module")
def stress():
    return run_flow(load("flow_stress"))


@pytest.fixture(scope="module")
def area_blocked():
    return run_flow(load("flow_area_blocked"))


def test_constrained_summary_is_internally_consistent(constrained):
    summary = constrained.summary
    passengers = summary["passengers"]
    assert summary["admitted_to_processing"] == len(constrained.result.passengers)
    assert (
        passengers["completed_processing_at_horizon"]
        + passengers["unresolved_at_horizon"]
        == summary["admitted_to_processing"]
    )
    assert passengers["reached_post_security_area"] >= passengers["in_waiting_area_at_horizon"]
    assert summary["waiting_area"]["capacity_violations"] == 0
    assert summary["waiting_times_minutes"]["check_in"]["p95"] is not None


def test_same_demand_but_expanded_capacity_reduces_waiting(constrained, expanded):
    assert constrained.summary["demand_requests"] == expanded.summary["demand_requests"]
    assert (
        constrained.summary["admitted_to_processing"]
        == expanded.summary["admitted_to_processing"]
    )
    assert constrained.summary["waiting_times_minutes"]["check_in"]["mean"] > expanded.summary[
        "waiting_times_minutes"
    ]["check_in"]["mean"]
    assert (
        constrained.summary["queues"]["check_in_counter"]["max_length"]
        > expanded.summary["queues"]["check_in_counter"]["max_length"]
    )
    assert (
        constrained.summary["facilities"]["check_in_counter"]["capacity_per_hour"]
        < expanded.summary["facilities"]["check_in_counter"]["capacity_per_hour"]
    )
    assert expanded.summary["costs"]["operating_cost_per_hour"] > constrained.summary[
        "costs"
    ]["operating_cost_per_hour"]


def test_stress_worsens_queues_on_the_same_infrastructure(constrained, stress):
    assert stress.summary["demand_requests"] > constrained.summary["demand_requests"]
    assert (
        stress.summary["queues"]["check_in_counter"]["max_length"]
        > constrained.summary["queues"]["check_in_counter"]["max_length"]
    )
    assert stress.summary["waiting_times_minutes"]["check_in"]["mean"] > constrained.summary[
        "waiting_times_minutes"
    ]["check_in"]["mean"]


def test_finite_waiting_area_blocks_upstream(area_blocked):
    summary = area_blocked.summary
    area = summary["waiting_area"]
    assert area["blocking_events"] > 0
    assert area["blocked_at_horizon"] > 0
    assert area["max_occupancy"] == area["capacity"]
    assert area["capacity_violations"] == 0
    assert summary["passengers"]["blocked_upstream_at_horizon"] == area["blocked_at_horizon"]


def test_flow_does_not_accrue_or_change_infrastructure(constrained):
    assert constrained.summary["costs"]["capital_spent"] == 0
    assert constrained.summary["costs"]["operating_cost_accrued"] == 0
    assert constrained.summary["demand_requests"] == len(
        constrained.demand_run.passengers
    )
