"""Recommend a budget-constrained infrastructure plan using the real simulator.

Examples:
    python scripts/optimise_airport.py --scenario data/scenarios/flight_bottleneck.json
    python scripts/optimise_airport.py --scenario data/scenarios/flight_gate_constrained.json \
        --budget 30000000 --seeds 202,203,204 --json data/processed/optimisation.json

The active game state is never modified. All costs and valuation weights are
synthetic modelling assumptions.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from optimisation.evaluation import ObjectiveConfig
from optimisation.reporting import format_text, write_json
from optimisation.solver import OptimisationConfig, run_optimiser


def _seed_list(value: str | None) -> tuple[int, ...] | None:
    if not value:
        return None
    seeds = []
    for item in value.split(","):
        item = item.strip()
        if not item:
            continue
        seeds.append(int(item))
    return tuple(seeds) or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        default="data/scenarios/flight_bottleneck.json",
        help="scenario JSON with flow and flights blocks",
    )
    parser.add_argument("--budget", type=float, default=None, help="override starting budget")
    parser.add_argument("--beam-width", type=int, default=2)
    parser.add_argument("--max-depth", type=int, default=6)
    parser.add_argument("--search-seeds", default=None, help="comma-separated demand seeds")
    parser.add_argument("--seeds", default=None, help="comma-separated validation seeds")
    parser.add_argument("--wait-value", type=float, default=25.0, help="INR per passenger-minute")
    parser.add_argument("--unresolved-penalty", type=float, default=1000.0)
    parser.add_argument(    "--no-gate-penalty", type=float, default=5000.0)
    parser.add_argument("--capital-charge-rate", type=float, default=0.02)
    parser.add_argument("--json", default=None, help="write full result JSON to this path, or - for stdout")
    args = parser.parse_args(argv)

    config = OptimisationConfig(
        beam_width=args.beam_width,
        max_depth=args.max_depth,
        objective=ObjectiveConfig(
            waiting_time_value_inr_per_minute=args.wait_value,
            unresolved_penalty_inr=args.unresolved_penalty,
            no_gate_penalty_inr=args.no_gate_penalty,
            capital_charge_rate=args.capital_charge_rate,
        ),
        search_seeds=_seed_list(args.search_seeds),
        evaluation_seeds=_seed_list(args.seeds),
        budget_override=args.budget,
    )
    result = run_optimiser(args.scenario, config=config)

    if args.json == "-":
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(format_text(result))
        if args.json:
            path = write_json(result, args.json)
            print(f"\nFull result written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
