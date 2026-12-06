"""Derive spatial passenger and aircraft tracks from a finished engine run.

Every timestamp used here is recorded by the engine. Positions come from the
schematic layout in :mod:`visualisation.layout`:

* queue slots come from the passenger's real FIFO rank at that moment,
* service slots come from the counter/lane ID the engine assigned,
* boarding walks end at the gate the engine allocated.

Presentation-only transitions are limited to short approach/connector walks
(<= 1.2 minutes) which may begin slightly before the recorded state change so a
passenger does not teleport. They never add, remove or re-time a state change.
"""

from __future__ import annotations

import bisect
from datetime import datetime, timedelta

from simulation.flights.runner import FlightRun
from simulation.operations.flow import FlowPassenger, ProcessingState
from simulation.operations.runner import FlowRun
from visualisation import layout as L

PHASE_WALK = 0
PHASE_QUEUE = 1
PHASE_SERVICE = 2
PHASE_WAIT = 3
PHASE_BOARD = 4
PHASE_BLOCKED = 5

PHASE_NAMES = {
    PHASE_WALK: "walking",
    PHASE_QUEUE: "queueing",
    PHASE_SERVICE: "in service",
    PHASE_WAIT: "waiting",
    PHASE_BOARD: "boarding",
    PHASE_BLOCKED: "blocked",
}

MAX_APPROACH_MINUTES = 1.2
SERVICE_APPROACH_MINUTES = 0.25


def _minutes(start: datetime, value: datetime | None) -> float | None:
    if value is None:
        return None
    return round((value - start).total_seconds() / 60.0, 3)


def _walk_points(
    points: list[list],
    t0: float,
    t1: float,
    start_pos,
    end_pos,
    via=(),
) -> None:
    """Append a straight-line walk split over polyline segments."""
    if t1 <= t0:
        points.append([round(t0, 3), *map(float, start_pos), PHASE_WALK])
        points.append([round(t0, 3), *map(float, end_pos), PHASE_WALK])
        return
    path = [start_pos, *via, end_pos]
    lengths = []
    total = 0.0
    for first, second in zip(path, path[1:]):
        length = (
            (second[0] - first[0]) ** 2
            + (second[1] - first[1]) ** 2
            + (second[2] - first[2]) ** 2
        ) ** 0.5
        lengths.append(length)
        total += length
    if total <= 0.0:
        points.append([round(t1, 3), *map(float, end_pos), PHASE_WALK])
        return
    elapsed = 0.0
    points.append([round(t0, 3), *map(float, start_pos), PHASE_WALK])
    for index, (first, second) in enumerate(zip(path, path[1:])):
        elapsed += lengths[index]
        fraction = elapsed / total
        t = t0 + (t1 - t0) * fraction
        points.append([round(t, 3), *map(float, second), PHASE_WALK])


def _queue_rank_points(
    passengers: tuple[FlowPassenger, ...],
    entry_attr: str,
    start_attr: str,
    kind: str,
    start: datetime,
    end: datetime,
    step_minutes: float = 1.0,
) -> dict[str, list[tuple[float, int]]]:
    """Return ``{passenger_id: [(minute, rank), ...]}`` for a shared FIFO queue.

    Rank is recomputed at a fixed cadence from real queue-entry and
    service-start timestamps, so a visual queue advances when the engine
    actually served someone.
    """
    entries = sorted(
        (
            (getattr(passenger, entry_attr), passenger.passenger_id)
            for passenger in passengers
            if getattr(passenger, entry_attr) is not None
        ),
        key=lambda row: (row[0], row[1]),
    )
    if not entries:
        return {}

    starts = {
        passenger.passenger_id: getattr(passenger, start_attr)
        for passenger in passengers
    }
    rank_at_entry: dict[str, int] = {}
    prior: list[str] = []
    for entry_time, passenger_id in entries:
        rank_at_entry[passenger_id] = sum(
            1
            for other in prior
            if starts[other] is None or starts[other] > entry_time
        )
        prior.append(passenger_id)

    horizon = (end - start).total_seconds() / 60.0
    points: dict[str, list[tuple[float, int]]] = {
        passenger_id: [(round(_minutes(start, entry_time) or 0.0, 3), rank)]
        for entry_time, passenger_id in entries
        for rank in (rank_at_entry[passenger_id],)
    }

    active_order: list[str] = []
    entry_index = 0
    minute = 0.0
    while True:
        now = start + timedelta(minutes=minute)
        while entry_index < len(entries) and entries[entry_index][0] <= now:
            active_order.append(entries[entry_index][1])
            entry_index += 1
        rank = 0
        for passenger_id in active_order:
            service_start = starts[passenger_id]
            if service_start is not None and service_start <= now:
                continue
            history = points[passenger_id]
            if not history or history[-1][1] != rank:
                history.append((round(minute, 3), rank))
            rank += 1
        if minute >= horizon:
            break
        minute = min(minute + step_minutes, horizon)

    for passenger_id, history in points.items():
        deduped: list[tuple[float, int]] = []
        for row in history:
            if deduped and deduped[-1] == row:
                continue
            deduped.append(row)
        points[passenger_id] = deduped
    return points


