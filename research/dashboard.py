"""Service layer for the research dashboard and 3D digital twin.

Everything here is additive: the game session manager, engine and optimisation
solver are called as-is. Runs are executed synchronously (the engine is a batch
simulator), persisted as JSON, and replayed by the frontend. Optimisation is
submitted to a single background worker because it can take tens of seconds.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from optimisation.evaluation import ObjectiveConfig
from optimisation.plans import Plan, realise_plan
from optimisation.solver import OptimisationConfig, OptimisationError, run_optimiser_for_scenario
from simulation.flights.runner import run_flights
from simulation.infrastructure.config import FacilitySeed
from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.runner import run_flow
from simulation.scenario import Scenario, ScenarioValidationError
from visualisation.twin import build_twin

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"
EXPERIMENT_DIR = PROJECT_ROOT / "data" / "experiments"
RESULT_DIR = PROJECT_ROOT / "research" / "experiments" / "results"
RUN_DIR = PROJECT_ROOT / "data" / "processed" / "research_runs"
OPTIMISATION_DIR = PROJECT_ROOT / "data" / "processed" / "optimisation_runs"
CATALOG_PATH = PROJECT_ROOT / "data" / "config" / "facility_catalog.json"


class ResearchError(ValueError):
    """Invalid research request; ``status_code`` is used by the API adapter."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


# -- scenarios ---------------------------------------------------------------


def scenario_paths() -> dict[str, Path]:
    return {
        path.stem: path
        for path in sorted(SCENARIO_DIR.glob("*.json"))
        if path.is_file()
    }


def load_scenario(scenario_id: str) -> Scenario:
    path = scenario_paths().get(scenario_id)
    if path is None:
        raise ResearchError(f"unknown scenario {scenario_id!r}", status_code=404)
    try:
        return Scenario.load(path)
    except (ScenarioValidationError, ValueError) as exc:
        raise ResearchError(f"scenario {scenario_id!r} is invalid: {exc}") from exc


def _facility_units(scenario: Scenario) -> dict[str, int]:
    if scenario.infrastructure is None:
        return {}
    return {
        seed.facility_type.value: seed.units
        for seed in scenario.infrastructure.initial_facilities
    }


def scenario_summary(scenario: Scenario) -> dict:
    flow_only = scenario.flow is not None and scenario.flights is None
    flights_only = scenario.flights is not None and scenario.flow is None
    playable = scenario.flow is not None and scenario.flights is not None
    return {
        "scenario_id": scenario.scenario_id,
        "name": scenario.name,
        "description": scenario.description,
        "playable": playable,
        "kind": "flow_and_flights" if playable else ("flow_only" if flow_only else "flights_only"),
        "simulation": scenario.simulation.to_dict(),
        "duration_minutes": scenario.simulation.duration_minutes,
        "random_seed": scenario.random_seed,
        "demand_intensity": scenario.demand_intensity,
        "starting_capital_inr": (
            scenario.infrastructure.starting_capital_inr
            if scenario.infrastructure
            else None
        ),
        "facility_units": _facility_units(scenario),
        "route_count": len(scenario.routes),
        "airport": (
            {
                "code": scenario.infrastructure.airport.code,
                "name": scenario.infrastructure.airport.name,
            }
            if scenario.infrastructure
            else None
        ),
        "service_variability": {
            facility_type.value: config.coefficient_of_variation
            for facility_type, config in (
                scenario.flow.service_times.items() if scenario.flow else ()
            )
        },
        "overrides_supported": {
            "seed": True,
            "demand_intensity": True,
            "starting_capital_inr": scenario.infrastructure is not None,
            "facility_units": scenario.infrastructure is not None,
            "service_variability": scenario.flow is not None,
        },
    }


def list_scenarios() -> list[dict]:
    rows = []
    for scenario_id, path in scenario_paths().items():
        try:
            rows.append(scenario_summary(Scenario.load(path)))
        except (ScenarioValidationError, ValueError):
            rows.append(
                {
                    "scenario_id": scenario_id,
                    "name": scenario_id,
                    "description": "Scenario file could not be validated.",
                    "playable": False,
                    "kind": "invalid",
                }
            )
    rows.sort(key=lambda row: (not row.get("playable", False), row["scenario_id"]))
    return rows


