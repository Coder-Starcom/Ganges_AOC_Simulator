"""Tests for the presentation layer that feeds the 3D digital twin."""

from __future__ import annotations

import pytest

from simulation.flights.runner import run_flights
from simulation.scenario import Scenario
from visualisation.layout import build_layout, build_layout as layout_again
from visualisation.tracks import PHASE_BOARD, PHASE_QUEUE, PHASE_SERVICE
from visualisation.twin import build_twin


@pytest.fixture(scope="module")
def ideal_run():
    return run_flights(Scenario.load("data/scenarios/ideal_morning.json"))


@pytest.fixture(scope="module")
def twin(ideal_run):
    return build_twin(ideal_run.flow_run, ideal_run)


def test_layout_is_deterministic_and_inventory_driven(ideal_run):
    facilities = ideal_run.flow_run.infrastructure.state.facilities
    first = build_layout(facilities)
    second = layout_again(facilities)
    assert first == second
    assert {row["facility_id"] for row in first["facilities"]} == {
        facility.facility_id for facility in facilities
    }
    assert len({tuple(row["stand"]) for row in first["gates"]}) == len(first["gates"])


def test_layout_does_not_invent_unmodelled_types(twin):
    supported = {"check_in_counter", "security_lane", "gate", "waiting_area"}
    assert {row["facility_type"] for row in twin["layout"]["facilities"]} <= supported
    assert any("Runway" in note for note in twin["layout"]["notes"])


def test_tracks_are_complete_and_monotonic(twin):
    passengers = twin["meta"]["passenger_count"]
    assert len(twin["agents"]) == passengers
    assert sum(agent["count"] for agent in twin["agents"]) == passengers
    for agent in twin["agents"]:
        timestamps = [point[0] for point in agent["points"]]
        assert timestamps == sorted(timestamps)
        assert timestamps[0] >= 0.0
        assert timestamps[-1] <= twin["meta"]["duration_minutes"] + 1e-6


def test_queue_positions_are_only_used_while_queueing(twin):
    for agent in twin["agents"]:
        windows = [
            (stage["queued_at"], stage["service_started"])
            for stage in agent["stages"]
            if stage["stage"] in {"Check-in", "Security"}
            and stage["service_started"] is not None
        ]
        queue_times = [
            point[0] for point in agent["points"] if point[4] == PHASE_QUEUE
        ]
        for value in queue_times:
            assert any(
                low - 1e-6 <= value <= high + 1e-6 for low, high in windows
            ), f"{agent['id']} queue point {value} outside {windows}"


def test_service_positions_follow_assigned_channels(twin):
    positions = {
        row["facility_id"]: row["position"] for row in twin["layout"]["facilities"]
    }
    checked = 0
    for agent in twin["agents"]:
        expected = {
            tuple(positions[stage["facility"]])
            for stage in agent["stages"]
            if stage.get("facility") in positions
            and stage.get("service_started") is not None
        }
        actual = {
            (point[1], point[2], point[3])
            for point in agent["points"]
            if point[4] == PHASE_SERVICE
        }
        assert actual <= expected, f"{agent['id']} served at {actual - expected}"
        checked += bool(actual)
    assert checked > 0


def test_boarding_ends_at_the_allocated_gate_door(twin):
    gates = {row["facility_id"]: row for row in twin["layout"]["gates"]}
    boarded = 0
    for agent in twin["agents"]:
        if agent["boarded_at"] is None:
            continue
        assert agent["gate"] in gates
        door = gates[agent["gate"]]["door"]
        last = agent["points"][-1]
        assert last[4] == PHASE_BOARD
        assert all(abs(left - right) < 1e-6 for left, right in zip(last[1:4], door))
        boarded += 1
    assert boarded == twin["kpis"]["boarded"]


def test_series_are_consistent_with_engine_summary(twin, ideal_run):
    series = twin["series"]["series"]
    flow = ideal_run.flow_run.result.summary
    assert series["arrived_cumulative"][-1] == flow["passengers"]["admitted_to_processing"]
    assert series["boarded_cumulative"][-1] == twin["kpis"]["boarded"]
    # Series are sampled; the KPI is the exact instantaneous peak.
    assert max(series["check_in_queue"]) <= twin["kpis"]["max_check_in_queue"]
    assert max(series["security_queue"]) <= twin["kpis"]["max_security_queue"]
    assert max(series["check_in_queue"]) >= twin["kpis"]["max_check_in_queue"] * 0.95
    assert all(value >= 0 for value in series["in_airport"])
    for value in series["check_in_utilisation"] + series["security_utilisation"]:
        assert value is None or 0.0 <= value <= 1.0001


def test_aircraft_only_exist_for_gate_allocations(twin, ideal_run):
    allocations = {
        row.flight_id
        for row in ideal_run.allocation.allocations
    }
    assert len(twin["aircraft"]) == ideal_run.summary["flights"]["operated"]
    for aircraft in twin["aircraft"]:
        assert aircraft["flight_id"] in allocations
        assert aircraft["visible_from"] < aircraft["visible_to"]
        assert aircraft["destination"]


def test_payload_states_which_data_is_not_modelled(twin):
    not_modelled = " ".join(twin["assumptions"]["not_modelled"])
    assert "Flight delay" in not_modelled
    assert "Runway" in not_modelled
    assert "Baggage" in not_modelled
