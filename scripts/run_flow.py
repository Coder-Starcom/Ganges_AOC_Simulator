"""Run one Milestone 4 passenger-flow scenario and write reproducible outputs.

Usage:
    python scripts/run_flow.py --scenario data/scenarios/flow_constrained.json
    python scripts/run_flow.py --scenario ... --seed 7 --output-dir /tmp/runs
    python scripts/run_flow.py --scenario ... --json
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
from simulation.infrastructure.facilities import InfrastructureError
from simulation.operations.flow_config import FlowError
from simulation.operations.runner import DEFAULT_FLOW_DIR, run_and_write
from simulation.passengers.models import PassengerValidationError
from simulation.scenario import Scenario, ScenarioValidationError


def _fmt(value, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{value}{suffix}"


def _print_report(run, run_dir: Path) -> None:
    summary = run.summary
    passengers = summary["passengers"]
    waits = summary["waiting_times_minutes"]
    queues = summary["queues"]
    area = summary["waiting_area"]
    facilities = summary["facilities"]
    costs = summary["costs"]

    print(f"Scenario: {summary['scenario_id']} | seed={summary['seed']}")
    print(
        f"Airport: {summary['airport_code']} | horizon {summary['duration_hours']:.0f}h "
        f"({summary['start_time']} -> {summary['end_time']})"
    )
    print(
        f"Demand requests: {summary['demand_requests']} | "
        f"departing this airport: {summary['departing_requests']} | "
        f"excluded (other origin): {summary['excluded_not_originating']} | "
        f"after horizon: {summary['not_admitted_after_horizon']} | "
        f"admitted: {summary['admitted_to_processing']}"
    )
    print("\nPassenger stages:")
    print(f"  completed check-in:        {passengers['completed_check_in']}")
    print(f"  completed security:        {passengers['completed_security']}")
    print(f"  reached post-security:     {passengers['reached_post_security_area']}")
    print(f"  completed at horizon:      {passengers['completed_processing_at_horizon']}")
    print(f"  unresolved at horizon:     {passengers['unresolved_at_horizon']}")
    print(
        f"    queued={passengers['queued_at_horizon']} "
        f"in_service={passengers['in_service_at_horizon']} "
        f"blocked_upstream={passengers['blocked_upstream_at_horizon']}"
    )
    print("\nWaiting times (minutes):")
    print(
        f"  check-in:  mean={_fmt(waits['check_in']['mean'])} "
        f"median={_fmt(waits['check_in']['median'])} "
        f"p95={_fmt(waits['check_in']['p95'])} "
        f"n={waits['check_in']['count']}"
    )
    print(
        f"  security:  mean={_fmt(waits['security']['mean'])} "
        f"median={_fmt(waits['security']['median'])} "
        f"p95={_fmt(waits['security']['p95'])} "
        f"n={waits['security']['count']}"
    )
    print(
        f"  total processing: mean={_fmt(waits['total_processing']['mean'])} "
        f"median={_fmt(waits['total_processing']['median'])} "
        f"n={waits['total_processing']['count']}"
    )
    print("\nFacilities:")
    for name, row in facilities.items():
        print(
            f"  {name:<18} units={row['units']:>2} "
            f"capacity={row['capacity_per_hour']:>4}/h "
            f"utilisation={_fmt(row['utilisation'])} "
            f"max_queue={queues[name]['max_length']} "
            f"mean_queue={_fmt(queues[name]['mean_length'])}"
        )
    print(
        f"\nWaiting area: capacity={area['capacity']} "
        f"max_occupancy={area['max_occupancy']} "
        f"occupancy_at_horizon={area['occupancy_at_horizon']} "
        f"blocking_events={area['blocking_events']} "
        f"blocked_at_horizon={area['blocked_at_horizon']} "
        f"capacity_violations={area['capacity_violations']}"
    )
    print(
        f"\nCosts: capital spent INR {costs['capital_spent']:,.0f} | "
        f"operating rate INR {costs['operating_cost_per_hour']:,.0f}/h | "
        f"horizon estimate INR {costs['operating_cost_for_horizon_estimate']:,.0f}"
    )
    print(f"Flow fingerprint: {summary['flow_fingerprint']}")
    print(f"\nOutput: {run_dir}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario", type=Path, required=True, help="Path to a flow scenario JSON file."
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
        default=DEFAULT_FLOW_DIR,
        help="Directory for flow outputs.",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print the summary JSON instead of text."
    )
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
