"""Check that identical scenario+seed yields identical demand, and that a
different seed can produce different demand.

Usage:
    python scripts/reproducibility_experiment.py --scenario data/scenarios/normal_demand.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.airport.network import AirportNetwork, NetworkError
from simulation.passengers.models import PassengerValidationError
from simulation.runner import run_scenario
from simulation.scenario import Scenario, ScenarioValidationError

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "reproducibility"


def scenario_hash(scenario: Scenario) -> str:
    payload = json.dumps(scenario.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--alt-seed", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)

    try:
        scenario = Scenario.load(args.scenario)
        network = AirportNetwork.load()
        seed = scenario.random_seed if args.seed is None else args.seed
        alt_seed = (seed + 1) if args.alt_seed is None else args.alt_seed
        if alt_seed == seed:
            raise ValueError("--alt-seed must differ from --seed")

        first = run_scenario(scenario, network=network, seed_override=seed)
        second = run_scenario(scenario, network=network, seed_override=seed)
        alternative = run_scenario(scenario, network=network, seed_override=alt_seed)
    except (
        ScenarioValidationError,
        NetworkError,
        PassengerValidationError,
        ValueError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    identical_same_seed = first.summary["passenger_fingerprint"] == second.summary[
        "passenger_fingerprint"
    ]
    different_seed_differs = first.summary["passenger_fingerprint"] != alternative.summary[
        "passenger_fingerprint"
    ]
    result = {
        "scenario_id": scenario.scenario_id,
        "scenario_config_sha256": scenario_hash(scenario),
        "seed": seed,
        "alt_seed": alt_seed,
        "same_seed_run_1_fingerprint": first.summary["passenger_fingerprint"],
        "same_seed_run_2_fingerprint": second.summary["passenger_fingerprint"],
        "alternative_seed_fingerprint": alternative.summary["passenger_fingerprint"],
        "same_seed_passenger_counts": [
            first.summary["total_passengers"],
            second.summary["total_passengers"],
        ],
        "alternative_seed_passenger_count": alternative.summary["total_passengers"],
        "same_seed_identical": identical_same_seed,
        "different_seed_differs": different_seed_differs,
        "passed": identical_same_seed and different_seed_differs,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = args.output_dir / f"{scenario.scenario_id}_seed{seed}_reproducibility.json"
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2, sort_keys=True))
    print(f"\nWrote {output_path}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
