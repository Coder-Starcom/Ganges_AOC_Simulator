"""Infrastructure plans and their canonical, engine-validated realisation.

A plan is a compact statement of investment intent:

* ``constructs[facility_type]`` — how many *additional* units to build.
* ``upgrades[facility_type]`` — how many upgrade actions to apply to distinct
  units of that type.

The plan is not trusted. ``realise_plan`` replays it through the same M3
construction/upgrade transaction used by the game, so facility limits,
prerequisites, per-unit capacity ceilings and the capital budget are enforced by
the engine rather than duplicated here. Construction happens first, then
upgrades are applied to the lowest-numbered eligible facility of each type.
That canonical order makes a plan deterministic.

Upgrading the lowest eligible unit is sufficient for this model because every
unit of a type starts with the same catalogue capacity; the engine's upgrades
change only that unit's capacity. The optimiser therefore never needs to search
over arbitrary unit identities, while every returned action is still a real
M3 action on a real facility ID.
"""

from __future__ import annotations

from dataclasses import dataclass

from simulation.infrastructure.facilities import (
    FacilityCatalog,
    FacilityType,
    InfrastructureError,
)
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.infrastructure.state import InfrastructureState

FACILITY_ORDER: tuple[FacilityType, ...] = tuple(FacilityType)
FACILITY_INDEX = {facility_type: index for index, facility_type in enumerate(FACILITY_ORDER)}


