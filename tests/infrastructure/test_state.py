import copy
import json
from dataclasses import replace

import pytest

from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.economy import Economy
from simulation.infrastructure.facilities import (
    FacilityStatus,
    FacilityType,
    InfrastructureError,
)
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.state import (
    ActionType,
    ConstructionAction,
    Facility,
    InfrastructureState,
    apply_action,
    build_initial_state,
    construct_facility,
    upgrade_facility,
)


def state_fingerprint(state: InfrastructureState) -> str:
    return json.dumps(state.to_dict(), sort_keys=True)


def test_initial_state_reflects_configuration(config, catalog):
    state = build_initial_state(config, catalog)

    assert state.airport.code == "DEL"
    assert state.units(FacilityType.CHECK_IN_COUNTER) == 3
    assert state.units(FacilityType.GATE) == 2
    assert state.capacity(FacilityType.CHECK_IN_COUNTER) == 3 * 45
    assert state.capacity(FacilityType.WAITING_AREA) == 350
    assert state.economy.starting_capital == 10_000_000
    assert state.economy.available_budget == 10_000_000
    assert state.economy.capital_spent == 0
    assert state.economy.operating_cost_accrued == 0
    assert state.operating_cost_per_hour == pytest.approx(8900.0)


def test_initial_facility_ids_and_ordering_are_stable(config, catalog):
    state = build_initial_state(config, catalog)
    assert [facility.facility_id for facility in state.facilities] == [
        "CHK-01",
        "CHK-02",
        "CHK-03",
        "SEC-01",
        "GATE-01",
        "GATE-02",
        "WAIT-01",
    ]
    assert state.capacity_by_type() == {
        FacilityType.CHECK_IN_COUNTER: 135,
        FacilityType.SECURITY_LANE: 180,
        FacilityType.GATE: 2,
        FacilityType.WAITING_AREA: 350,
    }


def test_initial_state_rejects_too_many_initial_units(config, catalog):
    too_many = replace(
        config,
        initial_facilities=(
            replace(config.initial_facilities[0], units=999),
        ),
    )
    with pytest.raises(InfrastructureError) as excinfo:
        build_initial_state(too_many, catalog)
    assert "exceeds the facility limit" in str(excinfo.value)


def test_initial_state_requires_prerequisite(config, catalog):
    no_security = replace(
        config,
        initial_facilities=(
            config.seed_for(FacilityType.CHECK_IN_COUNTER),
            config.seed_for(FacilityType.WAITING_AREA),
        ),
    )
    with pytest.raises(InfrastructureError) as excinfo:
        build_initial_state(no_security, catalog)
    assert "requires at least one Security lane" in str(excinfo.value)


def test_construct_adds_units_and_charges_capital(config, catalog):
    state = build_initial_state(config, catalog)
    new_state = construct_facility(state, catalog, FacilityType.CHECK_IN_COUNTER, 2)

    assert new_state.units(FacilityType.CHECK_IN_COUNTER) == 5
    assert new_state.capacity(FacilityType.CHECK_IN_COUNTER) == 225
    assert new_state.economy.capital_spent == 500_000
    assert new_state.economy.available_budget == 9_500_000
    assert new_state.economy.operating_cost_accrued == 0
    assert new_state.operating_cost_per_hour == pytest.approx(9700.0)
    assert [f.facility_id for f in new_state.facilities_of_type(FacilityType.CHECK_IN_COUNTER)][-2:] == [
        "CHK-04",
        "CHK-05",
    ]
    # The original state is untouched.
    assert state.units(FacilityType.CHECK_IN_COUNTER) == 3
    assert state.economy.capital_spent == 0


def test_construct_rejects_insufficient_budget_without_mutation(config, catalog):
    poor = replace(config, starting_capital_inr=1000)
    state = build_initial_state(poor, catalog)
    before = state_fingerprint(state)

    with pytest.raises(InfrastructureError) as excinfo:
        construct_facility(state, catalog, FacilityType.CHECK_IN_COUNTER, 1)
    assert "insufficient budget" in str(excinfo.value)
    assert state_fingerprint(state) == before
    assert state.units(FacilityType.CHECK_IN_COUNTER) == 3


def test_construct_rejects_facility_limit_without_mutation(config, catalog):
    full = replace(
        config,
        initial_facilities=(
            replace(config.initial_facilities[0], units=60),
        ),
    )
    state = build_initial_state(full, catalog)
    before = state_fingerprint(state)

    with pytest.raises(InfrastructureError) as excinfo:
        construct_facility(state, catalog, FacilityType.CHECK_IN_COUNTER, 1)
    assert "facility limit" in str(excinfo.value)
    assert state_fingerprint(state) == before


