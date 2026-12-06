"""Bucketed operational series and event highlights for the research UI.

Every series is recomputed from recorded timestamps, not from chart smoothing:

* queue length = passengers whose queue-entry time has passed minus those whose
  service has started,
* in-service = started minus completed,
* passengers in the airport = arrivals minus boardings,
* utilisation = recorded service-interval overlap with the bucket, divided by
  the operational channels and the bucket length.
"""

from __future__ import annotations

import bisect
from datetime import datetime, timedelta

from simulation.flights.runner import FlightRun
from simulation.infrastructure.facilities import FacilityType
from simulation.operations.runner import FlowRun
from visualisation.tracks import _minutes


def _sorted_minutes(passengers, attribute: str, start: datetime) -> list[float]:
    values = []
    for passenger in passengers:
        value = getattr(passenger, attribute)
        if value is not None:
            values.append((value - start).total_seconds() / 60.0)
    values.sort()
    return values


def _count_before(values: list[float], minute: float) -> int:
    return bisect.bisect_right(values, minute)


def _service_intervals(flow_run: FlowRun, facility_type: FacilityType) -> list[tuple[float, float]]:
    start = flow_run.result.start
    intervals: list[tuple[float, float]] = []
    for passenger in flow_run.result.passengers:
        if facility_type is FacilityType.CHECK_IN_COUNTER:
            started, ended = (
                passenger.check_in_service_started,
                passenger.check_in_service_completed,
            )
        else:
            started, ended = (
                passenger.security_service_started,
                passenger.security_service_completed,
            )
        if started is None or ended is None:
            continue
        intervals.append(
            (
                (started - start).total_seconds() / 60.0,
                (ended - start).total_seconds() / 60.0,
            )
        )
    return intervals


def _overlap(intervals: list[tuple[float, float]], begin: float, end: float) -> float:
    total = 0.0
    for started, ended in intervals:
        low = max(started, begin)
        high = min(ended, end)
        if high > low:
            total += high - low
    return total


def build_series(
    flow_run: FlowRun,
    flight_run: FlightRun,
    bucket_minutes: int = 1,
) -> dict:
    start = flow_run.result.start
    end = flow_run.result.end
    duration = (end - start).total_seconds() / 60.0
    bucket_minutes = max(1, int(bucket_minutes))

    passengers = flow_run.result.passengers
    arrivals = _sorted_minutes(passengers, "arrival_time", start)
    check_in_queue = _sorted_minutes(passengers, "check_in_queue_entered", start)
    check_in_start = _sorted_minutes(passengers, "check_in_service_started", start)
    check_in_done = _sorted_minutes(passengers, "check_in_service_completed", start)
    security_queue = _sorted_minutes(passengers, "security_queue_entered", start)
    security_start = _sorted_minutes(passengers, "security_service_started", start)
    security_done = _sorted_minutes(passengers, "security_service_completed", start)
    waiting = _sorted_minutes(passengers, "waiting_area_entered", start)
    blocked = sorted(
        duration - float(passenger.blocked_minutes)
        for passenger in passengers
        if passenger.blocked_minutes is not None
    )
    boarded = sorted(
        (row.boarded_at - start).total_seconds() / 60.0
        for row in flight_run.boarding.passengers
        if row.boarded_at is not None
    )
    departures = sorted(
        (row.scheduled_departure - start).total_seconds() / 60.0
        for row in flight_run.boarding.flights
    )

    units_check_in = flow_run.infrastructure.state.units(FacilityType.CHECK_IN_COUNTER)
    units_security = flow_run.infrastructure.state.units(FacilityType.SECURITY_LANE)
    check_in_intervals = _service_intervals(flow_run, FacilityType.CHECK_IN_COUNTER)
    security_intervals = _service_intervals(flow_run, FacilityType.SECURITY_LANE)

    times: list[float] = []
    minute = 0.0
    while minute < duration:
        times.append(round(minute, 3))
        minute += bucket_minutes
    times.append(round(duration, 3))

    rows: dict[str, list] = {
        "arrived_cumulative": [],
        "in_airport": [],
        "processing": [],
        "waiting_area": [],
        "blocked": [],
        "boarded_cumulative": [],
        "departed_flights": [],
        "check_in_queue": [],
        "security_queue": [],
        "check_in_service": [],
        "security_service": [],
        "check_in_utilisation": [],
        "security_utilisation": [],
        "flights_visible": [],
    }

    previous = 0.0
    for minute in times:
        ci_queue = max(0, _count_before(check_in_queue, minute) - _count_before(check_in_start, minute))
        se_queue = max(0, _count_before(security_queue, minute) - _count_before(security_start, minute))
        ci_service = max(
            0, _count_before(check_in_start, minute) - _count_before(check_in_done, minute)
        )
        se_service = max(
            0, _count_before(security_start, minute) - _count_before(security_done, minute)
        )
        arrived = _count_before(arrivals, minute)
        boarded_count = _count_before(boarded, minute)
        rows["arrived_cumulative"].append(arrived)
        rows["boarded_cumulative"].append(boarded_count)
        rows["in_airport"].append(max(0, arrived - boarded_count))
        rows["processing"].append(ci_queue + ci_service + se_queue + se_service)
        rows["waiting_area"].append(
            max(0, _count_before(waiting, minute) - boarded_count)
        )
        rows["blocked"].append(_count_before(blocked, minute))
        rows["departed_flights"].append(_count_before(departures, minute))
        rows["check_in_queue"].append(ci_queue)
        rows["security_queue"].append(se_queue)
        rows["check_in_service"].append(ci_service)
        rows["security_service"].append(se_service)
        window = max(minute - previous, 1e-9)
        rows["check_in_utilisation"].append(
            round(
                _overlap(check_in_intervals, previous, minute)
                / (units_check_in * window),
                4,
            )
            if units_check_in
            else None
        )
        rows["security_utilisation"].append(
            round(
                _overlap(security_intervals, previous, minute)
                / (units_security * window),
                4,
            )
            if units_security
            else None
        )
        rows["flights_visible"].append(
            sum(
                1
                for row in flight_run.boarding.flights
                if row.gate_id is not None
                and (row.scheduled_departure - start).total_seconds() / 60.0 > minute
                and (
                    (row.boarding_start - start).total_seconds() / 60.0
                    - flight_run.scenario.flights.gate_occupancy_before_minutes
                )
                <= minute
            )
        )
        previous = minute

    return {
        "bucket_minutes": bucket_minutes,
        "times": times,
        "series": rows,
    }


