"""Run the M5 flight lifecycle after M4 passenger processing."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog
from simulation.operations.runner import FlowRun, run_flow
from simulation.operations.flow_config import FlowError
from simulation.scenario import Scenario
from simulation.flights.boarding import (
    BoardingResult,
    boarding_fingerprint,
    board_passengers,
)
from simulation.flights.gates import GateAllocationResult, allocate_gates, gate_utilisation
from simulation.flights.schedule import FlightOperationsConfig, FlightScheduleError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FLIGHT_DIR = PROJECT_ROOT / "data" / "processed" / "flight_runs"

FLIGHT_FIELDS = [
    "flight_id",
    "origin",
    "destination",
    "scheduled_departure",
    "boarding_start",
    "boarding_close",
    "seat_capacity",
    "gate_id",
    "status",
    "eligible",
    "boarded",
    "load_factor",
    "still_processing_at_close",
    "last_boarded_at",
    "boarding_minutes_before_departure",
]

PASSENGER_FIELDS = [
    "passenger_id",
    "destination",
    "outcome",
    "flight_id",
    "post_security_at",
    "boarded_at",
]

GATE_FIELDS = ["flight_id", "gate_id", "start", "end"]


@dataclass(frozen=True)
class FlightRun:
    scenario: Scenario
    seed: int
    flow_run: FlowRun
    allocation: GateAllocationResult
    boarding: BoardingResult
    summary: dict

    @property
    def run_id(self) -> str:
        return f"{self.scenario.scenario_id}_seed{self.seed}"


def run_flights(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
    catalog: FacilityCatalog | None = None,
    flow_run: FlowRun | None = None,
) -> FlightRun:
    if scenario.flights is None:
        raise FlightScheduleError(
            f"scenario {scenario.scenario_id!r} has no flights configuration"
        )
    if scenario.flow is None:
        raise FlowError(
            f"scenario {scenario.scenario_id!r} has no flow configuration"
        )
    network = network or AirportNetwork.load()
    catalog = catalog or FacilityCatalog.load()
    seed = scenario.random_seed if seed_override is None else seed_override

    start = scenario.simulation.start_time
    end = scenario.clock_config.end_time
    scenario.flights.validate_within_window(start, end)

    if flow_run is None:
        flow_run = run_flow(
            scenario, network=network, seed_override=seed, catalog=catalog
        )
    allocation = allocate_gates(scenario.flights, flow_run.infrastructure)
    boarding = board_passengers(flow_run.result, scenario.flights, allocation)
    summary = _build_summary(
        scenario=scenario,
        seed=seed,
        flow_run=flow_run,
        allocation=allocation,
        boarding=boarding,
    )
    return FlightRun(
        scenario=scenario,
        seed=seed,
        flow_run=flow_run,
        allocation=allocation,
        boarding=boarding,
        summary=summary,
    )


def _build_summary(
    *,
    scenario: Scenario,
    seed: int,
    flow_run: FlowRun,
    allocation: GateAllocationResult,
    boarding: BoardingResult,
) -> dict:
    flow = flow_run.summary
    start = scenario.simulation.start_time
    end = scenario.clock_config.end_time
    outcomes = boarding.outcome_counts()
    flight_rows = [flight.to_dict() for flight in boarding.flights]
    allocated_rows = [row for row in flight_rows if row["status"] == "boarded"]
    seats_offered = sum(row["seat_capacity"] for row in allocated_rows)
    boarded = sum(row["boarded"] for row in allocated_rows)
    unresolved = flow["passengers"]["unresolved_at_horizon"]
    admitted = flow["admitted_to_processing"]
    completed = flow["passengers"]["completed_processing_at_horizon"]

    def ratio(numerator: int, denominator: int) -> float | None:
        if denominator == 0:
            return None
        return round(numerator / denominator, 6)

    return {
        "scenario_id": scenario.scenario_id,
        "seed": seed,
        "airport_code": flow.get("airport_code"),
        "start_time": flow["start_time"],
        "end_time": flow["end_time"],
        "duration_hours": flow["duration_hours"],
        "schedule": {
            "scheduled_flights": len(boarding.flights),
            "boarding_lead_minutes": scenario.flights.boarding_lead_minutes,
            "boarding_close_minutes": scenario.flights.boarding_close_minutes,
            "gate_occupancy_before_minutes": scenario.flights.gate_occupancy_before_minutes,
            "gate_occupancy_after_minutes": scenario.flights.gate_occupancy_after_minutes,
            "source": "explicit synthetic scenario schedule (staged flight file is synthetic and unused)",
        },
        "gates": {
            "gate_count": allocation.gate_count,
            "gate_ids": list(allocation.gates),
            "allocated_flights": len(allocation.allocations),
            "unallocated_flights": [flight.flight_id for flight in allocation.unallocated],
            "conflicts": [
                {"flight_a": a, "flight_b": b, "gate_id": gate}
                for a, b, gate in allocation.conflicts
            ],
            "conflict_count": len(allocation.conflicts),
            "utilisation": gate_utilisation(allocation, start, end),
            "occupancy": [row.to_dict() for row in allocation.allocations],
        },
        "flights": {
            "total": len(flight_rows),
            "operated": len(allocated_rows),
            "unallocated": len(allocation.unallocated),
            "seats_offered": seats_offered,
            "boarded": boarded,
            "load_factor": ratio(boarded, seats_offered),
            "rows": flight_rows,
        },
        "passengers": {
            "demand_requests": flow["demand_requests"],
            "excluded_not_originating": flow["excluded_not_originating"],
            "not_admitted_after_horizon": flow["not_admitted_after_horizon"],
            "admitted_to_processing": admitted,
            "completed_processing_at_horizon": completed,
            "unresolved_at_horizon": unresolved,
            "post_security_passengers": boarding.post_security_passengers,
            "boarded": outcomes["boarded"],
            "outcomes": outcomes,
            "boarded_share_of_admitted": ratio(outcomes["boarded"], admitted),
            "boarded_share_of_completed_processing": ratio(outcomes["boarded"], completed),
            "boarded_share_of_demand": ratio(outcomes["boarded"], flow["demand_requests"]),
        },
        "boarding": {
            "last_boarded_at": (
                boarding.last_boarded_at.isoformat() if boarding.last_boarded_at else None
            ),
            "flights_with_passengers": sum(1 for row in flight_rows if row["boarded"] > 0),
            "flights_without_passengers": sum(1 for row in flight_rows if row["boarded"] == 0),
        },
        "costs": flow["costs"],
        "flow_fingerprint": flow["flow_fingerprint"],
        "boarding_fingerprint": boarding_fingerprint(boarding),
        "end_to_end": {
            "demand_requests": flow["demand_requests"],
            "admitted_to_processing": admitted,
            "completed_processing": completed,
            "boarded": outcomes["boarded"],
            "still_in_airport_at_horizon": unresolved,
            "with_no_scheduled_flight": outcomes["no_scheduled_flight"],
            "with_no_gate": outcomes["no_gate"],
            "late_boarding": outcomes["late_boarding"],
            "no_seat": outcomes["no_seat"],
            "not_processed": outcomes["not_processed"],
        },
    }


def write_flight_run(run: FlightRun, output_dir: Path | None = None) -> Path:
    output_dir = Path(output_dir or DEFAULT_FLIGHT_DIR)
    run_dir = output_dir / run.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir / "flight_summary.json").write_text(
        json.dumps(run.summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    def _write_csv(name: str, rows: list[dict], fields: list[str]) -> None:
        with (run_dir / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    _write_csv("flight_passengers.csv", [p.to_dict() for p in run.boarding.passengers], PASSENGER_FIELDS)
    _write_csv("flights.csv", run.summary["flights"]["rows"], FLIGHT_FIELDS)
    _write_csv(
        "gate_allocations.csv",
        [row.to_dict() for row in run.allocation.allocations],
        GATE_FIELDS,
    )

    config = run.scenario.to_dict()
    config["resolved_seed"] = run.seed
    config["flow_fingerprint"] = run.summary["flow_fingerprint"]
    config["boarding_fingerprint"] = run.summary["boarding_fingerprint"]
    (run_dir / "flight_config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return run_dir


def run_and_write(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
    output_dir: Path | None = None,
    catalog: FacilityCatalog | None = None,
) -> tuple[FlightRun, Path]:
    run = run_flights(
        scenario, network=network, seed_override=seed_override, catalog=catalog
    )
    return run, write_flight_run(run, output_dir=output_dir)
