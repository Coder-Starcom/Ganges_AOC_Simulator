"""Demonstrate the Milestone 3 infrastructure and construction economy.

Usage:
    python scripts/demo_infrastructure.py
    python scripts/demo_infrastructure.py --scenario data/scenarios/normal_demand.json
    python scripts/demo_infrastructure.py --construct security_lane:1 --upgrade CHK-03
    python scripts/demo_infrastructure.py --json

Every printed number comes from the live state and facility catalogue.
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
from simulation.infrastructure.facilities import (
    FacilityCatalog,
    FacilityType,
    InfrastructureError,
)
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.reporting import action_lines, snapshot_lines
from simulation.scenario import Scenario, ScenarioValidationError

DEFAULT_SCENARIO = PROJECT_ROOT / "data" / "scenarios" / "normal_demand.json"


def _parse_construct(raw: str) -> tuple[FacilityType, int]:
    if ":" not in raw:
        raise InfrastructureError(
            f"--construct must look like check_in_counter:2, got {raw!r}"
        )
    type_text, units_text = raw.split(":", 1)
    try:
        facility_type = FacilityType(type_text)
    except ValueError as exc:
        raise InfrastructureError(f"unknown facility type: {type_text!r}") from exc
    try:
        units = int(units_text)
    except ValueError as exc:
        raise InfrastructureError(f"units must be an integer, got {units_text!r}") from exc
    if units <= 0:
        raise InfrastructureError("units must be positive")
    return facility_type, units


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        type=Path,
        default=DEFAULT_SCENARIO,
        help="Scenario supplying the airport and initial infrastructure.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="Facility catalogue JSON (defaults to data/config/facility_catalog.json).",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
        help="Directory containing the validated network files.",
    )
    parser.add_argument(
        "--construct",
        default="check_in_counter:2",
        help="Facility units to build, formatted as type:units.",
    )
    parser.add_argument(
        "--upgrade",
        default=None,
        help="Optional facility id to upgrade, for example CHK-01.",
    )
    parser.add_argument(
        "--period-hours",
        type=int,
        default=None,
        help="Override the operating-cost estimate period.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit a machine-readable JSON report instead of text.",
    )
    args = parser.parse_args(argv)

    try:
        scenario = Scenario.load(args.scenario)
        catalog = FacilityCatalog.load(args.catalog)
        network = AirportNetwork.load(args.processed_dir)
        infrastructure = AirportInfrastructure.from_scenario(
            scenario, catalog=catalog, network=network
        )
        period_hours = (
            scenario.infrastructure.operating_cost_period_hours
            if args.period_hours is None
            else args.period_hours
        )
        if period_hours <= 0:
            raise InfrastructureError("--period-hours must be positive")

        initial_state = infrastructure.state
        receipts = []
        if args.construct:
            facility_type, units = _parse_construct(args.construct)
            receipts.append(infrastructure.construct(facility_type, units))
        if args.upgrade:
            receipts.append(infrastructure.upgrade(args.upgrade))

        if args.json:
            payload = {
                "initial": initial_state.to_dict(),
                "actions": [receipt.to_dict() for receipt in receipts],
                "updated": infrastructure.state.to_dict(),
                "operating_cost_period_hours": period_hours,
                "operating_cost_estimate": infrastructure.state.operating_cost_for_minutes(
                    period_hours * 60
                ),
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0

        print("== Initial infrastructure ==")
        for line in snapshot_lines(initial_state, catalog, period_hours):
            print(line)

        if receipts:
            print("\n== Accepted action(s) ==")
            for receipt in receipts:
                for line in action_lines(receipt, catalog):
                    print(line)
                print()

            print("== Updated infrastructure ==")
            for line in snapshot_lines(infrastructure.state, catalog, period_hours):
                print(line)
        return 0
    except (
        ScenarioValidationError,
        NetworkError,
        InfrastructureError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
