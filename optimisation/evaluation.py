"""Evaluate infrastructure plans with the real M4/M5 simulation.

Every candidate is evaluated by calling ``run_flow`` and ``run_flights``. There
is no analytic waiting-time surrogate, so a reported objective is always a
simulation result.

Objective (all monetary values in INR)::

    J = waiting_time_cost
      + operating_cost_over_horizon
      + capital_charge
      + unresolved_passenger_penalty
      + no_gate_passenger_penalty

    waiting_time_cost = total_waiting_minutes * waiting_time_value_inr_per_minute
    operating_cost_over_horizon = operating_cost_per_hour * duration_hours
    capital_charge = capex * capital_charge_rate
    unresolved_passenger_penalty = unresolved_at_horizon * unresolved_penalty_inr
    no_gate_passenger_penalty = passengers_with_no_gate * no_gate_penalty_inr

``total_waiting_minutes`` is the sum of recorded check-in, security and
blocked-upstream waits (mean wait multiplied by the number of passengers with a
recorded wait at that stage). Service time is excluded.

The capital budget is a *constraint*: a plan whose capex exceeds the available
budget is infeasible. ``capital_charge_rate`` is a synthetic short-run charge that
prevents the optimiser from buying capacity whose waiting benefit is negligible;
it is not an interest rate from any real airport. Every weight below is a
modelling assumption, stated as such in the documentation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from simulation.airport.network import AirportNetwork
from simulation.flights.runner import FlightRun, run_flights
from simulation.infrastructure.facilities import FacilityCatalog
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.state import InfrastructureState
from simulation.operations.runner import run_flow
from simulation.scenario import Scenario

from optimisation.plans import Plan, RealisedPlan, realise_plan

WAIT_STAGES = ("check_in", "security", "blocked_upstream")


@dataclass(frozen=True, slots=True)
class ObjectiveConfig:
    """Synthetic valuation assumptions for the optimisation objective."""

    waiting_time_value_inr_per_minute: float = 25.0
    unresolved_penalty_inr: float = 1000.0
    no_gate_penalty_inr: float = 5000.0
    capital_charge_rate: float = 0.02

    def __post_init__(self):
        for name in (
            "waiting_time_value_inr_per_minute",
            "unresolved_penalty_inr",
            "no_gate_penalty_inr",
            "capital_charge_rate",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be numeric")
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")

    def to_dict(self) -> dict:
        return {
            "waiting_time_value_inr_per_minute": float(
                self.waiting_time_value_inr_per_minute
            ),
            "unresolved_penalty_inr": float(self.unresolved_penalty_inr),
            "no_gate_penalty_inr": float(self.no_gate_penalty_inr),
            "capital_charge_rate": float(self.capital_charge_rate),
        }


def _stage_wait(flow_summary: dict, stage: str) -> tuple[float, int, float | None]:
    row = flow_summary["waiting_times_minutes"][stage]
    count = int(row.get("count") or 0)
    mean = row.get("mean")
    total = float(mean) * count if mean is not None and count else 0.0
    return total, count, row.get("p95")


def extract_metrics(
    run: FlightRun,
    realised: RealisedPlan,
    scenario: Scenario,
    objective_config: ObjectiveConfig,
) -> dict:
    """Turn one engine run plus plan cost into a flat, recomputable metric row."""
    flow = run.flow_run.summary
    flight = run.summary

    total_wait_minutes = 0.0
    waiting_passengers = 0
    # Reported p95 is the maximum per-stage p95, not a pooled-distribution p95.
    p95_values: list[float] = []
    stage_breakdown = {}
    for stage in WAIT_STAGES:
        total, count, p95 = _stage_wait(flow, stage)
        total_wait_minutes += total
        waiting_passengers += count
        if p95 is not None:
            p95_values.append(float(p95))
        stage_breakdown[stage] = {
            "count": count,
            "mean": flow["waiting_times_minutes"][stage].get("mean"),
            "p95": p95,
            "total_minutes": round(total, 6),
        }

    outcomes = flight["passengers"]["outcomes"]
    unresolved = int(flight["passengers"]["unresolved_at_horizon"])
    no_gate = int(outcomes["no_gate"])
    admitted = int(flight["passengers"]["admitted_to_processing"])
    completed = int(flight["passengers"]["completed_processing_at_horizon"])
    boarded = int(flight["flights"]["boarded"])

    capex = float(realised.capex)
    operating_cost = float(realised.operating_cost_per_hour) * float(
        scenario.simulation.duration_hours
    )
    waiting_cost = total_wait_minutes * objective_config.waiting_time_value_inr_per_minute
    capital_charge = capex * objective_config.capital_charge_rate
    unresolved_cost = unresolved * objective_config.unresolved_penalty_inr
    no_gate_cost = no_gate * objective_config.no_gate_penalty_inr
    objective = waiting_cost + operating_cost + capital_charge + unresolved_cost + no_gate_cost

    return {
        "seed": int(run.seed),
        "objective": round(objective, 6),
        "waiting_time_cost": round(waiting_cost, 6),
        "operating_cost_over_horizon": round(operating_cost, 6),
        "capital_charge": round(capital_charge, 6),
        "unresolved_passenger_penalty": round(unresolved_cost, 6),
        "no_gate_passenger_penalty": round(no_gate_cost, 6),
        "total_waiting_minutes": round(total_wait_minutes, 6),
        "waiting_passengers": waiting_passengers,
        "mean_wait_minutes": (
            round(total_wait_minutes / waiting_passengers, 6) if waiting_passengers else None
        ),
        "p95_wait_minutes": round(max(p95_values), 6) if p95_values else None,
        "wait_by_stage": stage_breakdown,
        "admitted_to_processing": admitted,
        "completed_processing": completed,
        "completion_rate": round(completed / admitted, 6) if admitted else None,
        "unresolved_at_horizon": unresolved,
        "boarded": boarded,
        "no_gate_passengers": no_gate,
        "no_seat_passengers": int(outcomes["no_seat"]),
        "unallocated_flights": len(flight["gates"]["unallocated_flights"]),
        "blocked_at_horizon": int(flow["waiting_area"]["blocked_at_horizon"]),
        "capital_expenditure": round(capex, 6),
        "operating_cost_per_hour": round(float(realised.operating_cost_per_hour), 6),
        "available_budget_after": round(float(realised.available_budget_after), 6),
        "starting_budget": round(float(realised.starting_budget), 6),
        "gate_utilisation": flight["gates"]["utilisation"],
        "flow_fingerprint": flow["flow_fingerprint"],
        "boarding_fingerprint": flight["boarding_fingerprint"],
    }


@dataclass(frozen=True, slots=True)
class PlanEvaluation:
    """A plan, its engine realisation and its metrics over one or more seeds."""

    plan: Plan
    realised: RealisedPlan
    metrics_by_seed: tuple[dict, ...]
    objective: float
    feasible: bool

    @property
    def mean_metrics(self) -> dict | None:
        if not self.metrics_by_seed:
            return None
        keys = [
            "total_waiting_minutes",
            "waiting_passengers",
            "mean_wait_minutes",
            "p95_wait_minutes",
            "admitted_to_processing",
            "completed_processing",
            "completion_rate",
            "unresolved_at_horizon",
            "boarded",
            "no_gate_passengers",
            "no_seat_passengers",
            "unallocated_flights",
            "blocked_at_horizon",
            "capital_expenditure",
            "operating_cost_per_hour",
            "available_budget_after",
            "gate_utilisation",
        ]
        result = {}
        for key in keys:
            values = [row[key] for row in self.metrics_by_seed if row.get(key) is not None]
            result[key] = round(sum(values) / len(values), 6) if values else None
        result["waiting_time_cost"] = round(
            sum(row["waiting_time_cost"] for row in self.metrics_by_seed)
            / len(self.metrics_by_seed),
            6,
        )
        result["operating_cost_over_horizon"] = round(
            sum(row["operating_cost_over_horizon"] for row in self.metrics_by_seed)
            / len(self.metrics_by_seed),
            6,
        )
        result["capital_charge"] = round(
            sum(row["capital_charge"] for row in self.metrics_by_seed)
            / len(self.metrics_by_seed),
            6,
        )
        result["unresolved_passenger_penalty"] = round(
            sum(row["unresolved_passenger_penalty"] for row in self.metrics_by_seed)
            / len(self.metrics_by_seed),
            6,
        )
        result["no_gate_passenger_penalty"] = round(
            sum(row["no_gate_passenger_penalty"] for row in self.metrics_by_seed)
            / len(self.metrics_by_seed),
            6,
        )
        return result

    @property
    def objective_spread(self) -> dict | None:
        if len(self.metrics_by_seed) < 2:
            return None
        values = [row["objective"] for row in self.metrics_by_seed]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
        return {
            "min": round(min(values), 6),
            "max": round(max(values), 6),
            "mean": round(mean, 6),
            "std_dev": round(math.sqrt(variance), 6),
            "count": len(values),
        }

    def to_dict(self) -> dict:
        return {
            "plan": self.plan.to_dict(),
            "realised": self.realised.to_dict(),
            "objective": round(self.objective, 6),
            "feasible": self.feasible,
            "metrics_by_seed": [dict(row) for row in self.metrics_by_seed],
            "mean_metrics": self.mean_metrics,
            "objective_spread": self.objective_spread,
        }


def evaluate_plan(
    plan: Plan,
    scenario: Scenario,
    initial_state: InfrastructureState,
    catalog: FacilityCatalog,
    seeds: Iterable[int],
    objective_config: ObjectiveConfig | None = None,
    network: AirportNetwork | None = None,
) -> PlanEvaluation:
    """Evaluate one plan on every supplied demand seed.

    The caller's ``initial_state`` is never modified. Each seed gets a fresh
    ``AirportInfrastructure`` wrapper around the realised immutable state.
    """
    seeds = tuple(int(seed) for seed in seeds)
    if not seeds:
        raise ValueError("at least one evaluation seed is required")
    objective_config = objective_config or ObjectiveConfig()

    realised = realise_plan(initial_state, catalog, plan)
    if not realised.feasible or realised.state is None:
        return PlanEvaluation(
            plan=plan,
            realised=realised,
            metrics_by_seed=(),
            objective=math.inf,
            feasible=False,
        )

    network = network or AirportNetwork.load()
    rows = []
    for seed in seeds:
        infrastructure = AirportInfrastructure(catalog=catalog, state=realised.state)
        flow_run = run_flow(
            scenario,
            network=network,
            seed_override=seed,
            infrastructure=infrastructure,
            catalog=catalog,
        )
        flight_run = run_flights(
            scenario,
            network=network,
            seed_override=seed,
            catalog=catalog,
            flow_run=flow_run,
        )
        rows.append(
            extract_metrics(flight_run, realised, scenario, objective_config)
        )

    objective = sum(row["objective"] for row in rows) / len(rows)
    return PlanEvaluation(
        plan=plan,
        realised=realised,
        metrics_by_seed=tuple(rows),
        objective=objective,
        feasible=True,
    )
