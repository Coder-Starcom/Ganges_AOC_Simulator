import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from simulation.flights.schedule import (
    Flight,
    FlightOperationsConfig,
    FlightScheduleError,
    FlightStatus,
)
from simulation.scenario import Scenario, ScenarioValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def base_dict() -> dict:
    return json.loads(
        (SCENARIO_DIR / "flight_normal.json").read_text(encoding="utf-8")
    )["flights"]


def test_shipped_schedule_loads_and_derives_boarding_windows():
    config = FlightOperationsConfig.from_dict(base_dict())
    assert len(config.flights) == 13
    first = config.ordered_flights()[0]
    assert first.flight_id == "GA101"
    assert first.boarding_start == first.scheduled_departure - timedelta(minutes=40)
    assert first.boarding_close == first.scheduled_departure - timedelta(minutes=10)
    assert first.boarding_minutes == 30.0
    assert config.to_dict() == base_dict()
    assert FlightOperationsConfig.from_dict(config.to_dict()) == config


def test_flight_status_values_are_distinct():
    assert {status.value for status in FlightStatus} == {"scheduled", "boarded", "unallocated"}


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("flights"), "missing flights keys"),
        (lambda d: d.update({"extra": 1}), "unknown flights keys"),
        (lambda d: d.update({"flights": []}), "non-empty list"),
        (lambda d: d.update({"boarding_lead_minutes": 0}), "must be positive"),
        (lambda d: d.update({"boarding_close_minutes": 60}), "below boarding_lead_minutes"),
        (
            lambda d: d["flights"].append(copy.deepcopy(d["flights"][0])),
            "duplicate flight id",
        ),
        (lambda d: d["flights"][0].update({"flight_id": "ga101"}), "flight_id"),
        (lambda d: d["flights"][0].update({"destination": "DEL"}), "must differ"),
        (lambda d: d["flights"][0].update({"destination": "blr"}), "destination"),
        (lambda d: d["flights"][0].update({"seat_capacity": 0}), "seat_capacity"),
        (
            lambda d: d["flights"][0].update({"scheduled_departure": "2026-06-01T05:00:00"}),
            "timezone-aware",
        ),
        (lambda d: d["flights"][0].update({"extra": 1}), "unknown keys in flights"),
        (lambda d: d["flights"][0].pop("seat_capacity"), "missing keys in flights"),
        (lambda d: d["flights"][0].update({"scheduled_departure": "not-a-time"}), "invalid scheduled_departure"),
    ],
)
def test_invalid_schedules_are_rejected(mutate, message):
    data = copy.deepcopy(base_dict())
    mutate(data)
    with pytest.raises(FlightScheduleError) as excinfo:
        FlightOperationsConfig.from_dict(data)
    assert message in str(excinfo.value)


def test_boarding_window_must_precede_departure():
    departure = datetime(2026, 6, 1, 12, tzinfo=timezone.utc)
    with pytest.raises(FlightScheduleError):
        Flight(
            flight_id="GA999",
            origin="DEL",
            destination="BLR",
            scheduled_departure=departure,
            seat_capacity=180,
            boarding_start=departure,
            boarding_close=departure + timedelta(minutes=10),
        )


def test_schedule_must_fit_inside_simulation_window():
    config = FlightOperationsConfig.from_dict(base_dict())
    scenario = Scenario.load(SCENARIO_DIR / "flight_normal.json")
    start = scenario.simulation.start_time
    end = scenario.clock_config.end_time
    config.validate_within_window(start, end)
    with pytest.raises(FlightScheduleError, match="before the simulation window"):
        config.validate_within_window(start + timedelta(hours=6), end)
    with pytest.raises(FlightScheduleError, match="after the simulation window"):
        config.validate_within_window(start, start + timedelta(hours=1))


def test_flight_scenario_roundtrip_and_demand_only_compatibility():
    scenario = Scenario.load(SCENARIO_DIR / "flight_normal.json")
    assert scenario.flights is not None
    payload = scenario.to_dict()
    assert "flights" in payload
    restored = Scenario.from_dict(copy.deepcopy(payload))
    assert restored == scenario

    demand_only = Scenario.load(SCENARIO_DIR / "low_demand.json")
    assert demand_only.flights is None
    assert "flights" not in demand_only.to_dict()


def test_invalid_flight_scenario_is_wrapped():
    data = json.loads((SCENARIO_DIR / "flight_normal.json").read_text(encoding="utf-8"))
    data["flights"]["flights"][0]["seat_capacity"] = 0
    with pytest.raises(ScenarioValidationError) as excinfo:
        Scenario.from_dict(data)
    assert "invalid flights" in str(excinfo.value)
