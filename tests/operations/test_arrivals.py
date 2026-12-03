from datetime import timedelta

import pytest

from simulation.operations.arrivals import build_airport_arrivals
from simulation.operations.flow_config import FlowError
from tests.operations.flow_helpers import arrival_config


def test_only_departing_requests_are_admitted(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time
    end = normal_scenario.clock_config.end_time
    result = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(), start, end, seed=202
    )
    departing = [p for p in normal_run.passengers if p.origin == "DEL"]
    assert result.total_requests == len(normal_run.passengers)
    assert result.departing_requests == len(departing)
    assert result.excluded_not_originating == len(normal_run.passengers) - len(departing)
    assert len(result.arrivals) + result.not_admitted_after_horizon == len(departing)
    assert all(start <= item.arrival_time < end for item in result.arrivals)


def test_arrivals_are_sorted_and_deterministic(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time
    end = normal_scenario.clock_config.end_time
    first = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(), start, end, seed=202
    )
    second = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(), start, end, seed=202
    )
    assert [(a.passenger.passenger_id, a.arrival_time) for a in first.arrivals] == [
        (a.passenger.passenger_id, a.arrival_time) for a in second.arrivals
    ]
    times = [item.arrival_time for item in first.arrivals]
    assert times == sorted(times)


def test_different_seed_changes_arrival_offsets(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time
    end = normal_scenario.clock_config.end_time
    first = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(sd_minutes=10.0), start, end, seed=1
    )
    second = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(sd_minutes=10.0), start, end, seed=2
    )
    assert [(a.passenger.passenger_id, a.arrival_time) for a in first.arrivals] != [
        (a.passenger.passenger_id, a.arrival_time) for a in second.arrivals
    ]


def test_arrivals_before_start_are_clamped_and_counted(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time + timedelta(hours=23)
    end = normal_scenario.clock_config.end_time
    result = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(), start, end, seed=202
    )
    assert result.clamped_to_start > 0
    assert all(item.arrival_time >= start for item in result.arrivals)
    assert any(item.arrival_time == start for item in result.arrivals)


def test_arrivals_at_or_after_horizon_are_excluded(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time
    end = start + timedelta(minutes=30)
    result = build_airport_arrivals(
        normal_run.passengers, "DEL", arrival_config(), start, end, seed=202
    )
    assert result.not_admitted_after_horizon > 0
    assert all(item.arrival_time < end for item in result.arrivals)


def test_unknown_airport_code_is_rejected(normal_scenario, normal_run):
    start = normal_scenario.simulation.start_time
    end = normal_scenario.clock_config.end_time
    with pytest.raises(FlowError):
        build_airport_arrivals(normal_run.passengers, "del", arrival_config(), start, end, 1)
