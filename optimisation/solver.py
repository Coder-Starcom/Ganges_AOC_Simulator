"""Simulation-evaluated search for a budget-constrained infrastructure plan.

Method: beam search over sequential, engine-validated single actions. Each beam
state is a ``Plan``; expanding it tries one more construction of every facility
type and one more upgrade of every upgradeable type. Every expanded plan is
realised through the M3 engine and evaluated with the real M4/M5 runners on the
configured search seed(s). The best plans are re-evaluated on a separate set of
validation seeds before one is recommended.

This is a heuristic, not a proof of global optimality. The plan space is
combinatorial and each evaluation costs a full simulation, so exhaustive search
is only practical on tiny instances. The test suite verifies the search against
exhaustive enumeration on such an instance, and all reported objectives are
recomputable from the saved metrics.

Baselines:

``no_investment``
    The empty plan (current facilities and budget).
``greedy_bottleneck``
    Repeatedly add one unit of the facility indicated by the measured
    bottleneck, in this priority order: unallocated flights -> gate; passengers
    blocked by waiting-area capacity -> waiting area; highest mean check-in or
    security wait >= 0.5 minutes -> that facility; otherwise unresolved
    processing -> check-in counter. If construction is infeasible it tries an
    upgrade of the same type. Ranked metrics are not compared during the greedy
    run; it is a deterministic rule, not a second optimiser.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.state import InfrastructureState
from simulation.scenario import Scenario

from optimisation.evaluation import (
    ObjectiveConfig,
    PlanEvaluation,
    evaluate_plan,
)
from optimisation.plans import FACILITY_ORDER, Plan, realise_plan

INF = math.inf


class OptimisationError(ValueError):
    """Raised when the optimisation request itself is invalid."""


@dataclass(frozen=True, slots=True)
class OptimisationConfig:
    """Search and evaluation settings."""

    beam_width: int = 2
    max_depth: int = 6
    objective: ObjectiveConfig = ObjectiveConfig()
    search_seeds: tuple[int, ...] | None = None
    evaluation_seeds: tuple[int, ...] | None = None
    max_greedy_steps: int = 12
    budget_override: float | None = None

    def __post_init__(self):
        if isinstance(self.beam_width, bool) or self.beam_width < 1:
            raise OptimisationError("beam_width must be a positive integer")
        if isinstance(self.max_depth, bool) or self.max_depth < 0:
            raise OptimisationError("max_depth must be a non-negative integer")
        if isinstance(self.max_greedy_steps, bool) or self.max_greedy_steps < 0:
            raise OptimisationError("max_greedy_steps must be a non-negative integer")
        for label, seeds in (
            ("search_seeds", self.search_seeds),
            ("evaluation_seeds", self.evaluation_seeds),
        ):
            if seeds is not None:
                if not seeds:
                    raise OptimisationError(f"{label} must not be empty")
                for seed in seeds:
                    if isinstance(seed, bool) or not isinstance(seed, int):
                        raise OptimisationError(f"{label} must contain integers")
                    if not 0 <= seed < 2**32:
                        raise OptimisationError(f"{label} seeds must be in [0, 2**32)")
        if self.budget_override is not None:
            if (
                isinstance(self.budget_override, bool)
                or not isinstance(self.budget_override, (int, float))
                or not math.isfinite(self.budget_override)
                or self.budget_override < 0
            ):
                raise OptimisationError("budget_override must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class OptimisationResult:
    scenario_id: str
    initial_state: dict
    starting_budget: float
    search_seeds: tuple[int, ...]
    evaluation_seeds: tuple[int, ...]
    objective_config: dict
    recommended: PlanEvaluation
    no_investment: PlanEvaluation
    greedy_bottleneck: PlanEvaluation
    solver: dict

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "initial_infrastructure": self.initial_state,
            "starting_budget": float(self.starting_budget),
            "search_seeds": list(self.search_seeds),
            "evaluation_seeds": list(self.evaluation_seeds),
            "objective_config": self.objective_config,
            "solver": self.solver,
            "recommended": self.recommended.to_dict(),
            "baselines": {
                "no_investment": self.no_investment.to_dict(),
                "greedy_bottleneck": self.greedy_bottleneck.to_dict(),
            },
        }


@dataclass(frozen=True, slots=True)
class _Problem:
    scenario: Scenario
    catalog: FacilityCatalog
    network: AirportNetwork
    initial_state: InfrastructureState
    seeds: tuple[int, ...]


def build_problem_from_scenario(
    scenario: Scenario,
    *,
    catalog: FacilityCatalog | None = None,
    network: AirportNetwork | None = None,
    budget_override: float | None = None,
) -> _Problem:
    """Build an optimisation problem from an in-memory scenario variant."""
    if scenario.flow is None or scenario.flights is None:
        raise OptimisationError(
            f"scenario {scenario.scenario_id!r} must define both flow and flights"
        )
    catalog = catalog or FacilityCatalog.load()
    network = network or AirportNetwork.load()
    infrastructure = AirportInfrastructure.from_scenario(
        scenario, catalog=catalog, network=network
    )
    state = infrastructure.state
    if budget_override is not None:
        if (
            isinstance(budget_override, bool)
            or not isinstance(budget_override, (int, float))
            or not math.isfinite(budget_override)
            or budget_override < state.economy.capital_spent
        ):
            raise OptimisationError(
                "budget_override must be finite and at least the capital already spent"
            )
        state = replace(
            state,
            economy=replace(
                state.economy, starting_capital=float(budget_override)
            ),
        )
    return _Problem(
        scenario=scenario,
        catalog=catalog,
        network=network,
        initial_state=state,
        seeds=(scenario.random_seed,),
    )


def build_problem(
    scenario_path: str | Path,
    *,
    catalog: FacilityCatalog | None = None,
    network: AirportNetwork | None = None,
    budget_override: float | None = None,
) -> _Problem:
    return build_problem_from_scenario(
        Scenario.load(Path(scenario_path)),
        catalog=catalog,
        network=network,
        budget_override=budget_override,
    )


def _sort_key(evaluation: PlanEvaluation) -> tuple:
    return (
        evaluation.objective,
        evaluation.realised.capex,
        evaluation.plan.key,
    )


def _moves(plan: Plan) -> tuple[Plan, ...]:
    moves = []
    for facility_type in FACILITY_ORDER:
        moves.append(plan.with_construct(facility_type))
        moves.append(plan.with_upgrade(facility_type))
    return tuple(moves)


def _bottleneck_from_metrics(row: dict) -> FacilityType | None:
    if row["unallocated_flights"] > 0:
        return FacilityType.GATE
    if row.get("blocked_at_horizon", 0) > 0:
        return FacilityType.WAITING_AREA
    check_in = row["wait_by_stage"]["check_in"]["mean"]
    security = row["wait_by_stage"]["security"]["mean"]
    check_in = float(check_in) if check_in is not None else 0.0
    security = float(security) if security is not None else 0.0
    if max(check_in, security) >= 0.5:
        return (
            FacilityType.CHECK_IN_COUNTER
            if check_in >= security
            else FacilityType.SECURITY_LANE
        )
    if row["unresolved_at_horizon"] > 0:
        return FacilityType.CHECK_IN_COUNTER
    return None


def greedy_bottleneck_plan(
    problem: _Problem,
    config: OptimisationConfig,
    search_seeds: tuple[int, ...],
) -> tuple[Plan, list[dict]]:
    """Deterministic bottleneck rule baseline; returns a plan and decision trace."""
    current = Plan.empty()
    trace: list[dict] = []
    for step in range(config.max_greedy_steps):
        evaluation = evaluate_plan(
            current,
            problem.scenario,
            problem.initial_state,
            problem.catalog,
            search_seeds,
            config.objective,
            problem.network,
        )
        if not evaluation.feasible:
            break
        facility_type = _bottleneck_from_metrics(evaluation.metrics_by_seed[0])
        if facility_type is None:
            trace.append({"step": step, "action": "stop", "reason": "no bottleneck"})
            break
        chosen = None
        for candidate in (
            current.with_construct(facility_type),
            current.with_upgrade(facility_type),
        ):
            if realise_plan(problem.initial_state, problem.catalog, candidate).feasible:
                chosen = candidate
                break
        if chosen is None:
            trace.append(
                {
                    "step": step,
                    "action": "stop",
                    "reason": f"no affordable {facility_type.value} action",
                }
            )
            break
        action = "construct" if chosen.total_units > current.total_units else "upgrade"
        trace.append(
            {
                "step": step,
                "action": action,
                "facility_type": facility_type.value,
            }
        )
        current = chosen
    return current, trace


def _recommend(
    problem: _Problem,
    config: OptimisationConfig,
    search_seeds: tuple[int, ...],
    evaluation_seeds: tuple[int, ...],
) -> tuple[PlanEvaluation, set[Plan], int]:
    cache: dict[tuple, PlanEvaluation] = {}

    def evaluate_search(plan: Plan) -> PlanEvaluation:
        if plan.key not in cache:
            cache[plan.key] = evaluate_plan(
                plan,
                problem.scenario,
                problem.initial_state,
                problem.catalog,
                search_seeds,
                config.objective,
                problem.network,
            )
        return cache[plan.key]

    empty = evaluate_search(Plan.empty())
    best = empty
    beam = [empty]
    finalists: set[Plan] = {best.plan}

    for _depth in range(config.max_depth):
        expanded: dict[tuple, PlanEvaluation] = {}
        for current in beam:
            for move in _moves(current.plan):
                evaluation = evaluate_search(move)
                if not evaluation.feasible:
                    continue
                expanded[move.key] = evaluation
        if not expanded:
            break
        ordered = sorted(expanded.values(), key=_sort_key)
        depth_best = ordered[0]
        if _sort_key(depth_best) < _sort_key(best):
            best = depth_best
        finalists.add(depth_best.plan)
        finalists.add(best.plan)
        beam = ordered[: config.beam_width]

    validated = []
    for plan in finalists:
        validated.append(
            evaluate_plan(
                plan,
                problem.scenario,
                problem.initial_state,
                problem.catalog,
                evaluation_seeds,
                config.objective,
                problem.network,
            )
        )
    feasible = [evaluation for evaluation in validated if evaluation.feasible]
    if not feasible:
        raise OptimisationError("no feasible plan could be evaluated")
    recommended = min(feasible, key=_sort_key)
    return recommended, finalists, len(cache) + len(validated)


def run_optimiser(
    scenario_path: str | Path,
    *,
    config: OptimisationConfig | None = None,
    catalog: FacilityCatalog | None = None,
    network: AirportNetwork | None = None,
) -> OptimisationResult:
    """Run the optimiser and both baselines without touching active game state."""
    return run_optimiser_for_scenario(
        Scenario.load(Path(scenario_path)),
        config=config,
        catalog=catalog,
        network=network,
    )


def run_optimiser_for_scenario(
    scenario: Scenario,
    *,
    config: OptimisationConfig | None = None,
    catalog: FacilityCatalog | None = None,
    network: AirportNetwork | None = None,
) -> OptimisationResult:
    """Optimise a scenario object (including experiment-specific overrides)."""
    config = config or OptimisationConfig()
    started = time.perf_counter()
    problem = build_problem_from_scenario(
        scenario,
        catalog=catalog,
        network=network,
        budget_override=config.budget_override,
    )
    search_seeds = config.search_seeds or problem.seeds
    evaluation_seeds = config.evaluation_seeds or (
        problem.seeds[0],
        problem.seeds[0] + 1,
        problem.seeds[0] + 2,
    )

    # The base scenario may carry its own seed; search/evaluation seeds override
    # the demand realisation only, never the scenario infrastructure.
    search_seed_tuple = tuple(int(seed) for seed in search_seeds)
    evaluation_seed_tuple = tuple(int(seed) for seed in evaluation_seeds)

    recommended, finalists, evaluated_plans = _recommend(
        problem, config, search_seed_tuple, evaluation_seed_tuple
    )

    greedy_plan, greedy_trace = greedy_bottleneck_plan(
        problem, config, search_seed_tuple
    )
    baseline_kwargs = dict(
        scenario=problem.scenario,
        initial_state=problem.initial_state,
        catalog=problem.catalog,
        seeds=evaluation_seed_tuple,
        objective_config=config.objective,
        network=problem.network,
    )
    no_investment = evaluate_plan(Plan.empty(), **baseline_kwargs)
    greedy_evaluation = evaluate_plan(greedy_plan, **baseline_kwargs)

    runtime = time.perf_counter() - started
    solver = {
        "method": "beam search over engine-validated construction/upgrade actions",
        "beam_width": config.beam_width,
        "max_depth": config.max_depth,
        "evaluated_plans": evaluated_plans,
        "finalist_plans": sorted(plan.key for plan in finalists),
        "runtime_seconds": round(runtime, 3),
        "global_optimality_claimed": False,
        "greedy_trace": greedy_trace,
    }
    return OptimisationResult(
        scenario_id=problem.scenario.scenario_id,
        initial_state=problem.initial_state.to_dict(),
        starting_budget=float(problem.initial_state.economy.available_budget),
        search_seeds=search_seed_tuple,
        evaluation_seeds=evaluation_seed_tuple,
        objective_config=config.objective.to_dict(),
        recommended=recommended,
        no_investment=no_investment,
        greedy_bottleneck=greedy_evaluation,
        solver=solver,
    )
