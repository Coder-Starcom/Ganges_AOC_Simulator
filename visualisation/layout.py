"""Deterministic schematic airport layout used to place 3D objects.

Coordinates are metres in a right-handed system: +X east, +Y up, +Z airside
(the terminal grows from the landside entrance at negative Z towards the gates at
positive Z). The layout is *schematic*: it is generated from the facility
inventory actually present in the engine run, so every counter, lane, waiting
area and gate drawn corresponds to a facility that exists in the model.

The layout is not part of the simulation model and never changes a metric.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from simulation.infrastructure.facilities import FacilityType
from simulation.infrastructure.state import Facility

# -- terminal envelope -------------------------------------------------------

TERMINAL_MIN_X = -82.0
TERMINAL_MAX_X = 82.0
TERMINAL_MIN_Z = -60.0
TERMINAL_MAX_Z = 50.0
TERMINAL_HEIGHT = 12.0

ENTRANCE = (0.0, 0.0, -64.0)
APRON_MIN_Z = 50.0
APRON_MAX_Z = 116.0
SITE_HALF_SIZE = 170.0

CHECK_IN_ROW_Z = -40.0
SECURITY_ROW_Z = -6.0
WAITING_MIN_Z = 8.0
WAITING_MAX_Z = 38.0

GATE_ROWS_Z = (64.0, 88.0, 112.0)
GATES_PER_ROW = 6
AIRCRAFT_OFFSET_Z = 17.0

_PREFIX_ORDER = {
    FacilityType.CHECK_IN_COUNTER: 0,
    FacilityType.SECURITY_LANE: 1,
    FacilityType.GATE: 2,
    FacilityType.WAITING_AREA: 3,
}


@dataclass(frozen=True, slots=True)
class QueueZone:
    """Serpentine waiting area in front of a shared FIFO queue.

    The engine keeps one FIFO queue per facility *type*, not per unit. The
    visual queue is therefore one serpentine zone in front of the counters or
    lanes. A passenger's slot is their real rank in that queue.
    """

    centre_x: float
    origin_z: float
    columns: int
    column_spacing: float
    row_spacing: float
    max_slots: int

    def position(self, rank: int) -> tuple[float, float, float]:
        index = max(0, min(int(rank), self.max_slots - 1))
        row = index // self.columns
        column = index % self.columns
        if row % 2 == 1:
            column = self.columns - 1 - column
        x = self.centre_x + (column - (self.columns - 1) / 2.0) * self.column_spacing
        z = self.origin_z - row * self.row_spacing
        return (round(x, 3), 0.0, round(z, 3))

    def to_dict(self) -> dict:
        return {
            "centre_x": self.centre_x,
            "origin_z": self.origin_z,
            "columns": self.columns,
            "column_spacing": self.column_spacing,
            "row_spacing": self.row_spacing,
            "max_slots": self.max_slots,
        }


CHECK_IN_QUEUE = QueueZone(
    centre_x=0.0,
    origin_z=-44.5,
    columns=12,
    column_spacing=1.9,
    row_spacing=1.15,
    max_slots=12 * 14,
)

SECURITY_QUEUE = QueueZone(
    centre_x=0.0,
    origin_z=-8.5,
    columns=20,
    column_spacing=1.5,
    row_spacing=0.9,
    max_slots=20 * 26,
)

BLOCKED_ZONE = QueueZone(
    centre_x=0.0,
    origin_z=2.0,
    columns=14,
    column_spacing=1.4,
    row_spacing=1.0,
    max_slots=14 * 10,
)


def _spread(count: int, per_row: int, pitch: float) -> list[tuple[float, int]]:
    """Return ``(x, row)`` for ``count`` units laid out in centred rows."""
    if count <= 0:
        return []
    rows = math.ceil(count / per_row)
    result: list[tuple[float, int]] = []
    for index in range(count):
        row = index // per_row
        column = index % per_row
        in_row = min(per_row, count - row * per_row)
        x = (column - (in_row - 1) / 2.0) * pitch
        result.append((round(x, 3), row))
    return result


def _counter_positions(count: int) -> list[tuple[float, float, float]]:
    per_row = 15
    pitch = 9.0
    spots = _spread(count, per_row, pitch)
    return [(x, 0.0, CHECK_IN_ROW_Z + row * 6.0) for x, row in spots]


def _lane_positions(count: int) -> list[tuple[float, float, float]]:
    per_row = 12
    pitch = 12.0
    spots = _spread(count, per_row, pitch)
    return [(x, 0.0, SECURITY_ROW_Z - row * 7.0) for x, row in spots]


def _gate_positions(count: int) -> list[tuple[float, float, float]]:
    spots = _spread(count, GATES_PER_ROW, 26.0)
    return [
        (x, 0.0, GATE_ROWS_Z[min(row, len(GATE_ROWS_Z) - 1)] + max(0, row - 2) * 22.0)
        for x, row in spots
    ]


def _waiting_positions(count: int) -> list[tuple[float, float, float]]:
    """Waiting areas are storage, not seats: give each unit a floor patch."""
    spots = _spread(count, 3, 34.0)
    return [(x, 0.0, 12.0 + row * 12.0) for x, row in spots]


def _seat_position(passenger_id: str, zone_index: int = 0) -> tuple[float, float, float]:
    """Stable illustrative seat inside the post-security area.

    The engine tracks occupants, not seat identity, so seat placement is a
    deterministic presentation choice derived from the passenger ID.
    """
    digest = 0
    for char in passenger_id:
        digest = (digest * 131 + ord(char)) & 0xFFFFFFFF
    columns = 24
    column = digest % columns
    row = (digest // columns) % 7
    x = -52.0 + column * 4.5
    z = WAITING_MIN_Z + 2.5 + row * 3.4 + (zone_index % 2) * 0.4
    return (round(x, 3), 0.0, round(z, 3))


def _boarding_door(gate_position: tuple[float, float, float]) -> tuple[float, float, float]:
    x, _, z = gate_position
    return (x, 0.0, z + 12.0)


def _aircraft_position(gate_position: tuple[float, float, float]) -> tuple[float, float, float]:
    x, _, z = gate_position
    return (x, 0.0, z + AIRCRAFT_OFFSET_Z)


def _walk(start, end, via=(), kind: str = "walk") -> list[dict]:
    """Polyline through optional waypoints, as layout-only presentation data."""
    points = [start, *via, end]
    return {"kind": kind, "points": [list(point) for point in points]}


def build_layout(facilities: tuple[Facility, ...] | list[Facility]) -> dict:
    """Build the layout payload for one engine inventory."""
    ordered = sorted(facilities, key=lambda f: (_PREFIX_ORDER[f.facility_type], f.facility_id))
    placements: list[dict] = []
    gate_placements: list[dict] = []

    counters = [f for f in ordered if f.facility_type is FacilityType.CHECK_IN_COUNTER]
    lanes = [f for f in ordered if f.facility_type is FacilityType.SECURITY_LANE]
    gates = [f for f in ordered if f.facility_type is FacilityType.GATE]
    areas = [f for f in ordered if f.facility_type is FacilityType.WAITING_AREA]

    check_in_positions = _counter_positions(len(counters))
    for facility, position in zip(counters, check_in_positions):
        placements.append(
            {
                "facility_id": facility.facility_id,
                "facility_type": facility.facility_type.value,
                "label": f"Counter {facility.facility_id.split('-')[-1]}",
                "position": list(position),
                "capacity": facility.capacity,
                "capacity_unit": "passengers/hour",
                "operating_cost_per_hour": float(facility.operating_cost_per_hour),
                "upgrade_level": facility.upgrade_level,
                "queue_zone": CHECK_IN_QUEUE.to_dict(),
            }
        )

    lane_positions = _lane_positions(len(lanes))
    for facility, position in zip(lanes, lane_positions):
        placements.append(
            {
                "facility_id": facility.facility_id,
                "facility_type": facility.facility_type.value,
                "label": f"Lane {facility.facility_id.split('-')[-1]}",
                "position": list(position),
                "capacity": facility.capacity,
                "capacity_unit": "passengers/hour",
                "operating_cost_per_hour": float(facility.operating_cost_per_hour),
                "upgrade_level": facility.upgrade_level,
                "queue_zone": SECURITY_QUEUE.to_dict(),
            }
        )

    gate_positions = _gate_positions(len(gates))
    for facility, position in zip(gates, gate_positions):
        door = _boarding_door(position)
        stand = _aircraft_position(position)
        gate = {
            "facility_id": facility.facility_id,
            "facility_type": facility.facility_type.value,
            "label": facility.facility_id,
            "position": list(position),
            "door": list(door),
            "stand": list(stand),
            "capacity": facility.capacity,
            "capacity_unit": "aircraft stands",
            "operating_cost_per_hour": float(facility.operating_cost_per_hour),
            "upgrade_level": facility.upgrade_level,
        }
        placements.append(gate)
        gate_placements.append(gate)

    area_positions = _waiting_positions(len(areas))
    for index, (facility, position) in enumerate(zip(areas, area_positions)):
        placements.append(
            {
                "facility_id": facility.facility_id,
                "facility_type": facility.facility_type.value,
                "label": f"Waiting area {index + 1}",
                "position": list(position),
                "capacity": facility.capacity,
                "capacity_unit": "persons",
                "operating_cost_per_hour": float(facility.operating_cost_per_hour),
                "upgrade_level": facility.upgrade_level,
                "zone_index": index,
            }
        )

    return {
        "units": "metres",
        "site": {
            "half_size": SITE_HALF_SIZE,
            "terminal": {
                "min_x": TERMINAL_MIN_X,
                "max_x": TERMINAL_MAX_X,
                "min_z": TERMINAL_MIN_Z,
                "max_z": TERMINAL_MAX_Z,
                "height": TERMINAL_HEIGHT,
            },
            "apron": {"min_z": APRON_MIN_Z, "max_z": APRON_MAX_Z},
        },
        "entrance": list(ENTRANCE),
        "queue_zones": {
            "check_in_counter": CHECK_IN_QUEUE.to_dict(),
            "security_lane": SECURITY_QUEUE.to_dict(),
            "blocked_upstream": BLOCKED_ZONE.to_dict(),
        },
        "facilities": placements,
        "gates": gate_placements,
        "walkways": {
            "entry_to_check_in": {
                "kind": "walk",
                "points": [
                    list(ENTRANCE),
                    [0.0, 0.0, -50.0],
                    [0.0, 0.0, -44.5],
                ],
            },
            "check_in_to_security": _walk(
                (0.0, 0.0, -40.0), (0.0, 0.0, -10.0), via=[(0.0, 0.0, -26.0)]
            ),
            "security_to_waiting": _walk(
                (0.0, 0.0, -2.0), (0.0, 0.0, 12.0), via=[(0.0, 0.0, 6.0)]
            ),
            "waiting_to_gates": _walk(
                (0.0, 0.0, 38.0), (0.0, 0.0, 60.0), via=[(0.0, 0.0, 50.0)]
            ),
        },
        "notes": [
            "Schematic layout generated from the engine facility inventory; it is not a CAD plan.",
            "Runway, taxiway, baggage handling and arrival flows are not part of the simulation model.",
            "Waiting-area seat placement is illustrative; the engine tracks occupancy, not seats.",
        ],
    }


def facility_position_map(layout: dict) -> dict[str, dict]:
    return {row["facility_id"]: row for row in layout["facilities"]}


def gate_position_map(layout: dict) -> dict[str, dict]:
    return {row["facility_id"]: row for row in layout["gates"]}


def seat_position(passenger_id: str, zone_index: int = 0) -> tuple[float, float, float]:
    return _seat_position(passenger_id, zone_index)


def boarding_door(gate_position_row: dict) -> tuple[float, float, float]:
    return tuple(gate_position_row["door"])


def stand_position(gate_position_row: dict) -> tuple[float, float, float]:
    return tuple(gate_position_row["stand"])


def queue_position(kind: str, rank: int) -> tuple[float, float, float]:
    zone = {
        "check_in_counter": CHECK_IN_QUEUE,
        "security_lane": SECURITY_QUEUE,
        "blocked_upstream": BLOCKED_ZONE,
    }[kind]
    return zone.position(rank)
