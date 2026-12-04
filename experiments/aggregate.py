"""Aggregate raw experiment records into reproducible summary tables.

Every aggregate is computed from the saved raw records; the summary keeps the
list of run keys and the raw file it was built from. Statistics are the mean,
sample standard deviation and a two-sided 95% confidence interval of the mean.
With fewer than two runs no interval is reported.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from experiments.config import ExperimentConfig
from experiments.runner import read_raw_records

SCHEMA_VERSION = 1

# 95% two-sided Student t critical values for df 1..30 (df > 30 uses 1.96).
_T_CRIT_95 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    11: 2.201,
    12: 2.179,
    13: 2.160,
    14: 2.145,
    15: 2.131,
    16: 2.120,
    17: 2.110,
    18: 2.101,
    19: 2.093,
    20: 2.086,
    21: 2.080,
    22: 2.074,
    23: 2.069,
    24: 2.064,
    25: 2.060,
    26: 2.056,
    27: 2.052,
    28: 2.048,
    29: 2.045,
    30: 2.042,
}

METRICS = (
    "objective",
    "waiting_time_cost",
    "operating_cost_over_horizon",
    "capital_charge",
    "total_waiting_minutes",
    "mean_wait_minutes",
    "p95_wait_minutes",
    "admitted_to_processing",
    "completed_processing",
    "completion_rate",
    "unresolved_at_horizon",
    "boarded",
    "no_gate_passengers",
    "no_seat_passengers",
    "capital_expenditure",
    "operating_cost_per_hour",
    "gate_utilisation",
)

REQUIRED_RECORD_KEYS = {
    "schema_version",
    "run_key",
    "experiment_id",
    "config_hash",
    "demand_condition",
    "budget_condition",
    "service_condition",
    "policy",
    "seed",
    "status",
    "error",
    "plan",
    "plan_generation",
    "metrics",
    "evaluation_seconds",
}


def _t_critical(df: int) -> float:
    return _T_CRIT_95.get(df, 1.96)


def summarize(values: list[float]) -> dict:
    clean = [float(value) for value in values if value is not None]
    n = len(clean)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "sd": None,
            "ci95_half_width": None,
            "ci95_low": None,
            "ci95_high": None,
            "min": None,
            "max": None,
        }
    mean = sum(clean) / n
    minimum = min(clean)
    maximum = max(clean)
    if n < 2:
        return {
            "n": n,
            "mean": round(mean, 6),
            "sd": None,
            "ci95_half_width": None,
            "ci95_low": None,
            "ci95_high": None,
            "min": round(minimum, 6),
            "max": round(maximum, 6),
        }
    variance = sum((value - mean) ** 2 for value in clean) / (n - 1)
    sd = math.sqrt(variance)
    half = _t_critical(n - 1) * sd / math.sqrt(n)
    return {
        "n": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "ci95_half_width": round(half, 6),
        "ci95_low": round(mean - half, 6),
        "ci95_high": round(mean + half, 6),
        "min": round(minimum, 6),
        "max": round(maximum, 6),
    }


def _plan_signature(record: dict) -> str:
    return json.dumps(record.get("plan"), sort_keys=True, separators=(",", ":"))


def _paired_comparisons(
    groups: dict[tuple[str, str, str, str], list[dict]],
    policies: tuple[str, ...],
) -> list[dict]:
    """Paired per-seed differences between policies inside each cell.

    Policy runs in a cell share the same demand realisation for a given seed, so
    a paired difference removes demand-realisation noise. The interval is the
    same two-sided 95% Student-t interval used elsewhere. ``excludes_zero`` is
    reported only as the interval property it is; with five seeds it is weak
    evidence, not a strong significance claim.
    """
    comparisons = []
    cells = sorted({key[:3] for key in groups})
    for demand_id, budget_id, service_id in cells:
        for i, first in enumerate(policies):
            for second in policies[i + 1:]:
                first_rows = {
                    record["seed"]: record
                    for record in groups.get((demand_id, budget_id, service_id, first), [])
                }
                second_rows = {
                    record["seed"]: record
                    for record in groups.get((demand_id, budget_id, service_id, second), [])
                }
                seeds = sorted(set(first_rows) & set(second_rows))
                if len(seeds) < 2:
                    continue
                differences = [
                    first_rows[seed]["metrics"]["objective"]
                    - second_rows[seed]["metrics"]["objective"]
                    for seed in seeds
                ]
                stats = summarize(differences)
                comparisons.append(
                    {
                        "demand_condition_id": demand_id,
                        "budget_condition_id": budget_id,
                        "service_condition_id": service_id,
                        "first": first,
                        "second": second,
                        "difference": "first_minus_second",
                        "seeds": seeds,
                        "n": stats["n"],
                        "mean_difference": stats["mean"],
                        "sd": stats["sd"],
                        "ci95_half_width": stats["ci95_half_width"],
                        "ci95_low": stats["ci95_low"],
                        "ci95_high": stats["ci95_high"],
                        "excludes_zero": bool(
                            stats["ci95_low"] is not None
                            and (stats["ci95_low"] > 0 or stats["ci95_high"] < 0)
                        ),
                    }
                )
    return comparisons


def aggregate_records(config: ExperimentConfig, records: list[dict]) -> dict:
    """Build the complete summary from raw records."""
    latest: dict[str, dict] = {}
    invalid: list[dict] = []
    for index, record in enumerate(records):
        missing = REQUIRED_RECORD_KEYS - set(record)
        if missing:
            invalid.append({"index": index, "reason": f"missing keys: {sorted(missing)}"})
            continue
        if record.get("experiment_id") != config.experiment_id:
            invalid.append(
                {"index": index, "reason": "experiment_id does not match the config"}
            )
            continue
        if record.get("config_hash") != config.config_hash:
            invalid.append({"index": index, "reason": "config_hash does not match the config"})
            continue
        latest[record["run_key"]] = record

    expected = config.expected_run_keys()
    missing_runs = [key for key in expected if key not in latest]
    failed = [
        record
        for record in latest.values()
        if record.get("status") != "ok" or not isinstance(record.get("metrics"), dict)
    ]
    successful = [
        record
        for record in latest.values()
        if record.get("status") == "ok" and isinstance(record.get("metrics"), dict)
    ]

    groups: dict[tuple[str, str, str, str], list[dict]] = {}
    for record in successful:
        key = (
            record["demand_condition"]["id"],
            record["budget_condition"]["id"],
            record["service_condition"]["id"],
            record["policy"],
        )
        groups.setdefault(key, []).append(record)

    demand_by_id = {item.id: item for item in config.demand_conditions}
    budget_by_id = {item.id: item for item in config.budget_conditions}
    service_by_id = {item.id: item for item in config.service_conditions}

    rows = []
    for (demand_id, budget_id, service_id, policy), group in sorted(groups.items()):
        group = sorted(group, key=lambda record: record["seed"])
        metrics = {}
        for metric in METRICS:
            values = [
                record["metrics"].get(metric)
                for record in group
                if record["metrics"].get(metric) is not None
            ]
            metrics[metric] = summarize(values)
        plans: dict[str, dict] = {}
        for record in group:
            signature = _plan_signature(record)
            entry = plans.setdefault(
                signature,
                {
                    "plan": record["plan"],
                    "source": (record.get("plan_generation") or {}).get("source"),
                    "count": 0,
                },
            )
            entry["count"] += 1
        rows.append(
            {
                "demand_condition": demand_by_id[demand_id].to_dict(),
                "budget_condition": budget_by_id[budget_id].to_dict(),
                "service_condition": service_by_id[service_id].to_dict(),
                "policy": policy,
                "seeds": [record["seed"] for record in group],
                "run_keys": [record["run_key"] for record in group],
                "plans": sorted(plans.values(), key=lambda item: -item["count"]),
                "metrics": metrics,
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": config.experiment_id,
        "config_hash": config.config_hash,
        "expected_runs": len(expected),
        "recorded_runs": len(latest),
        "successful_runs": len(successful),
        "failed_runs": len(failed),
        "missing_runs": missing_runs,
        "invalid_records": invalid,
        "failed_run_keys": sorted(record["run_key"] for record in failed),
        "groups": rows,
        "comparisons": _paired_comparisons(groups, tuple(config.policies)),
    }


def write_summary(
    config: ExperimentConfig,
    records: list[dict],
    output_dir: str | Path,
    raw_path: str | Path | None = None,
) -> dict:
    output_dir = Path(output_dir)
    derived_dir = output_dir / "derived"
    derived_dir.mkdir(parents=True, exist_ok=True)
    summary = aggregate_records(config, records)
    summary["raw_source"] = str(raw_path) if raw_path else None
    (derived_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    fields = [
        "demand_condition",
        "budget_condition",
        "service_condition",
        "policy",
        "n",
    ]
    for metric in METRICS:
        fields.extend([f"{metric}_mean", f"{metric}_sd", f"{metric}_ci95_half_width"])
    with (derived_dir / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in summary["groups"]:
            flat = {
                "demand_condition": row["demand_condition"]["id"],
                "budget_condition": row["budget_condition"]["id"],
                "service_condition": row["service_condition"]["id"],
                "policy": row["policy"],
                "n": row["metrics"]["objective"]["n"],
            }
            for metric in METRICS:
                stats = row["metrics"][metric]
                flat[f"{metric}_mean"] = stats["mean"]
                flat[f"{metric}_sd"] = stats["sd"]
                flat[f"{metric}_ci95_half_width"] = stats["ci95_half_width"]
            writer.writerow(flat)
    return summary


def load_and_write_summary(
    config: ExperimentConfig,
    output_dir: str | Path,
) -> dict:
    output_dir = Path(output_dir)
    raw_path = output_dir / "raw" / "runs.jsonl"
    records = read_raw_records(raw_path)
    return write_summary(config, records, output_dir, raw_path=raw_path)