def _peak_queue(
    passengers,
    entry_attr: str,
    start_attr: str,
    start: datetime,
) -> tuple[int, float]:
    """Exact peak queue length and its timestamp from real queue events."""
    events: list[tuple[float, int]] = []
    for passenger in passengers:
        entry = getattr(passenger, entry_attr)
        service = getattr(passenger, start_attr)
        if entry is None:
            continue
        entry_minute = (entry - start).total_seconds() / 60.0
        events.append((entry_minute, 1))
        if service is not None:
            events.append(((service - start).total_seconds() / 60.0, -1))
    events.sort(key=lambda row: (row[0], -row[1]))
    length = 0
    best = 0
    best_time = 0.0
    for minute, delta in events:
        length += delta
        if length > best:
            best = length
            best_time = minute
    return best, best_time


def build_events(flow_run: FlowRun, flight_run: FlightRun, series: dict) -> list[dict]:
    start = flow_run.result.start
    end = flow_run.result.end
    profile = series["series"]
    times = series["times"]
    events: list[dict] = []

    passengers = flow_run.result.passengers
    arrivals = [p.arrival_time for p in passengers]
    if arrivals:
        events.append(
            {
                "t": round(_minutes(start, min(arrivals)) or 0.0, 2),
                "kind": "info",
                "title": "First passenger admitted",
                "detail": f"Terminal processing begins with {len(passengers)} admitted passengers.",
            }
        )

    check_in_peak, check_in_peak_time = _peak_queue(
        passengers,
        "check_in_queue_entered",
        "check_in_service_started",
        start,
    )
    if check_in_peak:
        events.append(
            {
                "t": round(check_in_peak_time, 2),
                "kind": "warn" if check_in_peak >= 25 else "info",
                "title": f"Check-in queue peaks at {check_in_peak}",
                "detail": "FIFO queue length measured from recorded entries and service starts.",
                "metric": "check_in_queue",
                "value": check_in_peak,
            }
        )

    security_peak, security_peak_time = _peak_queue(
        passengers,
        "security_queue_entered",
        "security_service_started",
        start,
    )
    if security_peak:
        events.append(
            {
                "t": round(security_peak_time, 2),
                "kind": "warn" if security_peak >= 25 else "info",
                "title": f"Security queue peaks at {security_peak}",
                "detail": "Lane queues are shared FIFO queues in the model.",
                "metric": "security_queue",
                "value": security_peak,
            }
        )

    area = flow_run.result.summary["waiting_area"]
    if area["blocking_events"]:
        blocked_times = [
            end - timedelta(minutes=float(p.blocked_minutes))
            for p in passengers
            if p.blocked_minutes is not None
        ]
        events.append(
            {
                "t": round(_minutes(start, min(blocked_times)) or 0.0, 2),
                "kind": "critical",
                "title": "Waiting area reached capacity",
                "detail": (
                    f"{area['blocking_events']} passengers were blocked upstream because the "
                    f"post-security area held {area['capacity']} passengers."
                ),
                "metric": "blocked_upstream",
                "value": area["blocked_at_horizon"],
            }
        )

    boarded_rows = [row for row in flight_run.boarding.passengers if row.boarded_at is not None]
    if boarded_rows:
        events.append(
            {
                "t": round(_minutes(start, min(row.boarded_at for row in boarded_rows)) or 0.0, 2),
                "kind": "info",
                "title": "Boarding begins",
                "detail": f"{len(boarded_rows)} passengers board {flight_run.summary['flights']['operated']} allocated flights over the window.",
            }
        )

    unallocated = flight_run.summary["gates"]["unallocated_flights"]
    if unallocated:
        first = min(
            flight_run.boarding.flights, key=lambda row: row.scheduled_departure
        )
        events.append(
            {
                "t": round(_minutes(start, first.boarding_start) or 0.0, 2),
                "kind": "critical",
                "title": f"{len(unallocated)} flights have no gate",
                "detail": "Gate allocation is greedy over the operational gate inventory; unallocated flights are not operated.",
                "metric": "unallocated_flights",
                "value": len(unallocated),
            }
        )

    outcomes = flow_run.result.summary["waiting_times_minutes"]
    if outcomes["check_in"]["mean"] is not None:
        events.append(
            {
                "t": round(check_in_peak_time, 2),
                "kind": "info",
                "title": "Check-in waiting time",
                "detail": f"Mean {outcomes['check_in']['mean']:.2f} min across {outcomes['check_in']['count']} passengers served.",
                "metric": "check_in_mean_wait",
                "value": outcomes["check_in"]["mean"],
            }
        )

    events.append(
        {
            "t": round(times[-1], 2),
            "kind": "info",
            "title": "Simulation window complete",
            "detail": (
                f"{flow_run.result.summary['passengers']['unresolved_at_horizon']} passengers "
                "were still in processing at the horizon."
            ),
        }
    )

    events.sort(key=lambda row: (row["t"], row["title"]))
    return events


