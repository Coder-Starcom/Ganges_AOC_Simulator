from __future__ import annotations

import pytest

from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.scenario import Scenario

from optimisation.plans import Plan, realise_plan


@pytest.fixture(scope="module")
def setup():
    catalog = FacilityCatalog.load()
    scenario = Scenario.load("data/scenarios/flight_bottleneck.json")
    infrastructure = AirportInfrastructure.from_scenario(scenario, catalog=catalog)
    return catalog, infrastructure.state


def test_empty_plan_is_a_no_op(setup):
    catalog, state = setup
    realised = realise_plan(state, catalog, Plan.empty())
    assert realised.feasible
    assert realised.capex == 0
    assert realised.state.to_dict() == state.to_dict()
    assert realised.actions == ()


def test_construct_uses_real_engine_and_charges_capex(setup):
    catalog, state = setup
    plan = Plan.empty().with_construct(FacilityType.CHECK_IN_COUNTER, 2)
    realised = realise_plan(state, catalog, plan)
    assert realised.feasible
    assert realised.capex == 500_000
    assert realised.state.units(FacilityType.CHECK_IN_COUNTER) == state.units(
        FacilityType.CHECK_IN_COUNTER
    ) + 2
    assert realised.actions[0]["action"] == "construct"
    assert realised.actions[0]["units"] == 2
    assert realised.available_budget_after == state.economy.available_budget - 500_000
    # The caller's immutable state is untouched.
    assert state.units(FacilityType.CHECK_IN_COUNTER) == 2


def test_upgrade_targets_lowest_eligible_unit(setup):
    catalog, state = setup
    plan = Plan.empty().with_upgrade(FacilityType.CHECK_IN_COUNTER, 1)
    realised = realise_plan(state, catalog, plan)
    assert realised.feasible
    assert realised.capex == 75_000
    upgraded = realised.state.facility("CHK-01")
    assert upgraded.upgrade_level == 1
    assert upgraded.capacity == 60
    assert realised.state.facility("CHK-02").upgrade_level == 0
    assert realised.actions[0]["facility_id"] == "CHK-01"


def test_construct_then_upgrade_new_units(setup):
    catalog, state = setup
    plan = Plan.empty().with_construct(FacilityType.CHECK_IN_COUNTER, 1).with_upgrade(
        FacilityType.CHECK_IN_COUNTER, 3
    )
    realised = realise_plan(state, catalog, plan)
    assert realised.feasible
    # Two existing + one new unit can absorb exactly three upgrades.
    assert realised.state.units(FacilityType.CHECK_IN_COUNTER) == 3
    assert realised.capex == 250_000 + 3 * 75_000


def test_over_budget_plan_is_infeasible_and_leaves_state_untouched(setup):
    catalog, state = setup
    plan = Plan.empty().with_construct(FacilityType.GATE, 4)  # 32,000,000 > 30,000,000
    realised = realise_plan(state, catalog, plan)
    assert not realised.feasible
    assert "insufficient budget" in realised.error
    assert realised.state is None
    assert state.units(FacilityType.GATE) == 5


def test_facility_limit_is_enforced_by_engine(setup):
    catalog, state = setup
    plan = Plan.empty().with_construct(FacilityType.SECURITY_LANE, 20)
    realised = realise_plan(state, catalog, plan)
    assert not realised.feasible
    assert "facility limit" in realised.error


def test_gate_upgrades_are_rejected(setup):
    catalog, state = setup
    plan = Plan.empty().with_upgrade(FacilityType.GATE, 1)
    realised = realise_plan(state, catalog, plan)
    assert not realised.feasible
    assert "cannot be upgraded" in realised.error


def test_plan_round_trips_and_rejects_bad_counts():
    plan = Plan.empty().with_construct(FacilityType.WAITING_AREA, 2).with_upgrade(
        FacilityType.SECURITY_LANE, 1
    )
    assert Plan.from_dict(plan.to_dict()) == plan
    assert plan.total_actions == 3
    with pytest.raises(ValueError):
        Plan.empty().with_construct(FacilityType.GATE, 0)
    with pytest.raises(ValueError):
        Plan.from_dict({"construct": {"gate": -1}})
