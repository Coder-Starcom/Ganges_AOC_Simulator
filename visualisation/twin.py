"""Assemble the complete digital-twin payload for one engine run."""

from __future__ import annotations

from simulation.flights.runner import FlightRun
from simulation.operations.runner import FlowRun
from visualisation.layout import build_layout
from visualisation.series import build_events, build_series, facility_metrics
from visualisation.tracks import (
    PHASE_NAMES,
    build_agent_tracks,
    build_aircraft_tracks,
    build_channel_intervals,
)


def _pooled_wait(flow: dict) -> tuple[float | None, int]:
    total = 0.0
    count = 0
    for stage in ("check_in", "security", "blocked_upstream"):
        row = flow["waiting_times_minutes"][stage]
        if row["mean"] is not None and row["count"]:
            total += float(row["mean"]) * int(row["count"])
            count += int(row["count"])
    return (round(total / count, 3) if count else None, count)


def build_kpis(flow_run: FlowRun, flight_run: FlightRun) -> dict:
    flow = flow_run.result.summary
    flight = flight_run.summary
    passengers = flow["passengers"]
    outcomes = flight["passengers"]["outcomes"]
    pooled_wait, waiting_count = _pooled_wait(flow)
    admitted = passengers["admitted_to_processing"]
    completed = passengers["completed_processing_at_horizon"]
    queues = flow["queues"]
    area = flow["waiting_area"]
    return {
        "admitted": admitted,
        "completed_processing": completed,
        "unresolved": passengers["unresolved_at_horizon"],
        "completion_rate": (
            round(completed / admitted, 4) if admitted else None
        ),
        "boarded": int(flight["flights"]["boarded"]),
        "boarded_share_of_admitted": (
            round(int(flight["flights"]["boarded"]) / admitted, 4) if admitted else None
        ),
        "outcomes": outcomes,
        "mean_check_in_wait": flow["waiting_times_minutes"]["check_in"]["mean"],
        "mean_security_wait": flow["waiting_times_minutes"]["security"]["mean"],
        "p95_check_in_wait": flow["waiting_times_minutes"]["check_in"]["p95"],
        "p95_security_wait": flow["waiting_times_minutes"]["security"]["p95"],
        "pooled_mean_wait": pooled_wait,
        "waiting_passengers": waiting_count,
        "max_check_in_queue": queues["check_in_counter"]["max_length"],
        "max_security_queue": queues["security_lane"]["max_length"],
        "mean_check_in_queue": queues["check_in_counter"]["mean_length"],
        "mean_security_queue": queues["security_lane"]["mean_length"],
        "waiting_area_capacity": area["capacity"],
        "waiting_area_occupancy": area["occupancy_at_horizon"],
        "waiting_area_max_occupancy": area["max_occupancy"],
        "blocking_events": area["blocking_events"],
        "flights_scheduled": flight["schedule"]["scheduled_flights"],
        "flights_operated": flight["flights"]["operated"],
        "flights_unallocated": flight["flights"]["unallocated"],
        "gate_utilisation": flight["gates"]["utilisation"],
        "gate_conflicts": flight["gates"]["conflict_count"],
        "seats_offered": flight["flights"]["seats_offered"],
        "load_factor": flight["flights"]["load_factor"],
        "operating_cost_per_hour": flow["costs"]["operating_cost_per_hour"],
        "capital_spent": flow["costs"]["capital_spent"],
        "currency": flow["costs"]["currency"],
    }


def build_twin(flow_run: FlowRun, flight_run: FlightRun) -> dict:
    layout = build_layout(flow_run.infrastructure.state.facilities)
    series = build_series(flow_run, flight_run)
    agents = build_agent_tracks(flow_run, flight_run, layout)
    aircraft = build_aircraft_tracks(flight_run, layout)
    channels = build_channel_intervals(flow_run)
    start = flow_run.result.start
    end = flow_run.result.end
    flow = flow_run.result.summary
    state = flow_run.infrastructure.state

    facility_counts: dict[str, int] = {}
    for facility in state.facilities:
        facility_counts[facility.facility_type.value] = (
            facility_counts.get(facility.facility_type.value, 0) + 1
        )

    return {
        "meta": {
            "scenario_id": flow_run.scenario.scenario_id,
            "scenario_name": flow_run.scenario.name,
            "description": flow_run.scenario.description,
            "seed": flow_run.seed,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "duration_minutes": round((end - start).total_seconds() / 60.0, 3),
            "airport_code": state.airport.code,
            "airport_name": state.airport.name,
            "flow_fingerprint": flow["flow_fingerprint"],
            "boarding_fingerprint": flight_run.summary["boarding_fingerprint"],
            "passenger_count": len(flow_run.result.passengers),
            "agent_count": len(agents),
            "facility_counts": facility_counts,
            "phases": PHASE_NAMES,
        },
        "kpis": build_kpis(flow_run, flight_run),
        "layout": layout,
        "series": series,
        "agents": agents,
        "aircraft": aircraft,
        "channels": channels,
        "facility_metrics": facility_metrics(flow_run, flight_run),
        "events": build_events(flow_run, flight_run, series),
        "assumptions": {
            "spatial": [
                "The engine records passenger states and timestamps, not coordinates.",
                "Positions are produced by a schematic layout; walking is interpolated between recorded state changes.",
                "Queue slots use the passenger's real FIFO rank, so congestion reflects measured queue length.",
                "Waiting-area seat placement is illustrative; the model tracks occupancy only.",
            ],
            "aircraft": [
                "Aircraft are drawn only while a gate allocation exists.",
                "Aircraft are removed at the scheduled departure; taxi, runway sequencing and turnaround are not modelled.",
                "Gate occupancy starts 50 minutes before departure and ends 20 minutes after it (scenario setting).",
            ],
            "not_modelled": [
                "Flight delay (the schedule has no actual departure time)",
                "Runway capacity, taxiway conflicts and pushback",
                "Baggage handling and immigration",
                "Revenue, fares and passenger spending",
                "Staff shifts, disruptions and weather",
            ],
        },
    }
