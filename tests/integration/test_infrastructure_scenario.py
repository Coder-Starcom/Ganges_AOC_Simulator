import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from simulation.infrastructure.config import AirportIdentity
from simulation.infrastructure.facilities import InfrastructureError
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.runner import run_scenario
from simulation.scenario import Scenario, ScenarioValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"
NORMAL_FINGERPRINT = "5cf65dae40c84fcd6df65e2101a5e3e33cfc551633e0fddb4dbbeec8ab974d6b"


def test_normal_scenario_carries_grounded_infrastructure(normal_scenario, network):
    config = normal_scenario.infrastructure
    assert config is not None
    assert config.airport.code == "DEL"
    assert config.airport.name == network.airport("DEL").name
    assert config.operating_cost_period_hours == 24

    manager = AirportInfrastructure.from_scenario(normal_scenario, network=network)
    assert manager.airport.name == network.airport("DEL").name
    assert manager.state.capacity_by_type()["check_in_counter"] == 135
    assert manager.state.capacity_by_type()["security_lane"] == 180


def test_infrastructure_does_not_change_demand(normal_scenario, network):
    run = run_scenario(normal_scenario, network=network)
    assert run.summary["total_passengers"] == 1269
    assert run.summary["total_served_with_itinerary"] == 1269
    assert run.summary["total_unserved"] == 0
    assert run.summary["passenger_fingerprint"] == NORMAL_FINGERPRINT


def test_other_demand_scenarios_stay_demand_only():
    for name in ("low_demand", "peak_demand"):
        scenario = Scenario.load(SCENARIO_DIR / f"{name}.json")
        assert scenario.infrastructure is None


def test_scenario_infrastructure_roundtrip(normal_scenario):
    data = normal_scenario.to_dict()
    restored = Scenario.from_dict(copy.deepcopy(data))
    assert restored == normal_scenario
    assert restored.to_dict() == data
    assert restored.infrastructure == normal_scenario.infrastructure


def test_unknown_airport_is_rejected(normal_scenario, network):
    config = normal_scenario.infrastructure
    assert config is not None
    unknown = replace(
        config,
        airport=AirportIdentity(code="ZZZ", name="Nowhere International"),
    )
    broken = replace(normal_scenario, infrastructure=unknown)
    with pytest.raises(InfrastructureError) as excinfo:
        AirportInfrastructure.from_scenario(broken, network=network)
    assert "not present in the validated network" in str(excinfo.value)


def test_invalid_infrastructure_in_scenario_is_rejected():
    data = json.loads((SCENARIO_DIR / "normal_demand.json").read_text(encoding="utf-8"))
    data["infrastructure"]["initial_facilities"][0]["units"] = 0
    with pytest.raises(ScenarioValidationError) as excinfo:
        Scenario.from_dict(data)
    assert "invalid infrastructure" in str(excinfo.value)


def test_scenario_without_infrastructure_can_still_be_built_but_not_infrastructure(
    normal_scenario,
):
    demand_only = replace(normal_scenario, infrastructure=None)
    with pytest.raises(InfrastructureError):
        AirportInfrastructure.from_scenario(demand_only)