def scenario_detail(scenario_id: str) -> dict:
    scenario = load_scenario(scenario_id)
    detail = scenario_summary(scenario)
    detail["config"] = scenario.to_dict()
    detail["facility_catalog"] = get_catalog()
    return detail


def get_catalog() -> dict:
    return _read_json(CATALOG_PATH)


# -- run creation ------------------------------------------------------------


def _apply_overrides(scenario: Scenario, overrides: dict) -> Scenario:
    seed = overrides.get("seed")
    if seed is not None:
        scenario = replace(scenario, random_seed=int(seed))
    demand = overrides.get("demand_intensity")
    if demand is not None:
        scenario = replace(scenario, demand_intensity=float(demand))
    capital = overrides.get("starting_capital_inr")
    units = overrides.get("facility_units")
    check_in_cv = overrides.get("check_in_cv")
    security_cv = overrides.get("security_cv")

    if capital is not None:
        if scenario.infrastructure is None:
            raise ResearchError("this scenario has no infrastructure block")
        scenario = replace(
            scenario,
            infrastructure=replace(
                scenario.infrastructure, starting_capital_inr=float(capital)
            ),
        )
    if units is not None:
        if scenario.infrastructure is None:
            raise ResearchError("this scenario has no infrastructure block")
        seeds = []
        for name, value in units.items():
            try:
                facility_type = FacilityType(name)
            except ValueError as exc:
                raise ResearchError(f"unknown facility type {name!r}") from exc
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ResearchError(
                    f"facility_units[{name}] must be a positive integer"
                )
            seeds.append(FacilitySeed(facility_type=facility_type, units=value))
        if not seeds:
            raise ResearchError("facility_units must not be empty")
        scenario = replace(
            scenario,
            infrastructure=replace(
                scenario.infrastructure, initial_facilities=tuple(seeds)
            ),
        )
    if check_in_cv is not None or security_cv is not None:
        if scenario.flow is None:
            raise ResearchError("this scenario has no passenger-flow block")
        service_times = dict(scenario.flow.service_times)
        for facility_type, value in (
            (FacilityType.CHECK_IN_COUNTER, check_in_cv),
            (FacilityType.SECURITY_LANE, security_cv),
        ):
            if value is None:
                continue
            if facility_type not in service_times:
                raise ResearchError(
                    f"scenario does not define service times for {facility_type.value}"
                )
            service_times[facility_type] = replace(
                service_times[facility_type], coefficient_of_variation=float(value)
            )
        scenario = replace(
            scenario, flow=replace(scenario.flow, service_times=service_times)
        )
    return scenario


def _effective_config(scenario: Scenario) -> dict:
    return {
        "scenario_id": scenario.scenario_id,
        "seed": scenario.random_seed,
        "demand_intensity": scenario.demand_intensity,
        "duration_minutes": scenario.simulation.duration_minutes,
        "starting_capital_inr": (
            scenario.infrastructure.starting_capital_inr
            if scenario.infrastructure
            else None
        ),
        "facility_units": _facility_units(scenario),
        "service_variability": {
            facility_type.value: config.coefficient_of_variation
            for facility_type, config in (
                scenario.flow.service_times.items() if scenario.flow else ()
            )
        },
    }


def run_id_for(config: dict) -> str:
    digest = hashlib.sha1(
        json.dumps(config, sort_keys=True).encode("utf-8")
    ).hexdigest()[:10]
    return f"run_{config['scenario_id']}_s{config['seed']}_{digest}"


