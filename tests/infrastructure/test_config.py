import copy
import json

import pytest

from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.facilities import FacilityType, InfrastructureError


def base_config_dict() -> dict:
    return {
        "airport": {"code": "DEL", "name": "Indira Gandhi International Airport"},
        "starting_capital_inr": 10_000_000,
        "operating_cost_period_hours": 24,
        "initial_facilities": [
            {"facility_type": "check_in_counter", "units": 3},
            {"facility_type": "security_lane", "units": 1},
        ],
    }


def test_config_roundtrip():
    config = InfrastructureConfig.from_dict(base_config_dict())
    assert config.airport.code == "DEL"
    assert config.operating_cost_period_hours == 24
    assert config.seed_for(FacilityType.CHECK_IN_COUNTER).units == 3
    assert config.seed_for(FacilityType.GATE) is None
    assert InfrastructureConfig.from_dict(config.to_dict()) == config


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("starting_capital_inr"), "missing infrastructure keys"),
        (lambda d: d.update({"extra": 1}), "unknown infrastructure keys"),
        (lambda d: d["airport"].update({"code": "del"}), "airport code"),
        (lambda d: d["airport"].update({"code": "DELX"}), "airport code"),
        (lambda d: d["airport"].pop("name"), "missing infrastructure.airport keys"),
        (lambda d: d["airport"].update({"terminal": 1}), "unknown infrastructure.airport keys"),
        (lambda d: d.update({"starting_capital_inr": -1}), "non-negative"),
        (lambda d: d.update({"operating_cost_period_hours": 0}), "positive integer"),
        (lambda d: d.update({"initial_facilities": []}), "non-empty list"),
        (
            lambda d: d["initial_facilities"].append(
                {"facility_type": "check_in_counter", "units": 1}
            ),
            "duplicate initial facility type",
        ),
        (
            lambda d: d["initial_facilities"].append({"facility_type": "gate"}),
            "missing keys in initial_facilities",
        ),
        (lambda d: d["initial_facilities"][0].update({"units": 0}), "positive integer"),
        (
            lambda d: d["initial_facilities"][0].update({"facility_type": "hangar"}),
            "unknown facility type",
        ),
    ],
)
def test_invalid_configs_are_rejected(mutate, message):
    data = base_config_dict()
    mutate(data)
    with pytest.raises(InfrastructureError) as excinfo:
        InfrastructureConfig.from_dict(data)
    assert message in str(excinfo.value)


def test_config_json_roundtrip_is_byte_stable():
    config = InfrastructureConfig.from_dict(copy.deepcopy(base_config_dict()))
    first = json.dumps(config.to_dict(), sort_keys=True)
    second = json.dumps(
        InfrastructureConfig.from_dict(json.loads(first)).to_dict(), sort_keys=True
    )
    assert first == second
