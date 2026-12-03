"""Scenario execution and structured persistence."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.passengers.generator import PassengerDemandGenerator
from simulation.passengers.models import Passenger
from simulation.passengers.summaries import passenger_fingerprint, summarise
from simulation.scenario import Scenario

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN_DIR = PROJECT_ROOT / "data" / "processed" / "scenario_runs"

PASSENGER_FIELDS = [
    "passenger_id",
    "origin",
    "destination",
    "requested_travel_date",
    "preferred_departure_time",
    "category",
    "willingness_to_pay",
    "booking_time",
    "baggage_required",
    "connection_preference",
    "status",
    "price_sensitivity",
    "schedule_flexibility_minutes",
    "lead_time_hours",
    "itinerary",
    "connections",
    "itinerary_distance_km",
    "unserved_reason",
    "scenario_id",
    "seed",
    "sequence",
    "tick_index",
    "demand_rate_per_day",
    "category_probability",
]


@dataclass(frozen=True)
class ScenarioRun:
    scenario: Scenario
    seed: int
    passengers: tuple[Passenger, ...]
    summary: dict

    @property
    def run_id(self) -> str:
        return f"{self.scenario.scenario_id}_seed{self.seed}"


def run_scenario(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
) -> ScenarioRun:
    """Generate passengers and summaries without touching the filesystem."""
    network = network or AirportNetwork.load()
    seed = scenario.random_seed if seed_override is None else seed_override
    generator = PassengerDemandGenerator(scenario, network, seed=seed)
    passengers = generator.generate()
    summary = summarise(passengers, scenario, seed)
    return ScenarioRun(scenario=scenario, seed=seed, passengers=passengers, summary=summary)


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_run(run: ScenarioRun, output_dir: Path | None = None) -> Path:
    """Write passengers, summary, grouped demand tables and the resolved config."""
    output_dir = Path(output_dir or DEFAULT_RUN_DIR)
    run_dir = output_dir / run.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    passenger_rows = [passenger.to_record() for passenger in run.passengers]
    _write_csv(run_dir / "passengers.csv", passenger_rows, PASSENGER_FIELDS)

    summary = run.summary
    (run_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    config = run.scenario.to_dict()
    config["resolved_seed"] = run.seed
    config["passenger_fingerprint"] = passenger_fingerprint(run.passengers)
    (run_dir / "run_config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    _write_csv(
        run_dir / "demand_by_route.csv",
        summary["by_route"],
        ["origin", "destination", "count", "unserved", "mean_willingness_to_pay"],
    )
    _write_csv(
        run_dir / "demand_by_category.csv",
        summary["by_category"],
        ["category", "count", "share", "unserved", "mean_willingness_to_pay", "mean_lead_time_hours"],
    )
    _write_csv(
        run_dir / "demand_by_interval.csv",
        summary["by_interval"],
        ["interval_start", "tick_index", "count"],
    )
    _write_csv(
        run_dir / "demand_by_travel_date.csv",
        summary["by_travel_date"],
        ["date", "count"],
    )
    _write_csv(
        run_dir / "willingness_to_pay_by_category.csv",
        [
            {"category": category, **stats}
            for category, stats in summary["willingness_to_pay_by_category"].items()
        ],
        ["category", "count", "min", "max", "mean", "median", "p25", "p75"],
    )
    return run_dir


def run_and_write(
    scenario: Scenario,
    network: AirportNetwork | None = None,
    seed_override: int | None = None,
    output_dir: Path | None = None,
) -> tuple[ScenarioRun, Path]:
    run = run_scenario(scenario, network=network, seed_override=seed_override)
    path = write_run(run, output_dir=output_dir)
    return run, path