def _execute(scenario: Scenario, label: str | None = None) -> tuple[dict, dict]:
    if scenario.flow is None or scenario.flights is None:
        raise ResearchError(
            "a 3D run requires a scenario with both passenger flow and flight operations",
            status_code=422,
        )
    try:
        flight_run = run_flights(scenario)
    except (ValueError, RuntimeError) as exc:
        raise ResearchError(f"simulation failed: {exc}", status_code=422) from exc
    twin = build_twin(flight_run.flow_run, flight_run)
    config = _effective_config(scenario)
    run_id = run_id_for(config)
    summary = {
        "id": run_id,
        "status": "completed",
        "label": label or scenario.name,
        "created_at": _now(),
        "scenario_id": scenario.scenario_id,
        "scenario_name": scenario.name,
        "seed": scenario.random_seed,
        "config": config,
        "kpis": twin["kpis"],
        "meta": twin["meta"],
        "assumptions": twin["assumptions"],
    }
    twin_payload = {
        "run": summary,
        "kpis": twin["kpis"],
        "meta": twin["meta"],
        "layout": twin["layout"],
        "series": twin["series"],
        "agents": twin["agents"],
        "aircraft": twin["aircraft"],
        "channels": twin["channels"],
        "facility_metrics": twin["facility_metrics"],
        "events": twin["events"],
        "assumptions": twin["assumptions"],
        "presentation": {
            "engine_is_source_of_truth": True,
            "positions_are_derived": True,
            "aggregation_supported": True,
            "replay_only": True,
            "notes": [
                "This payload was computed from a completed engine run.",
                "The dashboard replays it; it is not a live streaming simulation.",
                "Passenger positions are presentation-layer estimates derived from recorded states.",
            ],
        },
    }
    _write_json(RUN_DIR / f"{run_id}.json", summary)
    _write_json(RUN_DIR / f"{run_id}.twin.json", twin_payload)
    return summary, twin_payload


def create_run(
    scenario_id: str,
    *,
    seed: int | None = None,
    demand_intensity: float | None = None,
    starting_capital_inr: float | None = None,
    facility_units: dict[str, int] | None = None,
    check_in_cv: float | None = None,
    security_cv: float | None = None,
    label: str | None = None,
) -> dict:
    scenario = load_scenario(scenario_id)
    scenario = _apply_overrides(
        scenario,
        {
            "seed": seed,
            "demand_intensity": demand_intensity,
            "starting_capital_inr": starting_capital_inr,
            "facility_units": facility_units,
            "check_in_cv": check_in_cv,
            "security_cv": security_cv,
        },
    )
    summary, _ = _execute(scenario, label)
    return summary


def list_runs() -> list[dict]:
    rows = []
    if RUN_DIR.is_dir():
        for path in RUN_DIR.glob("run_*.json"):
            if path.name.endswith(".twin.json"):
                continue
            try:
                rows.append(_read_json(path))
            except (OSError, json.JSONDecodeError):
                continue
    rows.sort(key=lambda row: row.get("created_at", ""), reverse=True)
    return rows


def get_run(run_id: str) -> dict:
    path = RUN_DIR / f"{run_id}.json"
    if not path.is_file():
        raise ResearchError(f"unknown run {run_id!r}", status_code=404)
    return _read_json(path)


def get_twin(run_id: str) -> dict:
    path = RUN_DIR / f"{run_id}.twin.json"
    if not path.is_file():
        if not (RUN_DIR / f"{run_id}.json").is_file():
            raise ResearchError(f"unknown run {run_id!r}", status_code=404)
        raise ResearchError(
            f"run {run_id!r} has no visualisation payload", status_code=409
        )
    return _read_json(path)


def export_run(run_id: str, fmt: str) -> tuple[str, str, str]:
    """Return ``(content, media_type, filename)`` for a completed run."""
    summary = get_run(run_id)
    twin = get_twin(run_id)
    if fmt == "json":
        payload = {
            "run": summary,
            "series": twin["series"],
            "events": twin["events"],
            "facility_metrics": twin["facility_metrics"],
            "assumptions": twin["assumptions"],
        }
        return (
            json.dumps(payload, indent=2),
            "application/json",
            f"{run_id}.json",
        )
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        series = twin["series"]["series"]
        keys = ["times", *series.keys()]
        writer.writerow(["minute", *series.keys()])
        for index, minute in enumerate(twin["series"]["times"]):
            writer.writerow(
                [minute, *[series[key][index] for key in series.keys()]]
            )
        return (
            buffer.getvalue(),
            "text/csv",
            f"{run_id}_series.csv",
        )
    raise ResearchError("export format must be 'csv' or 'json'", status_code=422)


# -- experiments -------------------------------------------------------------