def facility_metrics(flow_run: FlowRun, flight_run: FlightRun) -> list[dict]:
    """Per-unit operational summary, computed from assigned channel intervals."""
    state = flow_run.infrastructure.state
    start = flow_run.result.start
    horizon = (flow_run.result.end - start).total_seconds() / 60.0
    rows: list[dict] = []
    for facility in state.facilities:
        row = {
            "facility_id": facility.facility_id,
            "facility_type": facility.facility_type.value,
            "capacity": facility.capacity,
            "upgrade_level": facility.upgrade_level,
            "operating_cost_per_hour": float(facility.operating_cost_per_hour),
            "served": 0,
            "busy_minutes": 0.0,
            "utilisation": None,
        }
        if facility.facility_type is FacilityType.CHECK_IN_COUNTER:
            intervals = [
                (
                    (p.check_in_service_started - start).total_seconds() / 60.0,
                    (p.check_in_service_completed - start).total_seconds() / 60.0,
                )
                for p in flow_run.result.passengers
                if p.check_in_channel == facility.facility_id
                and p.check_in_service_started is not None
                and p.check_in_service_completed is not None
            ]
        elif facility.facility_type is FacilityType.SECURITY_LANE:
            intervals = [
                (
                    (p.security_service_started - start).total_seconds() / 60.0,
                    (p.security_service_completed - start).total_seconds() / 60.0,
                )
                for p in flow_run.result.passengers
                if p.security_channel == facility.facility_id
                and p.security_service_started is not None
                and p.security_service_completed is not None
            ]
        else:
            intervals = []
        if intervals:
            row["served"] = len(intervals)
            busy = sum(high - low for low, high in intervals)
            row["busy_minutes"] = round(busy, 2)
            row["utilisation"] = round(busy / horizon, 4) if horizon else None
        if facility.facility_type is FacilityType.GATE:
            allocated = [
                allocation
                for allocation in flight_run.allocation.allocations
                if allocation.gate_id == facility.facility_id
            ]
            row["served"] = len(allocated)
            row["busy_minutes"] = round(
                sum(
                    (allocation.end - allocation.start).total_seconds() / 60.0
                    for allocation in allocated
                ),
                2,
            )
            row["utilisation"] = (
                round(row["busy_minutes"] / horizon, 4) if horizon else None
            )
        rows.append(row)
    return rows