def _blocked_start(
    passenger: FlowPassenger, end: datetime
) -> datetime | None:
    """Reconstruct when blocking began (the engine clears ``blocked_since``)."""
    if passenger.blocked_minutes is None:
        return None
    return end - timedelta(minutes=float(passenger.blocked_minutes))


def _blocked_rank_points(
    passengers: tuple[FlowPassenger, ...], start: datetime, end: datetime
) -> dict[str, int]:
    blocked = sorted(
        (blocked_start, passenger.passenger_id)
        for passenger in passengers
        if (blocked_start := _blocked_start(passenger, end)) is not None
    )
    return {passenger_id: rank for rank, (_, passenger_id) in enumerate(blocked)}


def _compact(points: list[list]) -> list[list]:
    compacted: list[list] = []
    for point in points:
        if compacted:
            previous = compacted[-1]
            if point[0] < previous[0]:
                point = [previous[0], *point[1:]]
            previous = compacted[-1]
            same_place = (
                abs(previous[1] - point[1]) < 1e-6
                and abs(previous[2] - point[2]) < 1e-6
                and abs(previous[3] - point[3]) < 1e-6
                and previous[4] == point[4]
            )
            if same_place:
                compacted[-1] = point
                continue
        compacted.append(point)
    return compacted


def _service_position(facility_id: str | None, positions: dict[str, dict]):
    if not facility_id:
        return None
    row = positions.get(facility_id)
    if row is None:
        return None
    x, _, z = row["position"]
    return (x, 0.0, z)


