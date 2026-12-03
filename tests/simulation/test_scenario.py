import copy
import json
from pathlib import Path

import pytest

from simulation.scenario import Scenario, ScenarioValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def base_dict():
    return json.loads((SCENARIO_DIR / "normal_demand.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["low_demand", "normal_demand", "peak_demand"])
def test_all_shipped_scenarios_load_and_validate(name):
    scenario = Scenario.load(SCENARIO_DIR / f"{name}.json")
    assert scenario.scenario_id == name
    assert len(scenario.routes) == 20
    assert abs(sum(scenario.category_proportions.values()) - 1.0) < 1e-9
    assert len(scenario.time_of_day_multipliers) == 24
    assert len(scenario.day_of_week_multipliers) == 7
    assert scenario.clock_config.total_steps == 96


def test_scenario_dict_roundtrip():
    scenario = Scenario.load(SCENARIO_DIR / "normal_demand.json")
    restored = Scenario.from_dict(scenario.to_dict())
    assert restored == scenario
    assert restored.to_dict() == scenario.to_dict()


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("name"), "missing scenario keys"),
        (lambda d: d.update({"unexpected": 1}), "unknown scenario keys"),
        (lambda d: d["category_proportions"].update({"leisure": 0.9}), "must sum to 1.0"),
        (lambda d: d.__setitem__("time_of_day_multipliers", [1.0] * 23), "24 values"),
        (lambda d: d.__setitem__("day_of_week_multipliers", [1.0] * 6), "7 values"),
        (lambda d: d["routes"].append(copy.deepcopy(d["routes"][0])), "duplicate route"),
        (lambda d: d["simulation"].update({"time_step_minutes": 7}), "divide"),
        (lambda d: d["simulation"].update({"start_time": "2026-06-01T00:00:00"}), "timezone-aware"),
        (lambda d: d["lead_time_multipliers"].update({"9-12d": 2}), "unknown lead_time_multipliers"),
        (lambda d: d["simulation"].update({"duration_hours": 0}), "positive"),
        (lambda d: d.__setitem__("random_seed", -1), "random_seed"),
    ],
)
def test_invalid_scenarios_are_rejected(mutate, message):
    data = base_dict()
    mutate(data)
    with pytest.raises(ScenarioValidationError) as excinfo:
        Scenario.from_dict(data)
    assert message in str(excinfo.value)


def test_missing_scenario_file_is_reported():
    with pytest.raises(ScenarioValidationError):
        Scenario.load(SCENARIO_DIR / "does_not_exist.json")


def test_demand_only_scenario_serialisation_omits_infrastructure():
    """Milestone 2 scenarios must serialise exactly as they did before M3."""
    scenario = Scenario.load(SCENARIO_DIR / "low_demand.json")
    assert scenario.infrastructure is None
    payload = scenario.to_dict()
    assert "infrastructure" not in payload
    assert Scenario.from_dict(payload) == scenario


def test_normal_scenario_serialisation_keeps_infrastructure():
    scenario = Scenario.load(SCENARIO_DIR / "normal_demand.json")
    payload = scenario.to_dict()
    assert "infrastructure" in payload
    assert payload["infrastructure"]["airport"]["code"] == "DEL"
    assert Scenario.from_dict(payload) == scenario
