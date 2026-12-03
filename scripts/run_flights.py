"""Run one Milestone 5 flight-operations scenario and write outputs.

Usage:
    python scripts/run_flights.py --scenario data/scenarios/flight_normal.json
    python scripts/run_flights.py --scenario ... --seed 7 --output-dir /tmp/runs
    python scripts/run_flights.py --scenario ... --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.airport.network import AirportNetwork, NetworkError
from simulation.flights.runner import DEFAULT_FLIGHT_DIR, run_and_write
from simulation.flights.schedule import FlightScheduleError
from simulation.infrastructure.facilities import InfrastructureError
from simulation.operations.flow_config import FlowError
from simulation.passengers.models import PassengerValidationError
from simulation.scenario import Scenario, ScenarioValidationError


def _print_report(run, run_dir: Path) -> None:
    summary = run.summary
    gates = summary["gates"]
    flights = summary["flights"]
    passengers = summary["passengers"]
    outcomes = passengers["outcomes"]
    end = summary["end_to_end"]

    print(f"Scenario: {summary['scenario_id']} | seed={summary['seed']}")
    print(
        f"Airport: {summary['airport_code']} | horizon {summary['duration_hours']:.0f}h "
        f"({summary['start_time']} -> {summary['end_time']})"
    )
    print(
        f"Schedule: {summary['schedule']['scheduled_flights']} flights | "
        f"gates: {gates['gate_count']} | gate utilisation: {gates['utilisation']}"
    )
    print(
        f"Gate allocation: allocated={gates['allocated_flights']} "
        f"unallocated={len(gates['unallocated_flights'])} "
        f"conflicts={gates['conflict_count']}"
    )
    if gates["unallocated_flights"]:
        print(f"  unallocated: {', '.join(gates['unallocated_flights'])}")

    print("\nFlights:")
    for row in flights["rows"]:
        print(
            f"  {row['flight_id']:<6} {row['destination']} dep={row['scheduled_departure'][11:16]} "
            f"gate={row['gate_id'] or '--':<7} seats={row['seat_capacity']:>3} "
            f"eligible={row['eligible']:>3} boarded={row['boarded']:>3} "
            f"load={row['load_factor']:.2f} status={row['status']} "
            f"board_done={row['boarding_minutes_before_departure']}min_before_dep "
            f"processing_at_close={row['still_processing_at_close']}"
        )

    print("\nPassenger outcomes:")
    for outcome in [
        "boarded",
        "no_seat",
        "late_boarding",
        "no_gate",
        "no_scheduled_flight",
        "not_processed",
    ]:
        print(f"  {outcome:<20} {outcomes[outcome]}")

    print(
        f"\nEnd-to-end: demand={end['demand_requests']} "
        f"admitted={end['admitted_to_processing']} "
        f"processed={end['completed_processing']} boarded={end['boarded']} "
        f"still_in_airport={end['still_in_airport_at_horizon']}"
    )
    print(
        f"Boarded share: {passengers['boarded_share_of_admitted']} of admitted, "
        f"{passengers['boarded_share_of_demand']} of demand"
    )
    print(
        f"Overall load factor: {flights['load_factor']} "
        f"({flights['boarded']}/{flights['seats_offered']} seats on operated flights)"
    )
    print(f"Boarding fingerprint: {summary['boarding_fingerprint']}")
    print(f"Flow fingerprint:     {summary['flow_fingerprint']}")
    print(f"\nOutput: {run_dir}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario", type=Path, required=True, help="Path to a flight scenario JSON file."
    )
    parser.add_argument("--seed", type=int, default=None, help="Override the scenario seed.")
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
        help="Directory containing the validated network files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_FLIGHT_DIR,
        help="Directory for flight outputs.",
    )
    parser.add_argument("--json", action="store_true", help="Print summary JSON.")
    args = parser.parse_args(argv)

    try:
        scenario = Scenario.load(args.scenario)
        network = AirportNetwork.load(args.processed_dir)
        run, run_dir = run_and_write(
            scenario,
            network=network,
            seed_override=args.seed,
            output_dir=args.output_dir,
        )
    except (
        ScenarioValidationError,
        NetworkError,
        InfrastructureError,
        FlowError,
        FlightScheduleError,
        PassengerValidationError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(run.summary, indent=2, sort_keys=True))
    else:
        _print_report(run, run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
