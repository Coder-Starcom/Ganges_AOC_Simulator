"""Deterministic passenger-flow summaries.

Metric definitions (also documented in ``docs/PASSENGER_FLOW.md``):

* **Waiting time** for a facility is ``service_started - queue_entered``. It is
  computed only for passengers who *started* service before the horizon. A
  passenger still queueing at the horizon is not silently dropped: they appear
  in ``unresolved_at_horizon`` and in the queue statistics.
* **95th percentile** uses linear interpolation over the observed values and is
  ``None`` when there are fewer than 20 observations (too few to be meaningful).
* **Total processing time** is ``waiting_area_entered - arrival_time`` for
  passengers admitted to the post-security area before the horizon. Passengers
  blocked upstream or unfinished are excluded from this mean but counted.
* **Utilisation** is ``busy_channel_minutes / (units * horizon_minutes)`` for
  operational facility units. It is ``None`` when there are no units.
* **Mean queue length** is time-weighted over the horizon from exact queue
  length changes; **max queue length** is the maximum observed length.
* **Load/completion percentages** are ``None`` when the denominator is zero.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from datetime import datetime

from simulation.infrastructure.facilities import FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.arrivals import ArrivalBuildResult
from simulation.operations.flow import FlowPassenger, ProcessingState, flow_fingerprint
from simulation.operations.flow_config import FlowConfig
from simulation.passengers.summaries import percentile


def _stats(values: list[float]) -> dict:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "p95": None,
            "min": None,
            "max": None,
        }
    return {
        "count": len(values),
        "mean": round(sum(values) / len(values), 3),
        "median": round(percentile(values, 0.5), 3),
        "p95": round(percentile(values, 0.95), 3) if len(values) >= 20 else None,
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _safe_ratio(numerator: int | float, denominator: int | float) -> float | None:
    if denominator == 0:
        return None
    return round(float(numerator) / float(denominator), 4)


def build_flow_summary(
    *,
    simulator,
    passengers: tuple[FlowPassenger, ...],
    config: FlowConfig,
    infrastructure: AirportInfrastructure,
    start: datetime,
    end: datetime,
    seed: int,
    scenario_id: str,
    arrivals: ArrivalBuildResult | None,
    completed_without_area: int,
) -> dict:
    state_counter = Counter(passenger.state.value for passenger in passengers)
    unresolved_counter = Counter(
        passenger.unresolved_stage
        for passenger in passengers
        if passenger.state is ProcessingState.UNRESOLVED
    )

    check_in_waits = [
        passenger.check_in_wait_minutes
        for passenger in passengers
        if passenger.check_in_wait_minutes is not None
    ]
    security_waits = [
        passenger.security_wait_minutes
        for passenger in passengers
        if passenger.security_wait_minutes is not None
    ]
    processing_times = [
        passenger.total_processing_minutes
        for passenger in passengers
        if passenger.total_processing_minutes is not None
    ]
    blocked_minutes = [
        passenger.blocked_minutes
        for passenger in passengers
        if passenger.blocked_minutes is not None
    ]

    completed_check_in = sum(
        1 for passenger in passengers if passenger.check_in_service_completed is not None
    )
    completed_security = sum(
        1
        for passenger in passengers
        if passenger.security_service_completed is not None
    )
    reached_area = sum(
        1 for passenger in passengers if passenger.waiting_area_entered is not None
    )
    in_area = state_counter.get(ProcessingState.WAITING_AREA.value, 0)
    completed_state = state_counter.get(ProcessingState.COMPLETED.value, 0)
    unresolved = state_counter.get(ProcessingState.UNRESOLVED.value, 0)
    in_service = sum(
        1
        for passenger in passengers
        if passenger.unresolved_stage
        in {
            ProcessingState.CHECK_IN_SERVICE.value,
            ProcessingState.SECURITY_SERVICE.value,
        }
    )
    queued = sum(
        1
        for passenger in passengers
        if passenger.unresolved_stage
        in {
            ProcessingState.CHECK_IN_QUEUE.value,
            ProcessingState.SECURITY_QUEUE.value,
        }
    )
    blocked = sum(
        1
        for passenger in passengers
        if passenger.unresolved_stage == ProcessingState.BLOCKED_UPSTREAM.value
    )

    economy = infrastructure.state.economy
    horizon_hours = (end - start).total_seconds() / 3600.0
    capacity_by_type = {
        facility_type.value: infrastructure.state.capacity(facility_type)
        for facility_type in FacilityType
    }

    arrival_counts = (
        arrivals.to_dict()
        if arrivals is not None
        else {
            "total_demand_requests": None,
            "departing_requests": None,
            "excluded_not_originating": None,
            "not_admitted_after_horizon": None,
            "clamped_to_start": None,
            "admitted_to_processing": len(passengers),
        }
    )

    summary = {
        "scenario_id": scenario_id,
        "seed": seed,
        "airport_code": infrastructure.airport.code,
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "duration_hours": round(horizon_hours, 3),
        "horizon_minutes": round(simulator.horizon_minutes, 3),
        **arrival_counts,
        "demand_requests": arrival_counts["total_demand_requests"],
        "passengers": {
            "admitted_to_processing": len(passengers),
            "completed_check_in": completed_check_in,
            "completed_security": completed_security,
            "reached_post_security_area": reached_area,
            "in_waiting_area_at_horizon": in_area,
            "completed_without_waiting_area": completed_without_area,
            "completed_processing_at_horizon": in_area + completed_state,
            "unresolved_at_horizon": unresolved,
            "in_service_at_horizon": in_service,
            "queued_at_horizon": queued,
            "blocked_upstream_at_horizon": blocked,
            "unresolved_by_stage": dict(sorted(unresolved_counter.items())),
            "final_states": {
                state.value: state_counter.get(state.value, 0)
                for state in ProcessingState
            },
        },
        "completion_rates": {
            "check_in_of_admitted": _safe_ratio(completed_check_in, len(passengers)),
            "security_of_check_in_completed": _safe_ratio(
                completed_security, completed_check_in
            ),
            "post_security_of_admitted": _safe_ratio(reached_area, len(passengers)),
        },
        "waiting_times_minutes": {
            "check_in": _stats(check_in_waits),
            "security": _stats(security_waits),
            "total_processing": _stats(processing_times),
            "blocked_upstream": _stats(blocked_minutes),
        },
        "facilities": simulator.facility_summary(),
        "queues": simulator.queue_summary(),
        "waiting_area": simulator.waiting_area_summary(),
        "capacities": capacity_by_type,
        "costs": {
            "currency": economy.currency,
            "capital_spent": float(economy.capital_spent),
            "operating_cost_accrued": float(economy.operating_cost_accrued),
            "available_budget": float(economy.available_budget),
            "operating_cost_per_hour": float(
                infrastructure.state.operating_cost_per_hour
            ),
            "operating_cost_for_horizon_estimate": round(
                infrastructure.state.operating_cost_per_hour * horizon_hours, 2
            ),
            "note": "operating cost is an estimate for the horizon; M4 flow does not accrue it",
        },
        "flow_config": config.to_dict(),
        "flow_fingerprint": flow_fingerprint(passengers),
    }
    return summary


def summary_fingerprint(summary: dict) -> str:
    """Stable digest of the summary, excluding the fingerprint field itself."""
    payload = {key: value for key, value in summary.items() if key != "flow_fingerprint"}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