@dataclass(frozen=True, slots=True)
class Plan:
    """Immutable counts of construction and upgrade actions by facility type."""

    constructs: tuple[int, int, int, int] = (0, 0, 0, 0)
    upgrades: tuple[int, int, int, int] = (0, 0, 0, 0)

    def __post_init__(self):
        for label, values in (("constructs", self.constructs), ("upgrades", self.upgrades)):
            if len(values) != len(FACILITY_ORDER):
                raise ValueError(f"{label} must have {len(FACILITY_ORDER)} entries")
            for value in values:
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"{label} counts must be non-negative integers")

    @classmethod
    def empty(cls) -> "Plan":
        return cls()

    def construct_count(self, facility_type: FacilityType) -> int:
        return self.constructs[FACILITY_INDEX[facility_type]]

    def upgrade_count(self, facility_type: FacilityType) -> int:
        return self.upgrades[FACILITY_INDEX[facility_type]]

    @property
    def total_actions(self) -> int:
        return sum(self.constructs) + sum(self.upgrades)

    @property
    def total_units(self) -> int:
        return sum(self.constructs)

    @property
    def total_upgrades(self) -> int:
        return sum(self.upgrades)

    def with_construct(self, facility_type: FacilityType, units: int = 1) -> "Plan":
        if units <= 0:
            raise ValueError("units must be positive")
        index = FACILITY_INDEX[facility_type]
        values = list(self.constructs)
        values[index] += units
        return Plan(tuple(values), self.upgrades)

    def with_upgrade(self, facility_type: FacilityType, count: int = 1) -> "Plan":
        if count <= 0:
            raise ValueError("count must be positive")
        index = FACILITY_INDEX[facility_type]
        values = list(self.upgrades)
        values[index] += count
        return Plan(self.constructs, tuple(values))

    @property
    def key(self) -> tuple:
        return self.constructs + self.upgrades

    def to_dict(self) -> dict:
        return {
            "construct": {
                facility_type.value: self.construct_count(facility_type)
                for facility_type in FACILITY_ORDER
                if self.construct_count(facility_type)
            },
            "upgrade": {
                facility_type.value: self.upgrade_count(facility_type)
                for facility_type in FACILITY_ORDER
                if self.upgrade_count(facility_type)
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Plan":
        if not isinstance(data, dict):
            raise ValueError("plan must be an object")
        unknown = set(data) - {"construct", "upgrade"}
        if unknown:
            raise ValueError(f"unknown plan keys: {sorted(unknown)}")
        constructs = [0] * len(FACILITY_ORDER)
        upgrades = [0] * len(FACILITY_ORDER)
        for field_name, target in (("construct", constructs), ("upgrade", upgrades)):
            raw = data.get(field_name, {})
            if not isinstance(raw, dict):
                raise ValueError(f"plan.{field_name} must be an object")
            for name, value in raw.items():
                try:
                    facility_type = FacilityType(name)
                except ValueError as exc:
                    raise ValueError(f"unknown facility type in plan: {name!r}") from exc
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"plan.{field_name}.{name} must be a non-negative integer")
                target[FACILITY_INDEX[facility_type]] = value
        return cls(tuple(constructs), tuple(upgrades))


@dataclass(frozen=True, slots=True)
class RealisedPlan:
    """What the engine actually did with a plan."""

    plan: Plan
    feasible: bool
    error: str | None
    state: InfrastructureState | None
    capex: float
    operating_cost_per_hour: float
    actions: tuple[dict, ...]
    starting_budget: float
    available_budget_after: float

    @property
    def within_budget(self) -> bool:
        return self.feasible and self.capex <= self.starting_budget + 1e-9

    def to_dict(self) -> dict:
        return {
            "plan": self.plan.to_dict(),
            "feasible": self.feasible,
            "error": self.error,
            "capex": float(self.capex),
            "operating_cost_per_hour": float(self.operating_cost_per_hour),
            "starting_budget": float(self.starting_budget),
            "available_budget_after": float(self.available_budget_after),
            "within_budget": self.within_budget,
            "actions": list(self.actions),
            "final_infrastructure": self.state.to_dict() if self.state is not None else None,
        }


def _infeasible(plan: Plan, initial_state: InfrastructureState, error: str) -> RealisedPlan:
    return RealisedPlan(
        plan=plan,
        feasible=False,
        error=error,
        state=None,
        capex=0.0,
        operating_cost_per_hour=float(initial_state.operating_cost_per_hour),
        actions=(),
        starting_budget=float(initial_state.economy.available_budget),
        available_budget_after=float(initial_state.economy.available_budget),
    )


def _next_upgrade_target(manager: AirportInfrastructure, facility_type: FacilityType) -> str | None:
    spec = manager.catalog.spec(facility_type)
    if not spec.upgrade_supported:
        return None
    for facility in manager.facilities:
        if facility.facility_type is not facility_type:
            continue
        if facility.capacity + spec.upgrade_capacity_step <= spec.max_capacity_per_unit:
            return facility.facility_id
    return None


def realise_plan(
    initial_state: InfrastructureState,
    catalog: FacilityCatalog,
    plan: Plan,
) -> RealisedPlan:
    """Replay a plan against the M3 engine without mutating ``initial_state``.

    Returns an infeasible result instead of raising when the engine refuses an
    action (facility limit, prerequisite, budget or capacity ceiling).
    """
    if not isinstance(plan, Plan):
        raise ValueError("plan must be a Plan")
    if not isinstance(initial_state, InfrastructureState):
        raise ValueError("initial_state must be an InfrastructureState")
    if not isinstance(catalog, FacilityCatalog):
        raise ValueError("catalog must be a FacilityCatalog")

    starting_budget = float(initial_state.economy.available_budget)
    manager = AirportInfrastructure(catalog=catalog, state=initial_state)
    actions: list[dict] = []

    for facility_type in FACILITY_ORDER:
        units = plan.construct_count(facility_type)
        if units == 0:
            continue
        try:
            receipt = manager.construct(facility_type, units)
        except InfrastructureError as exc:
            return _infeasible(plan, initial_state, str(exc))
        actions.append({"action": "construct", **receipt.to_dict()})

    for facility_type in FACILITY_ORDER:
        upgrade_count = plan.upgrade_count(facility_type)
        if upgrade_count and not catalog.spec(facility_type).upgrade_supported:
            return _infeasible(
                plan,
                initial_state,
                f"{catalog.spec(facility_type).display_name} cannot be upgraded; "
                "build another unit instead",
            )
        for _ in range(upgrade_count):
            facility_id = _next_upgrade_target(manager, facility_type)
            if facility_id is None:
                spec = catalog.spec(facility_type)
                return _infeasible(
                    plan,
                    initial_state,
                    f"{spec.display_name} has no unit that can be upgraded further",
                )
            try:
                receipt = manager.upgrade(facility_id)
            except InfrastructureError as exc:
                return _infeasible(plan, initial_state, str(exc))
            actions.append({"action": "upgrade", **receipt.to_dict()})

    return RealisedPlan(
        plan=plan,
        feasible=True,
        error=None,
        state=manager.state,
        capex=float(manager.economy.capital_spent - initial_state.economy.capital_spent),
        operating_cost_per_hour=float(manager.operating_cost_per_hour()),
        actions=tuple(actions),
        starting_budget=starting_budget,
        available_budget_after=float(manager.economy.available_budget),
    )