def build_agent_tracks(
    flow_run: FlowRun,
    flight_run: FlightRun,
    layout: dict,
) -> list[dict]:
    start = flow_run.result.start
    end = flow_run.result.end
    horizon = round((end - start).total_seconds() / 60.0, 3)
    positions = L.facility_position_map(layout)
    gates = L.gate_position_map(layout)
    entrance = tuple(layout["entrance"])

    check_in_ranks = _queue_rank_points(
        flow_run.result.passengers,
        "check_in_queue_entered",
        "check_in_service_started",
        "check_in_counter",
        start,
        end,
    )
    security_ranks = _queue_rank_points(
        flow_run.result.passengers,
        "security_queue_entered",
        "security_service_started",
        "security_lane",
        start,
        end,
    )
    blocked_ranks = _blocked_rank_points(flow_run.result.passengers, start, end)

    boarding_by_passenger = {
        row.passenger_id: row for row in flight_run.boarding.passengers
    }
    flight_gate = {
        row.flight_id: row.gate_id
        for row in flight_run.boarding.flights
        if row.gate_id is not None
    }

    tracks: list[dict] = []
    for passenger in flow_run.result.passengers:
        points: list[list] = []
        arrival = _minutes(start, passenger.arrival_time) or 0.0
        points.append([round(arrival, 3), *map(float, entrance), PHASE_WALK])

        stage_rows: list[dict] = []
        current_time = arrival
        current_position = entrance
        waiting_zone = 0

        # -- check-in ----------------------------------------------------
        if passenger.check_in_queue_entered is not None:
            queue_entry = _minutes(start, passenger.check_in_queue_entered) or arrival
            service_start = _minutes(start, passenger.check_in_service_started)
            service_end = _minutes(start, passenger.check_in_service_completed)
            ranks = check_in_ranks.get(passenger.passenger_id) or []
            first_rank = ranks[0][1] if ranks else 0
            destination = L.queue_position("check_in_counter", first_rank)
            walk_end = queue_entry + min(
                MAX_APPROACH_MINUTES, max(0.0, (service_start or horizon) - queue_entry) * 0.4
            )
            if service_start is not None:
                walk_end = min(walk_end, service_start)
            walk_end = max(walk_end, arrival + 0.02)
            if service_start is not None and walk_end > service_start:
                walk_end = service_start
            walk_end = round(walk_end, 3)
            _walk_points(
                points,
                arrival,
                walk_end,
                current_position,
                destination,
                via=[(0.0, 0.0, -50.0)],
            )
            visible_ranks: list[tuple[float, int]] = []
            for rank_time, rank in ranks:
                if service_start is not None and rank_time >= service_start:
                    continue
                if rank_time < walk_end:
                    continue
                visible_ranks.append((max(rank_time, walk_end), rank))
            for rank_time, rank in visible_ranks:
                points.append(
                    [
                        round(rank_time, 3),
                        *L.queue_position("check_in_counter", rank),
                        PHASE_QUEUE,
                    ]
                )
            current_time = visible_ranks[-1][0] if visible_ranks else walk_end
            current_position = L.queue_position(
                "check_in_counter", visible_ranks[-1][1] if visible_ranks else 0
            )
            stage_rows.append(
                {
                    "stage": "Check-in",
                    "facility": passenger.check_in_channel,
                    "queued_at": round(queue_entry, 3),
                    "service_started": service_start,
                    "service_completed": service_end,
                    "wait_minutes": passenger.check_in_wait_minutes,
                }
            )
            if service_start is not None and service_end is not None:
                service_position = _service_position(
                    passenger.check_in_channel, positions
                ) or current_position
                _walk_points(
                    points,
                    max(service_start - SERVICE_APPROACH_MINUTES, current_time),
                    service_start,
                    current_position,
                    service_position,
                )
                points.append(
                    [round(service_start, 3), *map(float, service_position), PHASE_SERVICE]
                )
                points.append(
                    [round(service_end, 3), *map(float, service_position), PHASE_SERVICE]
                )
                current_time = service_end
                current_position = service_position

        # -- security ----------------------------------------------------
        if passenger.security_queue_entered is not None:
            queue_entry = _minutes(start, passenger.security_queue_entered) or current_time
            service_start = _minutes(start, passenger.security_service_started)
            service_end = _minutes(start, passenger.security_service_completed)
            ranks = security_ranks.get(passenger.passenger_id) or []
            first_rank = ranks[0][1] if ranks else 0
            destination = L.queue_position("security_lane", first_rank)
            walk_end = min(
                queue_entry - 0.02,
                current_time + MAX_APPROACH_MINUTES,
            )
            walk_start = max(current_time, walk_end - MAX_APPROACH_MINUTES)
            _walk_points(
                points,
                walk_start,
                walk_end,
                current_position,
                destination,
            )
            visible_ranks = []
            for rank_time, rank in ranks:
                if service_start is not None and rank_time >= service_start:
                    continue
                visible_ranks.append((max(rank_time, walk_end), rank))
            for rank_time, rank in visible_ranks:
                points.append(
                    [
                        round(rank_time, 3),
                        *L.queue_position("security_lane", rank),
                        PHASE_QUEUE,
                    ]
                )
            current_time = visible_ranks[-1][0] if visible_ranks else walk_end
            current_position = L.queue_position(
                "security_lane", visible_ranks[-1][1] if visible_ranks else 0
            )
            stage_rows.append(
                {
                    "stage": "Security",
                    "facility": passenger.security_channel,
                    "queued_at": round(queue_entry, 3),
                    "service_started": service_start,
                    "service_completed": service_end,
                    "wait_minutes": passenger.security_wait_minutes,
                }
            )
            if service_start is not None and service_end is not None:
                service_position = _service_position(
                    passenger.security_channel, positions
                ) or current_position
                _walk_points(
                    points,
                    max(service_start - SERVICE_APPROACH_MINUTES, current_time),
                    service_start,
                    current_position,
                    service_position,
                )
                points.append(
                    [round(service_start, 3), *map(float, service_position), PHASE_SERVICE]
                )
                points.append(
                    [round(service_end, 3), *map(float, service_position), PHASE_SERVICE]
                )
                current_time = service_end
                current_position = service_position

        # -- post-security or blocked -----------------------------------
        boarding = boarding_by_passenger.get(passenger.passenger_id)
        boarded_at = _minutes(start, boarding.boarded_at) if boarding else None
        gate_id = (
            flight_gate.get(boarding.flight_id)
            if boarding is not None and boarding.flight_id
            else None
        )

        if passenger.waiting_area_entered is not None:
            entry_minutes = _minutes(start, passenger.waiting_area_entered)
            entry = current_time if entry_minutes is None else entry_minutes
            seat = L.seat_position(passenger.passenger_id, waiting_zone)
            _walk_points(
                points,
                current_time,
                max(entry, current_time + 0.02),
                current_position,
                seat,
            )
            points.append([round(entry, 3), *map(float, seat), PHASE_WAIT])
            current_time = entry
            current_position = seat
            stage_rows.append(
                {
                    "stage": "Waiting area",
                    "facility": None,
                    "entered_at": round(entry, 3),
                    "wait_minutes": None,
                }
            )
            if (
                boarding is not None
                and boarded_at is not None
                and gate_id is not None
                and gate_id in gates
            ):
                gate = gates[gate_id]
                walk_start = max(entry, boarded_at - 1.5)
                door = tuple(gate["door"])
                _walk_points(
                    points,
                    walk_start,
                    max(boarded_at, walk_start + 0.02),
                    seat,
                    door,
                    via=[(gate["position"][0], 0.0, 40.0)],
                )
                points.append([round(boarded_at, 3), *map(float, door), PHASE_BOARD])
                current_time = boarded_at
                current_position = door
                stage_rows.append(
                    {
                        "stage": "Boarding",
                        "facility": gate_id,
                        "entered_at": round(walk_start, 3),
                        "wait_minutes": None,
                    }
                )
        elif passenger.blocked_minutes is not None:
            rank = blocked_ranks.get(passenger.passenger_id, 0)
            blocked_at = round(horizon - float(passenger.blocked_minutes), 3)
            destination = L.queue_position("blocked_upstream", rank)
            _walk_points(
                points,
                current_time,
                max(blocked_at, current_time + 0.02),
                current_position,
                destination,
            )
            points.append([round(blocked_at, 3), *map(float, destination), PHASE_BLOCKED])
            current_time = blocked_at
            current_position = destination
            stage_rows.append(
                {
                    "stage": "Blocked upstream",
                    "facility": None,
                    "entered_at": round(blocked_at, 3),
                    "wait_minutes": passenger.blocked_minutes,
                }
            )

        if current_time < horizon:
            points.append(
                [round(horizon, 3), *map(float, current_position), points[-1][4]]
            )

        points = _compact(points)
        if len(points) < 2:
            continue

        outcome = boarding.outcome.value if boarding is not None else passenger.state.value
        tracks.append(
            {
                "id": passenger.passenger_id,
                "count": 1,
                "category": passenger.passenger.category.value,
                "destination": passenger.passenger.destination,
                "baggage": bool(passenger.passenger.baggage_required),
                "outcome": outcome,
                "boarded_at": boarded_at,
                "gate": gate_id,
                "stages": stage_rows,
                "points": points,
            }
        )

    return tracks


