"""Run Milestone 4 passenger flow and persist structured results."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.arrivals import build_airport_arrivals
from simulation.operations.flow import AirportFlowSimulator, FlowResult
from simulation.operations.flow_config import FlowError
from simulation.runner import run_scenario
from simulation.scenario import Scenario

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FLOW_DIR = PROJECT_ROOT / "data" / "processed" / "flow_runs"

PASSENGER_FIELDS = [
    "passenger_id",
    "origin",
    "destination",
    "category",
    "baggage_required",
    "arrival_time",
    "requires_check_in",
    "final_state",
    "unresolved_stage",
    "check_in_queue_entered",
    "check_in_service_started",
    "check_in_service_completed",
    "check_in_channel",
    "check_in_wait_minutes",
    "check_in_service_minutes",
    "security_queue_entered",
    "security_service_started",
    "security_service_completed",
    "security_channel",
    "security_wait_minutes",
    "security_service_minutes",
    "waiting_area_entered",
    "blocked_minutes",
    "total_processing_minutes",
]


@dataclass(frozen=True)
class FlowRun:
    scenario: Scenario
    seed: int
    demand_run: object
    infrastructure: AirportInfrastructure
    result: FlowResult

    @property
    def summary(self) -> dict:
        return self.result.summary

    @property
    def run_id(self) -> str:
        return f"{self.scenario.scenario_id}_seed{self.seed}"


def run_flow(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
    infrastructure: AirportInfrastructure | None = None,
    catalog: FacilityCatalog | None = None,
) -> FlowRun:
    """Generate demand, build arrivals and process them through the terminal."""
    if scenario.flow is None:
        raise FlowError(
            f"scenario {scenario.scenario_id!r} has no flow configuration"
        )
    network = network or AirportNetwork.load()
    catalog = catalog or FacilityCatalog.load()
    seed = scenario.random_seed if seed_override is None else seed_override
    if infrastructure is None:
        infrastructure = AirportInfrastructure.from_scenario(
            scenario, catalog=catalog, network=network
        )

    demand_run = run_scenario(scenario, network=network, seed_override=seed)
    start = scenario.simulation.start_time
    end = scenario.clock_config.end_time
    arrival_build = build_airport_arrivals(
        demand_run.passengers,
        infrastructure.airport.code,
        scenario.flow.arrivals,
        start,
        end,
        seed,
    )
    simulator = AirportFlowSimulator(
        infrastructure=infrastructure,
        arrivals=arrival_build.arrivals,
        config=scenario.flow,
        start=start,
        end=end,
        seed=seed,
        arrival_build=arrival_build,
        scenario_id=scenario.scenario_id,
    )
    result = simulator.run()
    return FlowRun(
        scenario=scenario,
        seed=seed,
        demand_run=demand_run,
        infrastructure=infrastructure,
        result=result,
    )


def write_flow_run(run: FlowRun, output_dir: Path | None = None) -> Path:
    output_dir = Path(output_dir or DEFAULT_FLOW_DIR)
    run_dir = output_dir / run.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    with (run_dir / "flow_passengers.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle, fieldnames=PASSENGER_FIELDS, lineterminator="\n"
        )
        writer.writeheader()
        for passenger in run.result.passengers:
            writer.writerow(passenger.to_record())

    (run_dir / "flow_summary.json").write_text(
        json.dumps(run.summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    config = run.scenario.to_dict()
    config["resolved_seed"] = run.seed
    config["flow_fingerprint"] = run.summary["flow_fingerprint"]
    config["passenger_fingerprint"] = run.demand_run.summary["passenger_fingerprint"]
    (run_dir / "flow_config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return run_dir


def run_and_write(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
    output_dir: Path | None = None,
    catalog: FacilityCatalog | None = None,
) -> tuple[FlowRun, Path]:
    run = run_flow(
        scenario,
        network=network,
        seed_override=seed_override,
        catalog=catalog,
    )
    return run, write_flow_run(run, output_dir=output_dir)