def test_construct_waiting_area_requires_security_lane(config, catalog):
    no_security = replace(
        config,
        initial_facilities=(config.seed_for(FacilityType.CHECK_IN_COUNTER),),
    )
    state = build_initial_state(no_security, catalog)
    before = state_fingerprint(state)

    with pytest.raises(InfrastructureError) as excinfo:
        construct_facility(state, catalog, FacilityType.WAITING_AREA, 1)
    assert "requires at least one" in str(excinfo.value)
    assert state_fingerprint(state) == before


@pytest.mark.parametrize("units", [0, -1, True, 1.5])
def test_construct_rejects_invalid_units(config, catalog, units):
    state = build_initial_state(config, catalog)
    before = state_fingerprint(state)
    with pytest.raises(InfrastructureError):
        construct_facility(state, catalog, FacilityType.CHECK_IN_COUNTER, units)
    assert state_fingerprint(state) == before


def test_upgrade_increases_capacity_and_charges_upgrade_cost(config, catalog):
    state = build_initial_state(config, catalog)
    new_state = upgrade_facility(state, catalog, "CHK-01")

    facility = new_state.facility("CHK-01")
    assert facility.capacity == 60
    assert facility.upgrade_level == 1
    assert new_state.capacity(FacilityType.CHECK_IN_COUNTER) == 150
    assert new_state.economy.capital_spent == 75_000
    assert new_state.economy.operating_cost_accrued == 0
    assert state.facility("CHK-01").capacity == 45


def test_upgrade_rejects_beyond_maximum_capacity_without_mutation(config, catalog):
    state = build_initial_state(config, catalog)
    for _ in range(3):
        state = upgrade_facility(state, catalog, "CHK-01")
    assert state.facility("CHK-01").capacity == 90
    before = state_fingerprint(state)

    with pytest.raises(InfrastructureError) as excinfo:
        upgrade_facility(state, catalog, "CHK-01")
    assert "maximum capacity" in str(excinfo.value)
    assert state_fingerprint(state) == before


def test_upgrade_rejects_non_upgradable_facility(config, catalog):
    state = build_initial_state(config, catalog)
    before = state_fingerprint(state)
    with pytest.raises(InfrastructureError) as excinfo:
        upgrade_facility(state, catalog, "GATE-01")
    assert "cannot be upgraded" in str(excinfo.value)
    assert state_fingerprint(state) == before


def test_upgrade_rejects_unknown_facility(config, catalog):
    state = build_initial_state(config, catalog)
    with pytest.raises(InfrastructureError) as excinfo:
        upgrade_facility(state, catalog, "CHK-99")
    assert "unknown facility id" in str(excinfo.value)


def test_upgrade_rejects_insufficient_budget_without_mutation(config, catalog):
    poor = replace(config, starting_capital_inr=1000)
    state = build_initial_state(poor, catalog)
    before = state_fingerprint(state)
    with pytest.raises(InfrastructureError) as excinfo:
        upgrade_facility(state, catalog, "CHK-01")
    assert "insufficient budget" in str(excinfo.value)
    assert state_fingerprint(state) == before


def test_operating_costs_accrue_separately_from_capital(config, catalog):
    state = build_initial_state(config, catalog)
    state = construct_facility(state, catalog, FacilityType.SECURITY_LANE, 1)
    assert state.economy.capital_spent == 1_500_000
    assert state.economy.operating_cost_accrued == 0

    after_hour = state.accrue_operating_costs(60)
    assert after_hour.economy.operating_cost_accrued == pytest.approx(10_100.0)
    assert after_hour.economy.operating_minutes == 60
    assert after_hour.economy.capital_spent == 1_500_000
    assert after_hour.economy.available_budget == pytest.approx(
        10_000_000 - 1_500_000 - 10_100
    )

    after_half_hour = after_hour.accrue_operating_costs(30)
    assert after_half_hour.economy.operating_cost_accrued == pytest.approx(15_150.0)
    assert after_half_hour.economy.operating_minutes == 90


@pytest.mark.parametrize("minutes", [0, -5, 1.5, True])
def test_operating_cost_rejects_invalid_periods(config, catalog, minutes):
    state = build_initial_state(config, catalog)
    with pytest.raises(InfrastructureError):
        state.operating_cost_for_minutes(minutes)


def test_under_construction_facilities_do_not_add_capacity_or_cost(config, catalog):
    state = build_initial_state(config, catalog)
    planned = Facility(
        facility_id="CHK-04",
        facility_type=FacilityType.CHECK_IN_COUNTER,
        capacity=45,
        operating_cost_per_hour=400,
        status=FacilityStatus.UNDER_CONSTRUCTION,
    )
    state = InfrastructureState(
        airport=state.airport,
        economy=state.economy,
        facilities=state.facilities + (planned,),
    )
    assert state.units(FacilityType.CHECK_IN_COUNTER) == 4
    assert state.capacity(FacilityType.CHECK_IN_COUNTER) == 135
    assert state.operating_cost_per_hour == pytest.approx(8900.0)