def build_aircraft_tracks(flight_run: FlightRun, layout: dict) -> list[dict]:
    start = flight_run.flow_run.result.start
    gates = L.gate_position_map(layout)
    allocations = {
        row.flight_id: row for row in flight_run.allocation.allocations
    }
    aircraft: list[dict] = []
    for flight in flight_run.boarding.flights:
        allocation = allocations.get(flight.flight_id)
        if allocation is None or flight.gate_id is None:
            continue
        gate = gates.get(flight.gate_id)
        if gate is None:
            continue
        departure = _minutes(start, flight.scheduled_departure)
        visible_from = _minutes(start, allocation.start)
        departure = max(departure or 0.0, visible_from or 0.0)
        aircraft.append(
            {
                "flight_id": flight.flight_id,
                "destination": flight.destination,
                "gate_id": flight.gate_id,
                "gate_position": gate["position"],
                "stand": gate["stand"],
                "door": gate["door"],
                "visible_from": visible_from,
                "visible_to": departure,
                "gate_released": _minutes(start, allocation.end),
                "departure": departure,
                "boarding_start": _minutes(start, flight.boarding_start),
                "boarding_close": _minutes(start, flight.boarding_close),
                "seats": flight.seat_capacity,
                "boarded": flight.boarded,
                "load_factor": flight.load_factor,
                "status": flight.status.value,
            }
        )
    aircraft.sort(key=lambda row: (row["departure"] or 0.0, row["flight_id"]))
    return aircraft


def build_channel_intervals(flow_run: FlowRun) -> list[dict]:
    """Service intervals per physical counter/lane, from assigned channels."""
    start = flow_run.result.start
    channels: dict[str, list[list]] = {}
    for passenger in flow_run.result.passengers:
        for prefix, channel_attr, started_attr, ended_attr in (
            ("check", "check_in_channel", "check_in_service_started", "check_in_service_completed"),
            ("security", "security_channel", "security_service_started", "security_service_completed"),
        ):
            channel = getattr(passenger, channel_attr)
            started = getattr(passenger, started_attr)
            ended = getattr(passenger, ended_attr)
            if channel is None or started is None or ended is None:
                continue
            channels.setdefault(channel, []).append(
                [
                    _minutes(start, started),
                    _minutes(start, ended),
                    passenger.passenger_id,
                ]
            )
    return [
        {"facility_id": facility_id, "intervals": sorted(rows)}
        for facility_id, rows in sorted(channels.items())
    ]


def occupancy_at(intervals: list[list], minute: float) -> str | None:
    """Return the passenger ID occupying a channel at ``minute``, if any."""
    starts = [row[0] for row in intervals]
    index = bisect.bisect_right(starts, minute) - 1
    while index >= 0:
        row = intervals[index]
        if row[0] <= minute < row[1]:
            return row[2]
        index -= 1
    return None