def list_experiments() -> list[dict]:
    rows = []
    for path in sorted(EXPERIMENT_DIR.glob("*.json")):
        config = _read_json(path)
        experiment_id = config.get("experiment_id", path.stem)
        result_dir = RESULT_DIR / experiment_id
        summary_path = result_dir / "derived" / "summary.json"
        manifest_path = result_dir / "run_manifest.json"
        row = {
            "experiment_id": experiment_id,
            "description": config.get("description", ""),
            "config": config,
            "status": "not_run",
            "result_available": False,
            "expected_runs": config.get("expected_runs"),
            "recorded_runs": None,
            "successful_runs": None,
            "failed_runs": None,
            "groups": [],
            "comparisons": [],
            "environment": None,
            "config_hash": None,
        }
        if summary_path.is_file():
            summary = _read_json(summary_path)
            row.update(
                {
                    "status": (
                        "completed"
                        if summary.get("recorded_runs")
                        == summary.get("expected_runs")
                        and not summary.get("failed_runs")
                        else "partial"
                    ),
                    "result_available": True,
                    "expected_runs": summary.get("expected_runs"),
                    "recorded_runs": summary.get("recorded_runs"),
                    "successful_runs": summary.get("successful_runs"),
                    "failed_runs": summary.get("failed_runs"),
                    "groups": summary.get("groups", []),
                    "comparisons": summary.get("comparisons", []),
                    "config_hash": summary.get("config_hash"),
                }
            )
        if manifest_path.is_file():
            manifest = _read_json(manifest_path)
            row["environment"] = manifest.get("environment")
            row["config_hash"] = row["config_hash"] or manifest.get("config_hash")
        rows.append(row)
    return rows


def get_experiment(experiment_id: str) -> dict:
    for row in list_experiments():
        if row["experiment_id"] == experiment_id:
            return row
    raise ResearchError(f"unknown experiment {experiment_id!r}", status_code=404)


def export_experiment(experiment_id: str, fmt: str) -> tuple[str, str, str]:
    experiment = get_experiment(experiment_id)
    if not experiment["result_available"]:
        raise ResearchError(
            f"experiment {experiment_id!r} has no completed results", status_code=409
        )
    if fmt == "json":
        return (
            json.dumps(experiment, indent=2),
            "application/json",
            f"{experiment_id}.json",
        )
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "experiment_id",
                "policy",
                "demand_condition",
                "budget_condition",
                "service_condition",
                "metric",
                "mean",
                "sd",
                "ci95_low",
                "ci95_high",
                "n",
            ]
        )
        for group in experiment["groups"]:
            for metric, values in group["metrics"].items():
                writer.writerow(
                    [
                        experiment_id,
                        group["policy"],
                        group["demand_condition"]["id"],
                        group["budget_condition"]["id"],
                        group["service_condition"]["id"],
                        metric,
                        values.get("mean"),
                        values.get("sd"),
                        values.get("ci95_low"),
                        values.get("ci95_high"),
                        values.get("n"),
                    ]
                )
        return (
            buffer.getvalue(),
            "text/csv",
            f"{experiment_id}_groups.csv",
        )
    raise ResearchError("export format must be 'csv' or 'json'", status_code=422)


# -- optimisation jobs -------------------------------------------------------


def _policy_row(label: str, evaluation) -> dict:
    metrics = evaluation.mean_metrics or {}
    return {
        "id": label,
        "objective": round(float(evaluation.objective), 3),
        "feasible": evaluation.feasible,
        "capital_expenditure": round(float(evaluation.realised.capex), 2),
        "within_budget": evaluation.realised.within_budget,
        "mean_wait_minutes": metrics.get("mean_wait_minutes"),
        "p95_wait_minutes": metrics.get("p95_wait_minutes"),
        "unresolved_at_horizon": metrics.get("unresolved_at_horizon"),
        "boarded": metrics.get("boarded"),
        "no_gate_passengers": metrics.get("no_gate_passengers"),
        "completion_rate": metrics.get("completion_rate"),
        "operating_cost_per_hour": metrics.get("operating_cost_per_hour"),
    }