def test_state_serialization_roundtrip(config, catalog):
    state = build_initial_state(config, catalog)
    state = construct_facility(state, catalog, FacilityType.CHECK_IN_COUNTER, 2)
    state = upgrade_facility(state, catalog, "SEC-01")
    state = state.accrue_operating_costs(90)

    payload = json.loads(json.dumps(state.to_dict(), sort_keys=True))
    restored = InfrastructureState.from_dict(payload)
    assert restored == state
    assert restored.to_dict() == state.to_dict()


def test_manager_roundtrip_preserves_state(config, catalog):
    manager = AirportInfrastructure.from_config(config, catalog)
    manager.construct(FacilityType.SECURITY_LANE, 1)
    manager.upgrade("WAIT-01")

    restored = AirportInfrastructure.from_dict(
        copy.deepcopy(manager.to_dict()), catalog=catalog
    )
    assert restored.state == manager.state
    assert restored.state.capacity(FacilityType.SECURITY_LANE) == 360
    assert restored.state.facility("WAIT-01").capacity == 500


def test_action_receipt_describes_the_change(config, catalog):
    state = build_initial_state(config, catalog)
    receipt = apply_action(
        state,
        catalog,
        ConstructionAction(
            action_type=ActionType.CONSTRUCT,
            facility_type=FacilityType.GATE,
            units=1,
        ),
    )
    assert receipt.affected_facility_ids == ("GATE-03",)
    assert receipt.capex == 8_000_000
    assert receipt.available_budget_after == 2_000_000
    assert receipt.operating_cost_per_hour_after == pytest.approx(11_400.0)
    assert receipt.state.units(FacilityType.GATE) == 3


def test_apply_action_rejects_over_budget_gate_purchase(config, catalog):
    state = build_initial_state(config, catalog)
    before = state_fingerprint(state)
    with pytest.raises(InfrastructureError) as excinfo:
        apply_action(
            state,
            catalog,
            ConstructionAction(
                action_type=ActionType.CONSTRUCT,
                facility_type=FacilityType.GATE,
                units=2,
            ),
        )
    assert "insufficient budget" in str(excinfo.value)
    assert state_fingerprint(state) == before


def test_action_model_validates_its_own_shape():
    with pytest.raises(InfrastructureError):
        ConstructionAction(action_type=ActionType.CONSTRUCT)
    with pytest.raises(InfrastructureError):
        ConstructionAction(action_type=ActionType.UPGRADE)
    with pytest.raises(InfrastructureError):
        ConstructionAction(
            action_type=ActionType.UPGRADE, facility_id="CHK-01", units=2
        )
    with pytest.raises(InfrastructureError):
        ConstructionAction(
            action_type=ActionType.CONSTRUCT,
            facility_type=FacilityType.GATE,
            facility_id="GATE-01",
        )


def test_manager_updates_only_after_success(config):
    manager = AirportInfrastructure.from_config(config)
    before = state_fingerprint(manager.state)
    with pytest.raises(InfrastructureError):
        manager.construct(FacilityType.GATE, 30)
    assert state_fingerprint(manager.state) == before

    receipt = manager.construct(FacilityType.CHECK_IN_COUNTER, 1)
    assert receipt.affected_facility_ids == ("CHK-04",)
    assert manager.capacity(FacilityType.CHECK_IN_COUNTER) == 180
    assert manager.accrue_operating_costs(60) == pytest.approx(9300.0)


def test_state_rejects_duplicate_facility_ids(config, catalog):
    state = build_initial_state(config, catalog)
    with pytest.raises(InfrastructureError) as excinfo:
        InfrastructureState(
            airport=state.airport,
            economy=state.economy,
            facilities=(state.facilities[0], state.facilities[0]),
        )
    assert "duplicate facility id" in str(excinfo.value)


def test_facility_rejects_mismatched_id_prefix():
    with pytest.raises(InfrastructureError) as excinfo:
        Facility(
            facility_id="SEC-01",
            facility_type=FacilityType.CHECK_IN_COUNTER,
            capacity=45,
            operating_cost_per_hour=400,
        )
    assert "does not match type" in str(excinfo.value)


def test_economy_validates_values():
    with pytest.raises(InfrastructureError):
        Economy(currency="INR", starting_capital=-1)
    with pytest.raises(InfrastructureError):
        Economy(currency="", starting_capital=1)
    with pytest.raises(InfrastructureError):
        Economy(currency="INR", starting_capital=1, operating_minutes=-1)

    economy = Economy(currency="INR", starting_capital=1000)
    assert economy.available_budget == 1000
    assert economy.with_capital_expenditure(250).available_budget == 750
    assert economy.with_operating_cost(100, 60).operating_minutes == 60
    assert economy.with_capital_expenditure(250).operating_cost_accrued == 0
