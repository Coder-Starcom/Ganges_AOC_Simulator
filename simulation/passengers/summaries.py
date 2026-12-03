"""Deterministic summaries and fingerprints for generated demand."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import timedelta

from simulation.passengers.models import Passenger, PassengerCategory, PassengerStatus
from simulation.scenario import Scenario


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile for a non-empty list."""
    if not values:
        raise ValueError("percentile requires at least one value")
    if not 0 <= q <= 1:
        raise ValueError("q must be in [0, 1]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    weight = position - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def _stats(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min": None, "max": None, "mean": None, "median": None, "p25": None, "p75": None}
    return {
        "count": len(values),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "mean": round(sum(values) / len(values), 2),
        "median": round(percentile(values, 0.5), 2),
        "p25": round(percentile(values, 0.25), 2),
        "p75": round(percentile(values, 0.75), 2),
    }


def passenger_fingerprint(passengers: tuple[Passenger, ...]) -> str:
    """SHA-256 of the canonical passenger records (all fields, stable order)."""
    payload = json.dumps(
        [passenger.to_record() for passenger in passengers],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def summarise(
    passengers: tuple[Passenger, ...], scenario: Scenario, seed: int
) -> dict:
    """Build a deterministic summary dict for one scenario run."""
    by_route: dict[tuple[str, str], list[Passenger]] = defaultdict(list)
    by_category: dict[str, list[Passenger]] = defaultdict(list)
    by_date: Counter = Counter()
    by_interval: Counter = Counter()
    unserved_reasons: Counter = Counter()
    connection_counts: Counter = Counter()

    for passenger in passengers:
        by_route[(passenger.origin, passenger.destination)].append(passenger)
        by_category[passenger.category.value].append(passenger)
        by_date[passenger.requested_travel_date.isoformat()] += 1
        by_interval[passenger.metadata.tick_index] += 1
        if passenger.status is PassengerStatus.UNSERVED:
            unserved_reasons[passenger.unserved_reason or "unknown"] += 1
        if passenger.itinerary is not None:
            connection_counts[passenger.itinerary.connections] += 1

    total = len(passengers)
    unserved = sum(
        1 for passenger in passengers if passenger.status is PassengerStatus.UNSERVED
    )

    route_rows = []
    for (origin, destination), group in sorted(by_route.items()):
        route_rows.append(
            {
                "origin": origin,
                "destination": destination,
                "count": len(group),
                "unserved": sum(
                    1 for passenger in group if passenger.status is PassengerStatus.UNSERVED
                ),
                "mean_willingness_to_pay": round(
                    sum(p.willingness_to_pay for p in group) / len(group), 2
                ),
            }
        )

    category_rows = []
    for category in PassengerCategory:
        group = by_category.get(category.value, [])
        category_rows.append(
            {
                "category": category.value,
                "count": len(group),
                "share": round(len(group) / total, 6) if total else 0.0,
                "unserved": sum(
                    1 for passenger in group if passenger.status is PassengerStatus.UNSERVED
                ),
                "mean_willingness_to_pay": (
                    round(sum(p.willingness_to_pay for p in group) / len(group), 2)
                    if group
                    else None
                ),
                "mean_lead_time_hours": (
                    round(sum(p.lead_time_hours for p in group) / len(group), 2)
                    if group
                    else None
                ),
            }
        )

    interval_rows = []
    for tick in range(scenario.clock_config.total_steps):
        interval_start = scenario.simulation.start_time + timedelta(
            minutes=tick * scenario.simulation.time_step_minutes
        )
        interval_rows.append(
            {
                "interval_start": interval_start.isoformat(),
                "tick_index": tick,
                "count": by_interval.get(tick, 0),
            }
        )

    return {
        "scenario_id": scenario.scenario_id,
        "seed": seed,
        "start_time": scenario.simulation.start_time.isoformat(),
        "end_time": scenario.clock_config.end_time.isoformat(),
        "duration_hours": float(scenario.simulation.duration_hours),
        "time_step_minutes": scenario.simulation.time_step_minutes,
        "demand_intensity": float(scenario.demand_intensity),
        "total_passengers": total,
        "total_served_with_itinerary": total - unserved,
        "total_unserved": unserved,
        "unserved_reasons": dict(sorted(unserved_reasons.items())),
        "connection_counts": {
            str(key): value for key, value in sorted(connection_counts.items())
        },
        "by_route": route_rows,
        "by_category": category_rows,
        "by_interval": interval_rows,
        "by_travel_date": [
            {"date": key, "count": value} for key, value in sorted(by_date.items())
        ],
        "willingness_to_pay": _stats([p.willingness_to_pay for p in passengers]),
        "willingness_to_pay_by_category": {
            category.value: _stats([p.willingness_to_pay for p in by_category.get(category.value, [])])
            for category in PassengerCategory
        },
        "lead_time_hours": _stats([p.lead_time_hours for p in passengers]),
        "passenger_fingerprint": passenger_fingerprint(passengers),
    }
