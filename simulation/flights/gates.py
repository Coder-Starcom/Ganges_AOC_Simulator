"""Deterministic gate allocation against the Milestone 3 gate inventory.

Policy (deliberately simple, not an optimiser): process flights in scheduled
departure order, and give each flight the first gate (by facility ID) whose
existing occupancy does not overlap the flight's gate interval. Gate intervals
include the configured occupancy before and after the departure. If no gate is
free the flight is left unallocated; no gate is ever invented.

Overlap uses half-open intervals: intervals that only touch at an endpoint do
not conflict.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from simulation.flights.schedule import Flight, FlightOperationsConfig
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.facilities import FacilityType


class GateError(ValueError):
    """Raised when gate allocation input is invalid."""


@dataclass(frozen=True, slots=True)
class GateAllocation:
    flight_id: str
    gate_id: str
    start: datetime
    end: datetime

    def overlaps(self, other: "GateAllocation") -> bool:
        return self.start < other.end and other.start < self.end

    def to_dict(self) -> dict:
        return {
            "flight_id": self.flight_id,
            "gate_id": self.gate_id,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class GateAllocationResult:
    gates: tuple[str, ...]
    allocations: tuple[GateAllocation, ...]
    unallocated: tuple[Flight, ...]
    conflicts: tuple[tuple[str, str, str], ...]

    @property
    def gate_count(self) -> int:
        return len(self.gates)

    def allocation_for(self, flight_id: str) -> GateAllocation | None:
        for allocation in self.allocations:
            if allocation.flight_id == flight_id:
                return allocation
        return None

    def to_dict(self) -> dict:
        return {
            "gates": list(self.gates),
            "allocations": [allocation.to_dict() for allocation in self.allocations],
            "unallocated_flights": [flight.flight_id for flight in self.unallocated],
            "conflicts": [
                {"flight_a": a, "flight_b": b, "gate_id": gate}
                for a, b, gate in self.conflicts
            ],
        }


def find_conflicts(allocations: tuple[GateAllocation, ...]) -> tuple[tuple[str, str, str], ...]:
    conflicts = []
    ordered = sorted(allocations, key=lambda a: (a.gate_id, a.start, a.flight_id))
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            if second.gate_id != first.gate_id:
                continue
            if first.overlaps(second):
                conflicts.append((first.flight_id, second.flight_id, first.gate_id))
    return tuple(conflicts)


def allocate_gates(
    config: FlightOperationsConfig,
    infrastructure: AirportInfrastructure,
) -> GateAllocationResult:
    if not isinstance(config, FlightOperationsConfig):
        raise GateError("config must be a FlightOperationsConfig")
    if not isinstance(infrastructure, AirportInfrastructure):
        raise GateError("infrastructure must be an AirportInfrastructure")

    gates = tuple(
        facility.facility_id
        for facility in infrastructure.state.facilities_of_type(FacilityType.GATE)
        if facility.is_operational
    )
    if len(gates) != len(set(gates)):  # pragma: no cover - model guarantees this
        raise GateError("duplicate gate facility ids")

    allocations: list[GateAllocation] = []
    unallocated: list[Flight] = []
    for flight in config.ordered_flights():
        start = flight.scheduled_departure - timedelta(
            minutes=config.gate_occupancy_before_minutes
        )
        end = flight.scheduled_departure + timedelta(
            minutes=config.gate_occupancy_after_minutes
        )
        chosen: str | None = None
        for gate_id in gates:
            candidate = GateAllocation(
                flight_id=flight.flight_id, gate_id=gate_id, start=start, end=end
            )
            if all(
                not candidate.overlaps(existing)
                for existing in allocations
                if existing.gate_id == gate_id
            ):
                chosen = gate_id
                break
        if chosen is None:
            unallocated.append(flight)
        else:
            allocations.append(
                GateAllocation(
                    flight_id=flight.flight_id, gate_id=chosen, start=start, end=end
                )
            )

    return GateAllocationResult(
        gates=gates,
        allocations=tuple(allocations),
        unallocated=tuple(unallocated),
        conflicts=find_conflicts(tuple(allocations)),
    )


def gate_utilisation(
    result: GateAllocationResult, start: datetime, end: datetime
) -> float | None:
    """Occupied gate-minutes clipped to the window / available gate-minutes."""
    if result.gate_count == 0:
        return None
    horizon_minutes = (end - start).total_seconds() / 60.0
    if horizon_minutes <= 0:
        raise GateError("end must be after start")
    occupied = 0.0
    for allocation in result.allocations:
        clipped_start = max(allocation.start, start)
        clipped_end = min(allocation.end, end)
        if clipped_end > clipped_start:
            occupied += (clipped_end - clipped_start).total_seconds() / 60.0
    return round(occupied / (result.gate_count * horizon_minutes), 4)
