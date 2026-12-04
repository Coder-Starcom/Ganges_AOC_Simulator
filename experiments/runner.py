"""Repeatable, resumable experiment runner.

Raw run records are appended to ``raw/runs.jsonl``. A run is one policy applied
to one condition cell for one independent seed. Plans are computed once per
condition cell (and policy), then evaluated with the identical demand
realisation for every policy, so policy comparisons are paired by seed.

Resuming skips successful run keys. Failed run keys are retried and the latest
record wins during aggregation. A config-hash mismatch is refused instead of
silently mixing experiments.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog
from simulation.scenario import Scenario

from experiments.config import (
    ExperimentConfig,
    PROJECT_ROOT,
    run_key,
)
from experiments.variants import build_scenario
from optimisation.evaluation import ObjectiveConfig, evaluate_plan
from optimisation.plans import Plan
from optimisation.solver import (
    OptimisationConfig,
    build_problem_from_scenario,
    greedy_bottleneck_plan,
    run_optimiser_for_scenario,
)

SCHEMA_VERSION = 1
DEFAULT_RESULTS_ROOT = PROJECT_ROOT / "research" / "experiments" / "results"


class ExperimentRunError(RuntimeError):
    """Raised when raw results cannot be safely continued."""


def _code_version() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def _environment() -> dict:
    import numpy

    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "code_version": _code_version(),
    }


def _json_loads(text: str) -> dict:
    return json.loads(text)


@dataclass
class ExperimentRunner:
    config: ExperimentConfig
    output_dir: Path | None = None
    force: bool = False

    def __post_init__(self):
        self.output_dir = Path(self.output_dir or DEFAULT_RESULTS_ROOT / self.config.experiment_id)
        self.raw_path = self.output_dir / "raw" / "runs.jsonl"
        self.manifest_path = self.output_dir / "run_manifest.json"

    # -- persistence --------------------------------------------------------

    def _write_manifest(self) -> dict:
        manifest = {
            "experiment_id": self.config.experiment_id,
            "config_hash": self.config.config_hash,
            "config": self.config.to_dict(),
            "environment": _environment(),
            "schema_version": SCHEMA_VERSION,
        }
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return manifest

    def _read_existing(self) -> dict[str, dict]:
        if not self.raw_path.is_file():
            return {}
        records: dict[str, dict] = {}
        with self.raw_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = _json_loads(line)
                key = record.get("run_key")
                if key:
                    records[key] = record
        return records

    def _check_existing(self, existing: dict[str, dict]) -> None:
        if not existing:
            return
        hashes = {record.get("config_hash") for record in existing.values()}
        if hashes != {self.config.config_hash}:
            raise ExperimentRunError(
                "existing raw results were produced by a different config hash; "
                "use a new output directory or --force"
            )

    def _append(self, record: dict) -> None:
        self.raw_path.parent.mkdir(parents=True, exist_ok=True)
        with self.raw_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()

    # -- plans --------------------------------------------------------------

    def _optimiser_config(self, budget_amount: float) -> OptimisationConfig:
        # Planning seeds drive both the search and the final plan selection.
        # Evaluation seeds are never shown to the optimiser, so every reported
        # optimiser result is out-of-sample with respect to seed realisation.
        planning = self.config.planning_seeds
        return OptimisationConfig(
            beam_width=int(self.config.optimiser.get("beam_width", 2)),
            max_depth=int(self.config.optimiser.get("max_depth", 6)),
            objective=ObjectiveConfig(**self.config.objective),
            search_seeds=planning,
            evaluation_seeds=planning,
            budget_override=float(budget_amount),
        )

    def _build_plans(
        self,
        scenario: Scenario,
        budget_amount: float,
        catalog: FacilityCatalog,
        network: AirportNetwork,
    ) -> dict[str, tuple[Plan, dict]]:
        optimiser_config = self._optimiser_config(budget_amount)
        plans: dict[str, tuple[Plan, dict]] = {}
        if "no_investment" in self.config.policies:
            plans["no_investment"] = (Plan.empty(), {"source": "empty plan"})

        problem = None
        if "greedy_bottleneck" in self.config.policies:
            problem = build_problem_from_scenario(
                scenario,
                catalog=catalog,
                network=network,
                budget_override=budget_amount,
            )
            search_seeds = optimiser_config.search_seeds or problem.seeds
            greedy_plan, trace = greedy_bottleneck_plan(
                problem, optimiser_config, tuple(search_seeds)
            )
            plans["greedy_bottleneck"] = (
                greedy_plan,
                {"source": "greedy bottleneck rule", "trace": trace},
            )

        if "optimiser" in self.config.policies:
            result = run_optimiser_for_scenario(
                scenario,
                config=optimiser_config,
                catalog=catalog,
                network=network,
            )
            plans["optimiser"] = (
                result.recommended.plan,
                {
                    "source": "beam search",
                    "solver": result.solver,
                    "optimiser_objective": result.recommended.objective,
                    "optimiser_evaluation_seeds": list(result.evaluation_seeds),
                },
            )
        return plans

    # -- execution ----------------------------------------------------------

    def run(self) -> dict:
        if self.force and self.raw_path.exists():
            self.raw_path.unlink()
        existing = self._read_existing()
        self._check_existing(existing)
        manifest = self._write_manifest()

        catalog = FacilityCatalog.load()
        network = AirportNetwork.load()
        base_scenario = Scenario.load(self.config.scenario_path)

        successful_existing = {
            key for key, record in existing.items() if record.get("status") == "ok"
        }
        expected = self.config.expected_run_keys()
        missing_before = [key for key in expected if key not in successful_existing]
        if not missing_before:
            return {
                "experiment_id": self.config.experiment_id,
                "expected_runs": len(expected),
                "already_complete": True,
                "skipped": len(expected),
            }

        completed = 0
        failed = 0
        plan_cache: dict[tuple[str, str, str], dict[str, tuple[Plan, dict]]] = {}
        state_cache: dict[tuple[str, str, str], object] = {}
        for demand, budget, service in self.config.condition_combinations():
            cell_key = (demand.id, budget.id, service.id)
            needed = [
                policy
                for policy in self.config.policies
                if any(
                    run_key(
                        self.config.experiment_id,
                        demand.id,
                        budget.id,
                        service.id,
                        policy,
                        seed,
                    )
                    not in successful_existing
                    for seed in self.config.seeds
                )
            ]
            if not needed:
                continue
            scenario = build_scenario(base_scenario, demand, service)
            try:
                if cell_key not in plan_cache:
                    plan_cache[cell_key] = self._build_plans(
                        scenario, budget.amount, catalog, network
                    )
                plans = plan_cache[cell_key]
                if cell_key not in state_cache:
                    state_cache[cell_key] = build_problem_from_scenario(
                        scenario,
                        catalog=catalog,
                        network=network,
                        budget_override=budget.amount,
                    ).initial_state
                initial_state = state_cache[cell_key]
                plan_error = None
            except Exception as exc:  # recorded, not hidden
                plans = {}
                plan_error = f"{type(exc).__name__}: {exc}"
                initial_state = None

            for policy in self.config.policies:
                for seed in self.config.seeds:
                    key = run_key(
                        self.config.experiment_id,
                        demand.id,
                        budget.id,
                        service.id,
                        policy,
                        seed,
                    )
                    if key in successful_existing:
                        continue
                    common = {
                        "schema_version": SCHEMA_VERSION,
                        "run_key": key,
                        "experiment_id": self.config.experiment_id,
                        "config_hash": self.config.config_hash,
                        "code_version": manifest["environment"]["code_version"],
                        "scenario_id": base_scenario.scenario_id,
                        "base_scenario": self.config.base_scenario,
                        "demand_condition": demand.to_dict(),
                        "budget_condition": budget.to_dict(),
                        "service_condition": service.to_dict(),
                        "policy": policy,
                        "seed": seed,
                    }
                    if plan_error is not None or policy not in plans:
                        record = {
                            **common,
                            "status": "failed",
                            "error": plan_error or f"policy {policy} produced no plan",
                            "plan": None,
                            "plan_generation": None,
                            "metrics": None,
                            "evaluation_seconds": 0.0,
                        }
                        self._append(record)
                        failed += 1
                        print(f"FAILED {key}: {record['error']}", flush=True)
                        continue

                    plan, generation = plans[policy]
                    started = time.perf_counter()
                    try:
                        evaluation = evaluate_plan(
                            plan,
                            scenario,
                            initial_state,
                            catalog,
                            (seed,),
                            ObjectiveConfig(**self.config.objective),
                            network,
                        )
                        elapsed = time.perf_counter() - started
                        if not evaluation.feasible:
                            record = {
                                **common,
                                "status": "failed",
                                "error": evaluation.realised.error or "infeasible plan",
                                "plan": plan.to_dict(),
                                "plan_generation": generation,
                                "metrics": None,
                                "evaluation_seconds": round(elapsed, 4),
                            }
                            self._append(record)
                            failed += 1
                            print(f"FAILED {key}: {record['error']}", flush=True)
                            continue
                        record = {
                            **common,
                            "status": "ok",
                            "error": None,
                            "plan": plan.to_dict(),
                            "plan_generation": generation,
                            "metrics": evaluation.metrics_by_seed[0],
                            "evaluation_seconds": round(elapsed, 4),
                        }
                        self._append(record)
                        completed += 1
                        print(
                            f"ok {key} objective={evaluation.metrics_by_seed[0]['objective']:.0f}",
                            flush=True,
                        )
                    except Exception as exc:
                        elapsed = time.perf_counter() - started
                        record = {
                            **common,
                            "status": "failed",
                            "error": f"{type(exc).__name__}: {exc}",
                            "plan": plan.to_dict(),
                            "plan_generation": generation,
                            "metrics": None,
                            "evaluation_seconds": round(elapsed, 4),
                        }
                        self._append(record)
                        failed += 1
                        print(f"FAILED {key}: {record['error']}", flush=True)

        return {
            "experiment_id": self.config.experiment_id,
            "expected_runs": len(expected),
            "already_complete": False,
            "skipped": len(expected) - len(missing_before),
            "completed": completed,
            "failed": failed,
            "raw_path": str(self.raw_path),
            "manifest_path": str(self.manifest_path),
        }


def read_raw_records(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ExperimentRunError(f"invalid JSON at {path}:{line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ExperimentRunError(f"record at {path}:{line_number} is not an object")
            records.append(record)
    return records
