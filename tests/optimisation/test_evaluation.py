from __future__ import annotations

import pytest

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.scenario import Scenario

from optimisation.evaluation import ObjectiveConfig, evaluate_plan
from optimisation.plans import Plan


@pytest.fixture(scope="module")
def problem():
    catalog = FacilityCatalog.load()
    network = AirportNetwork.load()
    scenario = Scenario.load("data/scenarios/flight_bottleneck.json")
    infrastructure = AirportInfrastructure.from_scenario(
        scenario, catalog=catalog, network=network
    )
    return scenario, infrastructure.state, catalog, network


def test_no_investment_metrics_are_engine_results(problem):
    scenario, state, catalog, network = problem
    evaluation = evaluate_plan(
        Plan.empty(), scenario, state, catalog, (202,), ObjectiveConfig(), network
    )
    assert evaluation.feasible
    assert evaluation.realised.capex == 0
    row = evaluation.metrics_by_seed[0]
    assert row["admitted_to_processing"] == 525
    assert row["unresolved_at_horizon"] == 130
    assert row["boarded"] == 275
    assert row["waiting_passengers"] > 0
    assert row["total_waiting_minutes"] > 0


def test_objective_is_recomputable_from_reported_components(problem):
    scenario, state, catalog, network = problem
    config = ObjectiveConfig()
    plan = Plan.empty().with_construct(FacilityType.CHECK_IN_COUNTER, 2)
    evaluation = evaluate_plan(plan, scenario, state, catalog, (202, 203), config, network)
    assert evaluation.feasible
    for row in evaluation.metrics_by_seed:
        expected = (
            row["waiting_time_cost"]
            + row["operating_cost_over_horizon"]
            + row["capital_charge"]
            + row["unresolved_passenger_penalty"]
            + row["no_gate_passenger_penalty"]
        )
        assert row["objective"] == pytest.approx(expected, abs=1e-6)
        assert row["waiting_time_cost"] == pytest.approx(
            row["total_waiting_minutes"] * config.waiting_time_value_inr_per_minute
        )
        assert row["capital_charge"] == pytest.approx(
            row["capital_expenditure"] * config.capital_charge_rate
        )
    assert evaluation.objective == pytest.approx(
        sum(row["objective"] for row in evaluation.metrics_by_seed) / 2
    )
    assert evaluation.objective_spread is not None


def test_plan_cost_and_operating_cost_come_from_the_engine(problem):
    scenario, state, catalog, network = problem
    plan = Plan.empty().with_construct(FacilityType.CHECK_IN_COUNTER, 2)
    evaluation = evaluate_plan(plan, scenario, state, catalog, (202,), ObjectiveConfig(), network)
    row = evaluation.metrics_by_seed[0]
    assert row["capital_expenditure"] == 500_000
    assert row["available_budget_after"] == state.economy.available_budget - 500_000
    assert row["operating_cost_over_horizon"] == pytest.approx(
        row["operating_cost_per_hour"] * scenario.simulation.duration_hours
    )


def test_same_plan_and_seed_are_deterministic(problem):
    scenario, state, catalog, network = problem
    plan = Plan.empty().with_upgrade(FacilityType.SECURITY_LANE, 1)
    first = evaluate_plan(plan, scenario, state, catalog, (202,), ObjectiveConfig(), network)
    second = evaluate_plan(plan, scenario, state, catalog, (202,), ObjectiveConfig(), network)
    assert first.metrics_by_seed == second.metrics_by_seed
    assert first.objective == second.objective


def test_infeasible_plan_has_no_metrics(problem):
    scenario, state, catalog, network = problem
    plan = Plan.empty().with_construct(FacilityType.GATE, 10)
    evaluation = evaluate_plan(plan, scenario, state, catalog, (202,), ObjectiveConfig(), network)
    assert not evaluation.feasible
    assert evaluation.metrics_by_seed == ()
    assert evaluation.mean_metrics is None
