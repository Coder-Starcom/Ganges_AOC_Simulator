from __future__ import annotations

import pytest

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.scenario import Scenario

from optimisation.evaluation import ObjectiveConfig, evaluate_plan
from optimisation.plans import FACILITY_ORDER, Plan, realise_plan
from optimisation.solver import (
    OptimisationConfig,
    run_optimiser,
    run_optimiser_for_scenario,
)

SCENARIO = "data/scenarios/flight_bottleneck.json"


def small_config(**overrides) -> OptimisationConfig:
    defaults = dict(
        beam_width=1,
        max_depth=1,
        objective=ObjectiveConfig(),
        search_seeds=(202,),
        evaluation_seeds=(202,),
        max_greedy_steps=3,
    )
    defaults.update(overrides)
    return OptimisationConfig(**defaults)


@pytest.fixture(scope="module")
def result():
    return run_optimiser(SCENARIO, config=small_config())


def test_recommended_plan_is_feasible_and_within_budget(result):
    recommended = result.recommended
    assert recommended.feasible
    assert recommended.realised.within_budget
    assert recommended.realised.capex <= result.starting_budget
    assert recommended.metrics_by_seed
    assert recommended.objective <= result.no_investment.objective


def test_baselines_are_valid(result):
    assert result.no_investment.plan == Plan.empty()
    assert result.no_investment.realised.capex == 0
    assert result.greedy_bottleneck.feasible
    assert result.greedy_bottleneck.realised.within_budget
    assert result.greedy_bottleneck.plan.total_actions >= 1
    assert result.solver["greedy_trace"]


def test_optimiser_does_not_mutate_active_infrastructure(result):
    scenario = Scenario.load(SCENARIO)
    catalog = FacilityCatalog.load()
    network = AirportNetwork.load()
    state = AirportInfrastructure.from_scenario(
        scenario, catalog=catalog, network=network
    ).state
    before = state.to_dict()
    plan = result.recommended.plan
    evaluated = evaluate_plan(
        plan, scenario, state, catalog, (202,), ObjectiveConfig(), network
    )
    assert evaluated.feasible
    assert state.to_dict() == before


def test_same_inputs_produce_the_same_plan():
    first = run_optimiser(SCENARIO, config=small_config())
    second = run_optimiser(SCENARIO, config=small_config())
    assert first.recommended.plan == second.recommended.plan
    assert first.recommended.objective == second.recommended.objective
    assert first.greedy_bottleneck.plan == second.greedy_bottleneck.plan


def test_matches_exhaustive_single_action_optimum():
    scenario = Scenario.load(SCENARIO)
    catalog = FacilityCatalog.load()
    network = AirportNetwork.load()
    state = AirportInfrastructure.from_scenario(
        scenario, catalog=catalog, network=network
    ).state
    candidates = [Plan.empty()]
    for facility_type in FACILITY_ORDER:
        candidates.append(Plan.empty().with_construct(facility_type))
        candidates.append(Plan.empty().with_upgrade(facility_type))
    evaluated = [
        evaluate_plan(
            plan, scenario, state, catalog, (202,), ObjectiveConfig(), network
        )
        for plan in candidates
    ]
    feasible = [row for row in evaluated if row.feasible]
    exhaustive_best = min(
        feasible, key=lambda row: (row.objective, row.realised.capex, row.plan.key)
    )

    config = small_config(beam_width=20, max_depth=1)
    result = run_optimiser(SCENARIO, config=config)
    assert result.recommended.objective == pytest.approx(exhaustive_best.objective)
    assert result.recommended.plan == exhaustive_best.plan


def test_zero_budget_returns_no_investment():
    result = run_optimiser(SCENARIO, config=small_config(budget_override=0.0))
    assert result.starting_budget == 0
    assert result.recommended.plan == Plan.empty()
    assert result.recommended.feasible
    assert result.recommended.realised.capex == 0
    assert result.greedy_bottleneck.plan == Plan.empty()


def test_in_memory_scenario_entry_point_matches_path_entry_point():
    config = small_config()
    from_path = run_optimiser(SCENARIO, config=config)
    from_object = run_optimiser_for_scenario(Scenario.load(SCENARIO), config=config)
    assert from_path.recommended.plan == from_object.recommended.plan
    assert from_path.recommended.objective == from_object.recommended.objective
    assert from_path.no_investment.objective == from_object.no_investment.objective
    assert from_path.to_dict()["recommended"] == from_object.to_dict()["recommended"]


def test_plan_realisation_is_independent_of_optimiser(result):
    # The recommended plan must be replayable by someone who only has the state
    # and the catalogue, and must reproduce the reported capital cost.
    scenario = Scenario.load(SCENARIO)
    catalog = FacilityCatalog.load()
    initial = AirportInfrastructure.from_scenario(scenario, catalog=catalog).state
    replay = realise_plan(initial, catalog, result.recommended.plan)
    assert replay.feasible
    assert replay.capex == result.recommended.realised.capex
    assert replay.state.to_dict() == result.recommended.realised.state.to_dict()
