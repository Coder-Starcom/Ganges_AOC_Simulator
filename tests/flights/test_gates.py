from datetime import datetime, timedelta, timezone

import pytest

from simulation.flights.gates import (
    GateAllocation,
    GateError,
    allocate_gates,
    find_conflicts,
    gate_utilisation,
)
from simulation.flights.schedule import FlightOperationsConfig
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.state import InfrastructureState
from tests.operations.flow_helpers import make_infrastructure

START = datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)


def schedule(specs, *, lead=40, close=10, before=50, after=20):
    return FlightOperationsConfig.from_dict(
        {
            "boarding_lead_minutes": lead,
            "boarding_close_minutes": close,
            "gate_occupancy_before_minutes": before,
            "gate_occupancy_after_minutes": after,
            "flights": [
                {
                    "flight_id": flight_id,
                    "origin": "DEL",
                    "destination": destination,
                    "scheduled_departure": (START + timedelta(hours=departure_hours)).isoformat(),
                    "seat_capacity": capacity,
                }
                for flight_id, destination, departure_hours, capacity in specs
            ],
        }
    )


def infrastructure_with_gates(gates: int) -> AirportInfrastructure:
    return make_infrastructure(counters=1, lanes=1, waiting_units=1, gates=gates)


def test_every_flight_gets_a_gate_when_capacity_is_sufficient():
    config = schedule(
        [("GA101", "BLR", 6.0, 180), ("GA102", "ATQ", 7.0, 180), ("GA103", "NAG", 8.0, 180)]
    )
    result = allocate_gates(config, infrastructure_with_gates(2))
    assert result.gate_count == 2
    assert [a.flight_id for a in result.allocations] == ["GA101", "GA102", "GA103"]
    assert result.unallocated == ()
    assert result.conflicts == ()
    assert result.allocation_for("GA101").gate_id == "GATE-01"


def test_overlapping_flights_are_unallocated_when_no_gate_is_free():
    config = schedule(
        [("GA101", "BLR", 6.0, 180), ("GA102", "ATQ", 6.0, 180), ("GA103", "NAG", 6.0, 180)]
    )
    one_gate = allocate_gates(config, infrastructure_with_gates(1))
    assert len(one_gate.allocations) == 1
    assert [f.flight_id for f in one_gate.unallocated] == ["GA102", "GA103"]
    assert one_gate.allocation_for("GA101").gate_id == "GATE-01"

    three_gates = allocate_gates(config, infrastructure_with_gates(3))
    assert len(three_gates.allocations) == 3
    assert three_gates.unallocated == ()


def test_touching_occupancy_intervals_do_not_conflict():
    config = schedule(
        [("GA101", "BLR", 6.0, 180), ("GA102", "ATQ", 6.0 + 20 / 60, 180)],
        before=20,
        after=0,
    )
    result = allocate_gates(config, infrastructure_with_gates(1))
    assert len(result.allocations) == 2
    first, second = result.allocations
    assert first.end == second.start
    assert first.gate_id == second.gate_id == "GATE-01"


def test_no_gates_means_no_allocation_and_no_invention():
    config = schedule([("GA101", "BLR", 6.0, 180)])
    infrastructure = make_infrastructure(counters=1, lanes=1, waiting_units=0, gates=0)
    result = allocate_gates(config, infrastructure)
    assert result.gate_count == 0
    assert result.allocations == ()
    assert [f.flight_id for f in result.unallocated] == ["GA101"]
    assert gate_utilisation(result, START, START + timedelta(hours=8)) is None


def test_allocation_is_deterministic_and_sorted_by_departure():
    config = schedule(
        [("GA103", "NAG", 8.0, 180), ("GA101", "BLR", 6.0, 180), ("GA102", "ATQ", 7.0, 180)]
    )
    first = allocate_gates(config, infrastructure_with_gates(2))
    second = allocate_gates(config, infrastructure_with_gates(2))
    assert first == second
    assert [a.flight_id for a in first.allocations] == ["GA101", "GA102", "GA103"]
    assert [a.gate_id for a in first.allocations] == ["GATE-01", "GATE-02", "GATE-01"]


def test_conflict_detection_flags_manual_overlap():
    first = GateAllocation("GA101", "GATE-01", START, START + timedelta(hours=1))
    second = GateAllocation("GA102", "GATE-01", START + timedelta(minutes=30), START + timedelta(hours=2))
    third = GateAllocation("GA103", "GATE-02", START, START + timedelta(hours=1))
    assert find_conflicts((first, second, third)) == (("GA101", "GA102", "GATE-01"),)


def test_gate_utilisation_uses_gate_minutes():
    config = schedule([("GA101", "BLR", 6.0, 180)], before=50, after=20)
    infrastructure = infrastructure_with_gates(2)
    result = allocate_gates(config, infrastructure)
    utilisation = gate_utilisation(result, START, START + timedelta(hours=8))
    assert utilisation == pytest.approx(70.0 / (2 * 480.0), abs=1e-4)


def test_allocation_requires_real_inputs():
    config = schedule([("GA101", "BLR", 6.0, 180)])
    with pytest.raises(GateError):
        allocate_gates(config, object())
    with pytest.raises(GateError):
        allocate_gates("bad", infrastructure_with_gates(1))
