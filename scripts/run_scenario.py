"""Run one demand scenario and write reproducible outputs.

Usage:
    python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json
    python scripts/run_scenario.py --scenario ... --seed 7 --output-dir /tmp/runs
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.airport.network import AirportNetwork, NetworkError
from simulation.passengers.models import PassengerValidationError
from simulation.runner import DEFAULT_RUN_DIR, run_and_write
from simulation.scenario import Scenario, ScenarioValidationError


def _print_report(run, run_dir: Path) -> None:
    summary = run.summary
    print(f"Scenario: {summary['scenario_id']} | seed={summary['seed']}")
    print(
        f"Window: {summary['start_time']} -> {summary['end_time']} "
        f"({summary['duration_hours']:.0f}h, {summary['time_step_minutes']}m steps)"
    )
    print(
        f"Demand requests: {summary['total_passengers']} | "
        f"with itinerary: {summary['total_served_with_itinerary']} | "
        f"unserved: {summary['total_unserved']}"
    )
    print(f"Passenger fingerprint: {summary['passenger_fingerprint']}")
    print("\nBy category:")
    for row in summary["by_category"]:
        mean_wtp = row["mean_willingness_to_pay"]
        mean_wtp_text = f"INR {mean_wtp:,.0f}" if mean_wtp is not None else "n/a"
        print(
            f"  {row['category']:<14} count={row['count']:>6} "
            f"share={row['share']:.3f} unserved={row['unserved']:>5} "
            f"meanWTP={mean_wtp_text}"
        )
    print("\nTop routes:")
    for row in sorted(summary["by_route"], key=lambda item: (-item["count"], item["origin"]))[:8]:
        print(
            f"  {row['origin']}->{row['destination']}: {row['count']} requests, "
            f"{row['unserved']} unserved"
        )
    print("\nWillingness to pay (INR):")
    wtp = summary["willingness_to_pay"]
    print(
        f"  mean={wtp['mean']:,.0f} median={wtp['median']:,.0f} "
        f"p25={wtp['p25']:,.0f} p75={wtp['p75']:,.0f} "
        f"min={wtp['min']:,.0f} max={wtp['max']:,.0f}"
    )
    if summary["unserved_reasons"]:
        print(f"\nUnserved reasons: {summary['unserved_reasons']}")
    print(f"\nOutput: {run_dir}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        type=Path,
        required=True,
        help="Path to a scenario JSON file.",
    )
    parser.add_argument("--seed", type=int, default=None, help="Override the scenario seed.")
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
        help="Directory containing network_airports.csv and network_routes.csv.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_RUN_DIR,
        help="Directory for run outputs.",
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
    except (ScenarioValidationError, NetworkError, PassengerValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    _print_report(run, run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