def _optimisation_payload(result) -> dict:
    payload = result.to_dict()
    payload["comparison"] = [
        _policy_row("no_investment", result.no_investment),
        _policy_row("greedy_bottleneck", result.greedy_bottleneck),
        _policy_row("optimiser", result.recommended),
    ]
    plan = result.recommended.plan.to_dict()
    actions = []
    for facility_type, units in plan["construct"].items():
        actions.append(
            {"action": "construct", "facility_type": facility_type, "units": units}
        )
    for facility_type, units in plan["upgrade"].items():
        actions.append(
            {"action": "upgrade", "facility_type": facility_type, "units": units}
        )
    payload["plan_actions"] = actions
    payload["constraints"] = {
        "starting_budget_inr": result.starting_budget,
        "capital_expenditure_inr": float(result.recommended.realised.capex),
        "within_budget": result.recommended.realised.within_budget,
        "budget_is_a_hard_constraint": True,
        "facility_limits_enforced_by_engine": True,
        "upgrade_limits_enforced_by_engine": True,
        "global_optimality_claimed": False,
        "method": result.solver.get("method"),
    }
    payload["limitations"] = [
        "The solver is a beam search over engine-validated actions, not a proof of global optimality.",
        "Objectives are simulation means over the stated validation seeds.",
        "All monetary weights are synthetic modelling assumptions.",
        "A recommendation is not an action applied to any live run.",
    ]
    objectives = {row["id"]: row["objective"] for row in payload["comparison"]}
    baseline = objectives["no_investment"]
    best = objectives["optimiser"]
    payload["improvement"] = {
        "vs_no_investment_objective": round(baseline - best, 3),
        "vs_no_investment_percent": (
            round((baseline - best) / baseline * 100, 2) if baseline else None
        ),
        "vs_greedy_objective": round(objectives["greedy_bottleneck"] - best, 3),
        "claimed": False,
        "note": "Computed from the same validation seeds; see the comparison table.",
    }
    return payload


