"""Validated, versioned experiment configurations.

An experiment is a controlled grid of demand conditions, budgets, service-time
variability conditions, policies and independent seeds. All values are synthetic.
The configuration is hashed so a resumed run can detect that it is no longer the
same experiment.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("no_investment", "greedy_bottleneck", "optimiser")
ID_PATTERN = re.compile(r"^[a-z0-9_]+$")

TOP_LEVEL_KEYS = {
    "experiment_id",
    "version",
    "description",
    "base_scenario",
    "demand_conditions",
    "budget_conditions",
    "service_conditions",
    "policies",
    "seeds",
    "optimiser",
    "objective",
}
OPTIMISER_KEYS = {"beam_width", "max_depth", "search_seeds"}
OBJECTIVE_KEYS = {
    "waiting_time_value_inr_per_minute",
    "unresolved_penalty_inr",
    "no_gate_penalty_inr",
    "capital_charge_rate",
}


class ExperimentConfigError(ValueError):
    """Raised when an experiment configuration is invalid."""


def _finite_positive(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExperimentConfigError(f"{name} must be numeric")
    amount = float(value)
    if not math.isfinite(amount) or amount <= 0:
        raise ExperimentConfigError(f"{name} must be finite and positive")
    return amount


def _slug(value: object, name: str) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ExperimentConfigError(
            f"{name} must contain only lowercase letters, digits and underscores"
        )
    return value


@dataclass(frozen=True, slots=True)
class DemandCondition:
    id: str
    demand_intensity: float
    label: str

    def __post_init__(self):
        _slug(self.id, "demand condition id")
        _finite_positive(self.demand_intensity, f"demand {self.id} intensity")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ExperimentConfigError("demand condition label must be non-empty")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "demand_intensity": float(self.demand_intensity),
            "label": self.label,
        }


@dataclass(frozen=True, slots=True)
class BudgetCondition:
    id: str
    amount: float

    def __post_init__(self):
        _slug(self.id, "budget condition id")
        _finite_positive(self.amount, f"budget {self.id} amount")

    def to_dict(self) -> dict:
        return {"id": self.id, "amount": float(self.amount)}


@dataclass(frozen=True, slots=True)
class ServiceCondition:
    id: str
    check_in_cv: float
    security_cv: float
    label: str

    def __post_init__(self):
        _slug(self.id, "service condition id")
        for name in ("check_in_cv", "security_cv"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ExperimentConfigError(f"service {self.id} {name} must be numeric")
            if not math.isfinite(value) or not 0 < value <= 5:
                raise ExperimentConfigError(
                    f"service {self.id} {name} must be in (0, 5] for lognormal service"
                )
        if not isinstance(self.label, str) or not self.label.strip():
            raise ExperimentConfigError("service condition label must be non-empty")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "check_in_cv": float(self.check_in_cv),
            "security_cv": float(self.security_cv),
            "label": self.label,
        }


@dataclass(frozen=True, slots=True)
class ExperimentConfig:
    experiment_id: str
    version: int
    description: str
    base_scenario: str
    demand_conditions: tuple[DemandCondition, ...]
    budget_conditions: tuple[BudgetCondition, ...]
    service_conditions: tuple[ServiceCondition, ...]
    policies: tuple[str, ...]
    seeds: tuple[int, ...]
    optimiser: dict
    objective: dict

    def __post_init__(self):
        _slug(self.experiment_id, "experiment_id")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ExperimentConfigError("version must be a positive integer")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ExperimentConfigError("description must be non-empty")
        if not isinstance(self.base_scenario, str) or not self.base_scenario:
            raise ExperimentConfigError("base_scenario must be a non-empty path")
        if not self.demand_conditions:
            raise ExperimentConfigError("at least one demand condition is required")
        if not self.budget_conditions:
            raise ExperimentConfigError("at least one budget condition is required")
        if not self.service_conditions:
            raise ExperimentConfigError("at least one service condition is required")
        for label, conditions in (
            ("demand", self.demand_conditions),
            ("budget", self.budget_conditions),
            ("service", self.service_conditions),
        ):
            ids = [condition.id for condition in conditions]
            if len(ids) != len(set(ids)):
                raise ExperimentConfigError(f"duplicate {label} condition ids")
        if not self.policies:
            raise ExperimentConfigError("at least one policy is required")
        unknown = set(self.policies) - set(POLICIES)
        if unknown:
            raise ExperimentConfigError(f"unknown policies: {sorted(unknown)}")
        if len(self.policies) != len(set(self.policies)):
            raise ExperimentConfigError("duplicate policies")
        if len(self.seeds) < 2:
            raise ExperimentConfigError(
                "at least two independent seeds are required to report variability"
            )
        for seed in self.seeds:
            if isinstance(seed, bool) or not isinstance(seed, int):
                raise ExperimentConfigError("seeds must be integers")
            if not 0 <= seed < 2**32:
                raise ExperimentConfigError("seeds must be in [0, 2**32)")
        if len(self.seeds) != len(set(self.seeds)):
            raise ExperimentConfigError("duplicate seeds")

        unknown_optimiser = set(self.optimiser) - OPTIMISER_KEYS
        if unknown_optimiser:
            raise ExperimentConfigError(
                f"unknown optimiser keys: {sorted(unknown_optimiser)}"
            )
        beam_width = self.optimiser.get("beam_width", 2)
        max_depth = self.optimiser.get("max_depth", 6)
        if isinstance(beam_width, bool) or not isinstance(beam_width, int) or beam_width < 1:
            raise ExperimentConfigError("optimiser.beam_width must be a positive integer")
        if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 0:
            raise ExperimentConfigError("optimiser.max_depth must be a non-negative integer")
        search_seeds = self.optimiser.get("search_seeds")
        if not isinstance(search_seeds, (list, tuple)) or not search_seeds:
            raise ExperimentConfigError(
                "optimiser.search_seeds is required: plan generation and plan "
                "selection must not use the evaluation seeds"
            )
        for seed in search_seeds:
            if isinstance(seed, bool) or not isinstance(seed, int):
                raise ExperimentConfigError("optimiser.search_seeds must be integers")
            if not 0 <= seed < 2**32:
                raise ExperimentConfigError(
                    "optimiser.search_seeds must be in [0, 2**32)"
                )
        overlap = set(int(seed) for seed in search_seeds) & set(self.seeds)
        if overlap:
            raise ExperimentConfigError(
                "optimiser.search_seeds must be disjoint from evaluation seeds; "
                f"overlapping seeds: {sorted(overlap)}"
            )

        unknown_objective = set(self.objective) - OBJECTIVE_KEYS
        if unknown_objective:
            raise ExperimentConfigError(
                f"unknown objective keys: {sorted(unknown_objective)}"
            )
        for key, value in self.objective.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ExperimentConfigError(f"objective.{key} must be numeric")
            if not math.isfinite(value) or value < 0:
                raise ExperimentConfigError(f"objective.{key} must be finite and non-negative")

    @property
    def planning_seeds(self) -> tuple[int, ...]:
        """Seeds used to generate and select plans (never evaluation seeds)."""
        return tuple(int(seed) for seed in self.optimiser["search_seeds"])

    @property
    def scenario_path(self) -> Path:
        path = Path(self.base_scenario)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def config_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def condition_combinations(self) -> list[tuple[DemandCondition, BudgetCondition, ServiceCondition]]:
        return [
            (demand, budget, service)
            for demand in self.demand_conditions
            for budget in self.budget_conditions
            for service in self.service_conditions
        ]

    def expected_run_keys(self) -> list[str]:
        keys = []
        for demand, budget, service in self.condition_combinations():
            for policy in self.policies:
                for seed in self.seeds:
                    keys.append(
                        run_key(self.experiment_id, demand.id, budget.id, service.id, policy, seed)
                    )
        return keys

    def to_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "version": self.version,
            "description": self.description,
            "base_scenario": self.base_scenario,
            "demand_conditions": [item.to_dict() for item in self.demand_conditions],
            "budget_conditions": [item.to_dict() for item in self.budget_conditions],
            "service_conditions": [item.to_dict() for item in self.service_conditions],
            "policies": list(self.policies),
            "seeds": list(self.seeds),
            "optimiser": dict(self.optimiser),
            "objective": dict(self.objective),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ExperimentConfig":
        if not isinstance(data, dict):
            raise ExperimentConfigError("experiment config must be an object")
        unknown = set(data) - TOP_LEVEL_KEYS
        if unknown:
            raise ExperimentConfigError(f"unknown config keys: {sorted(unknown)}")
        missing = TOP_LEVEL_KEYS - set(data)
        if missing:
            raise ExperimentConfigError(f"missing config keys: {sorted(missing)}")

        try:
            demands = tuple(DemandCondition(**row) for row in data["demand_conditions"])
            budgets = tuple(BudgetCondition(**row) for row in data["budget_conditions"])
            services = tuple(ServiceCondition(**row) for row in data["service_conditions"])
        except TypeError as exc:
            raise ExperimentConfigError(f"invalid condition: {exc}") from exc
        return cls(
            experiment_id=data["experiment_id"],
            version=data["version"],
            description=data["description"],
            base_scenario=data["base_scenario"],
            demand_conditions=demands,
            budget_conditions=budgets,
            service_conditions=services,
            policies=tuple(data["policies"]),
            seeds=tuple(data["seeds"]),
            optimiser=dict(data["optimiser"]),
            objective=dict(data["objective"]),
        )

    @classmethod
    def load(cls, path: str | Path) -> "ExperimentConfig":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ExperimentConfigError(f"experiment config not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise ExperimentConfigError(f"invalid JSON in {path}: {exc}") from exc
        return cls.from_dict(data)


def run_key(
    experiment_id: str,
    demand_id: str,
    budget_id: str,
    service_id: str,
    policy: str,
    seed: int,
) -> str:
    return f"{experiment_id}|{demand_id}|{budget_id}|{service_id}|{policy}|{seed}"
