import copy
import json
from pathlib import Path

import pytest

from simulation.infrastructure.facilities import FacilityType
from simulation.operations.flow_config import (
    ArrivalConfig,
    ServiceTimeConfig,
    FlowConfig,
    FlowError,
)
from simulation.scenario import Scenario, ScenarioValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def valid_flow_dict() -> dict:
    return json.loads(
        (SCENARIO_DIR / "flow_constrained.json").read_text(encoding="utf-8")
    )["flow"]


def test_shipped_flow_config_roundtrip():
    config = FlowConfig.from_dict(valid_flow_dict())
    assert config.check_in_probability == 1.0
    assert config.security_required is True
    assert set(config.service_times) == {
        FacilityType.CHECK_IN_COUNTER,
        FacilityType.SECURITY_LANE,
    }
    assert FlowConfig.from_dict(config.to_dict()) == config
    assert config.to_dict() == valid_flow_dict()


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("arrivals"), "missing flow keys"),
        (lambda d: d.update({"extra": 1}), "unknown flow keys"),
        (lambda d: d["arrivals"].update({"mode": "warp"}), "unknown arrival mode"),
        (lambda d: d["arrivals"].update({"offset_sd_minutes": -1}), "non-negative"),
        (
            lambda d: d["arrivals"].update(
                {"offset_min_minutes": 10.0, "offset_max_minutes": 10.0}
            ),
            "must be below",
        ),
        (
            lambda d: d["arrivals"].update({"offset_mean_minutes": 99.0}),
            "within the offset bounds",
        ),
        (
            lambda d: d["service_times"].pop("check_in_counter"),
            "must define check_in_counter",
        ),
        (
            lambda d: d["service_times"].pop("security_lane"),
            "must define security_lane",
        ),
        (
            lambda d: d["service_times"].update(
                {"gate": {"distribution": "deterministic", "coefficient_of_variation": 0}}
            ),
            "not defined for gate",
        ),
        (lambda d: d.update({"check_in_probability": 1.5}), "in [0, 1]"),
        (lambda d: d.update({"security_required": "yes"}), "must be a bool"),
        (
            lambda d: d["service_times"]["security_lane"].update(
                {"distribution": "deterministic", "coefficient_of_variation": 0.4}
            ),
            "require coefficient_of_variation 0",
        ),
        (
            lambda d: d["service_times"]["security_lane"].update(
                {"coefficient_of_variation": 0.0}
            ),
            "positive coefficient_of_variation",
        ),
        (
            lambda d: d["service_times"]["security_lane"].update({"bogus": 1}),
            "unknown service_times keys",
        ),
    ],
)
def test_invalid_flow_configs_are_rejected(mutate, message):
    data = copy.deepcopy(valid_flow_dict())
    mutate(data)
    with pytest.raises(FlowError) as excinfo:
        FlowConfig.from_dict(data)
    assert message in str(excinfo.value)


def test_flow_config_without_required_stages_needs_no_service_config():
    data = copy.deepcopy(valid_flow_dict())
    data["service_times"] = {}
    data["check_in_probability"] = 0.0
    data["check_in_if_baggage"] = False
    data["security_required"] = False
    config = FlowConfig.from_dict(data)
    assert config.service_times == {}


def test_scenario_rejects_invalid_flow():
    data = json.loads((SCENARIO_DIR / "flow_constrained.json").read_text(encoding="utf-8"))
    data["flow"]["arrivals"]["mode"] = "timetable"
    with pytest.raises(ScenarioValidationError) as excinfo:
        Scenario.from_dict(data)
    assert "invalid flow" in str(excinfo.value)


def test_flow_scenario_roundtrip_preserves_flow():
    scenario = Scenario.load(SCENARIO_DIR / "flow_constrained.json")
    assert scenario.flow is not None
    payload = scenario.to_dict()
    assert "flow" in payload
    restored = Scenario.from_dict(copy.deepcopy(payload))
    assert restored == scenario
    assert restored.flow == scenario.flow


def test_all_shipped_flow_scenarios_load_and_share_demand():
    constrained = Scenario.load(SCENARIO_DIR / "flow_constrained.json")
    expanded = Scenario.load(SCENARIO_DIR / "flow_expanded.json")
    blocked = Scenario.load(SCENARIO_DIR / "flow_area_blocked.json")

    for scenario in (constrained, expanded, blocked):
        assert scenario.flow is not None
        assert scenario.infrastructure is not None
        assert scenario.random_seed == 202
        assert scenario.demand_intensity == 1.8
        assert scenario.routes == constrained.routes

    assert expanded.flow == constrained.flow
    assert expanded.infrastructure.starting_capital_inr != 0
    assert blocked.infrastructure != expanded.infrastructure


def test_deterministic_service_requires_zero_variation():
    with pytest.raises(FlowError):
        ServiceTimeConfig.from_dict(
            {"distribution": "deterministic", "coefficient_of_variation": 0.2}
        )


def test_arrival_config_requires_bounds_around_mean():
    with pytest.raises(FlowError):
        ArrivalConfig.from_dict(
            {
                "mode": "request_time",
                "offset_mean_minutes": 30.0,
                "offset_sd_minutes": 1.0,
                "offset_min_minutes": -5.0,
                "offset_max_minutes": 5.0,
            }
        )