class ResearchJobStore:
    """Single-worker background jobs with persisted completed results."""

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research")
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()
        OPTIMISATION_DIR.mkdir(parents=True, exist_ok=True)

    def submit_optimisation(
        self,
        scenario_id: str,
        *,
        seed: int | None = None,
        demand_intensity: float | None = None,
        facility_units: dict[str, int] | None = None,
        budget_override: float | None = None,
        beam_width: int = 2,
        max_depth: int = 6,
        search_seed: int | None = None,
        evaluation_seeds: list[int] | None = None,
    ) -> dict:
        scenario = load_scenario(scenario_id)
        scenario = _apply_overrides(
            scenario,
            {
                "seed": seed,
                "demand_intensity": demand_intensity,
                "facility_units": facility_units,
            },
        )
        if scenario.flow is None or scenario.flights is None:
            raise ResearchError(
                "optimisation requires a scenario with flow and flight operations",
                status_code=422,
            )
        base_seed = scenario.random_seed
        config = OptimisationConfig(
            beam_width=beam_width,
            max_depth=max_depth,
            budget_override=budget_override,
            search_seeds=(search_seed,) if search_seed is not None else None,
            evaluation_seeds=tuple(evaluation_seeds) if evaluation_seeds else None,
        )
        job_id = f"opt_{uuid.uuid4().hex[:12]}"
        job = {
            "id": job_id,
            "kind": "optimisation",
            "status": "queued",
            "stage": "Queued for the optimisation worker",
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "elapsed_seconds": 0.0,
            "params": {
                "scenario_id": scenario_id,
                "seed": scenario.random_seed,
                "demand_intensity": scenario.demand_intensity,
                "budget_override": budget_override,
                "beam_width": beam_width,
                "max_depth": max_depth,
                "search_seeds": list(config.search_seeds or (base_seed,)),
                "evaluation_seeds": list(
                    config.evaluation_seeds
                    or (base_seed, base_seed + 1, base_seed + 2)
                ),
            },
            "progress": None,
            "error": None,
            "result": None,
        }
        with self._lock:
            self._jobs[job_id] = job
        self._executor.submit(self._run_optimisation, job_id, scenario, config)
        return self.get(job_id)

    def _run_optimisation(self, job_id: str, scenario: Scenario, config) -> None:
        started = time.perf_counter()
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running"
            job["stage"] = "Searching plans with the engine (progress not reported by the solver)"
            job["started_at"] = _now()
        try:
            result = run_optimiser_for_scenario(scenario, config=config)
            payload = _optimisation_payload(result)
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "completed"
                job["stage"] = "Completed"
                job["result"] = payload
        except (OptimisationError, ValueError, RuntimeError) as exc:
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "failed"
                job["stage"] = "Failed"
                job["error"] = str(exc)
        finally:
            with self._lock:
                job = self._jobs[job_id]
                job["finished_at"] = _now()
                job["elapsed_seconds"] = round(time.perf_counter() - started, 3)
                snapshot = dict(job)
            if snapshot["status"] == "completed":
                _write_json(OPTIMISATION_DIR / f"dashboard_{job_id}.json", snapshot)

    def get(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            path = OPTIMISATION_DIR / f"dashboard_{job_id}.json"
            if path.is_file():
                return _read_json(path)
            raise ResearchError(f"unknown optimisation job {job_id!r}", status_code=404)
        snapshot = dict(job)
        if snapshot["status"] in {"queued", "running"} and snapshot["started_at"]:
            started = datetime.fromisoformat(snapshot["started_at"])
            snapshot["elapsed_seconds"] = round(
                (datetime.now(timezone.utc) - started).total_seconds(), 3
            )
        return snapshot

    def list(self) -> list[dict]:
        with self._lock:
            jobs = [dict(job) for job in self._jobs.values()]
        known = {job["id"] for job in jobs}
        if OPTIMISATION_DIR.is_dir():
            for path in OPTIMISATION_DIR.glob("dashboard_opt_*.json"):
                if path.stem.replace("dashboard_", "") in known:
                    continue
                try:
                    jobs.append(_read_json(path))
                except (OSError, json.JSONDecodeError):
                    continue
        jobs.sort(key=lambda job: job.get("created_at", ""), reverse=True)
        return jobs

    def materialise(self, job_id: str) -> dict:
        job = self.get(job_id)
        if job["status"] != "completed":
            raise ResearchError(
                "only a completed optimisation can be materialised", status_code=409
            )
        result = job["result"]
        plan = Plan.from_dict(result["recommended"]["plan"])
        scenario = load_scenario(job["params"]["scenario_id"])
        catalog = FacilityCatalog.load()
        infrastructure = AirportInfrastructure.from_scenario(
            scenario, catalog=catalog
        )
        initial_state = infrastructure.state
        if job["params"].get("budget_override") is not None:
            initial_state = replace(
                initial_state,
                economy=replace(
                    initial_state.economy,
                    starting_capital=float(job["params"]["budget_override"]),
                ),
            )
        realised = realise_plan(initial_state, catalog, plan)
        if not realised.feasible or realised.state is None:
            raise ResearchError(
                f"optimisation plan is not feasible: {realised.error}", status_code=409
            )
        run_infrastructure = AirportInfrastructure(catalog=catalog, state=realised.state)
        flow_run = run_flow(
            scenario, infrastructure=run_infrastructure, catalog=catalog
        )
        flight_run = run_flights(scenario, catalog=catalog, flow_run=flow_run)
        twin = build_twin(flow_run, flight_run)
        config = _effective_config(scenario)
        final_units: dict[str, int] = {}
        for facility in realised.state.facilities:
            final_units[facility.facility_type.value] = (
                final_units.get(facility.facility_type.value, 0) + 1
            )
        run_id = f"run_opt_{job_id[4:]}"
        summary = {
            "id": run_id,
            "status": "completed",
            "label": f"Optimised plan · {scenario.name}",
            "created_at": _now(),
            "scenario_id": scenario.scenario_id,
            "scenario_name": scenario.name,
            "seed": scenario.random_seed,
            "config": {
                **config,
                "facility_units": final_units,
                "materialised_from_job": job_id,
                "optimisation_plan": plan.to_dict(),
            },
            "kpis": twin["kpis"],
            "meta": twin["meta"],
            "assumptions": twin["assumptions"],
        }
        twin_payload = {
            "run": summary,
            "kpis": twin["kpis"],
            "meta": twin["meta"],
            "layout": twin["layout"],
            "series": twin["series"],
            "agents": twin["agents"],
            "aircraft": twin["aircraft"],
            "channels": twin["channels"],
            "facility_metrics": twin["facility_metrics"],
            "events": twin["events"],
            "assumptions": twin["assumptions"],
            "presentation": {
                "engine_is_source_of_truth": True,
                "positions_are_derived": True,
                "aggregation_supported": True,
                "replay_only": True,
                "notes": [
                    "This run applies the optimiser's recommended plan through the engine.",
                    "The plan is a recommendation, not a proven global optimum.",
                ],
            },
        }
        _write_json(RUN_DIR / f"{run_id}.json", summary)
        _write_json(RUN_DIR / f"{run_id}.twin.json", twin_payload)
        return summary


jobs = ResearchJobStore()
