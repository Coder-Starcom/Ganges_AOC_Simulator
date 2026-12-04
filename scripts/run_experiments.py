"""Run, aggregate and plot a reproducible experiment configuration.

Examples:
    python scripts/run_experiments.py --config data/experiments/main_grid.json
    python scripts/run_experiments.py --config data/experiments/main_grid.json --force
    python scripts/run_experiments.py --config data/experiments/main_grid.json \
        --aggregate-only
    python scripts/run_experiments.py --config data/experiments/main_grid.json \
        --plots-only

Raw records are appended to ``<output-root>/<experiment_id>/raw/runs.jsonl``.
Re-running without ``--force`` skips successful run keys, so an interrupted
experiment resumes from its saved records. The derived summary and all plots
are rebuilt from the saved records on every invocation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiments.aggregate import load_and_write_summary
from experiments.config import ExperimentConfig, ExperimentConfigError
from experiments.plots import generate_all_plots
from experiments.runner import (
    DEFAULT_RESULTS_ROOT,
    ExperimentRunError,
    ExperimentRunner,
    read_raw_records,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="experiment configuration JSON")
    parser.add_argument(
        "--output-root",
        default=str(DEFAULT_RESULTS_ROOT),
        help="directory that holds one subdirectory per experiment",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="delete existing raw records and rerun every cell",
    )
    parser.add_argument(
        "--aggregate-only",
        action="store_true",
        help="do not run simulations; rebuild summary and plots from saved raw records",
    )
    parser.add_argument(
        "--plots-only",
        action="store_true",
        help="rebuild only the figures from the saved summary and raw records",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="skip figure generation",
    )
    args = parser.parse_args(argv)

    try:
        config = ExperimentConfig.load(args.config)
    except ExperimentConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    output_dir = Path(args.output_root) / config.experiment_id
    print(f"Experiment: {config.experiment_id} v{config.version}")
    print(f"Config hash: {config.config_hash}")
    print(f"Evaluation seeds: {list(config.seeds)}")
    print(f"Planning seeds: {list(config.planning_seeds)}")
    print(f"Expected runs: {len(config.expected_run_keys())}")
    print(f"Output: {output_dir}")

    result = None
    if not args.aggregate_only and not args.plots_only:
        runner = ExperimentRunner(config, output_dir=output_dir, force=args.force)
        try:
            result = runner.run()
        except ExperimentRunError as exc:
            print(f"run error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2, sort_keys=True))

    raw_path = output_dir / "raw" / "runs.jsonl"
    if not raw_path.is_file():
        print(f"no raw results at {raw_path}; nothing to aggregate", file=sys.stderr)
        return 1

    if args.plots_only:
        summary_path = output_dir / "derived" / "summary.json"
        if not summary_path.is_file():
            print(f"no summary at {summary_path}; run aggregation first", file=sys.stderr)
            return 1
        records = read_raw_records(raw_path)
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    else:
        try:
            summary = load_and_write_summary(config, output_dir)
        except ExperimentRunError as exc:
            print(f"aggregation error: {exc}", file=sys.stderr)
            return 2
        records = read_raw_records(raw_path)

    print(
        "Aggregate: "
        f"{summary['successful_runs']}/{summary['expected_runs']} successful, "
        f"{summary['failed_runs']} failed, {len(summary['missing_runs'])} missing"
    )
    if summary["failed_run_keys"]:
        print("Failed run keys:")
        for key in summary["failed_run_keys"]:
            print(f"  - {key}")

    if not args.no_plots:
        paths = generate_all_plots(config, summary, records, output_dir)
        print("Figures:")
        for path in paths:
            print(f"  - {path}")

    complete = (
        summary["successful_runs"] == summary["expected_runs"]
        and not summary["failed_run_keys"]
        and not summary["missing_runs"]
    )
    if not complete:
        print("Experiment incomplete: see failures and missing runs above.", file=sys.stderr)
        return 1
    print("Experiment complete and internally consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
