"""Airport infrastructure state and validated construction transactions.

State is immutable. Every action returns a *new* state, so an invalid action
cannot partially mutate the airport: either a new state is produced or an
``InfrastructureError`` is raised and the previous state object is unchanged.

Construction is instantaneous in Milestone 3. A facility becomes operational in
the same transaction that charges its capital cost; no construction time is
modelled yet.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from enum import Enum

from simulation.infrastructure.config import AirportIdentity, InfrastructureConfig
from simulation.infrastructure.economy import Economy
from simulation.infrastructure.facilities import (
    FACILITY_ID_PREFIXES,
    CapacityKind,
    FacilityCatalog,
    FacilityStatus,
    FacilityType,
    FacilityTypeSpec,
    InfrastructureError,
)

FACILITY_ID_PATTERN = re.compile(r"^(CHK|SEC|GATE|WAIT)-\d{2,}$")
_FACILITY_TYPE_ORDER = {facility_type: index for index, facility_type in enumerate(FacilityType)}


def _facility_sort_key(facility: "Facility") -> tuple[int, str]:
    return (_FACILITY_TYPE_ORDER[facility.facility_type], facility.facility_id)


@dataclass(frozen=True, slots=True)
class Facility:
    """One physical facility unit.

    ``capacity`` is expressed in the unit named by the facility type's
    catalogue spec (passengers per hour, persons, or aircraft stands).
    """

    facility_id: str
    facility_type: FacilityType
    capacity: int
    operating_cost_per_hour: float
    status: FacilityStatus = FacilityStatus.OPERATIONAL
    upgrade_level: int = 0

    def __post_init__(self):
        if not isinstance(self.facility_type, FacilityType):
            raise InfrastructureError("facility_type must be a FacilityType")
        if not isinstance(self.facility_id, str) or not FACILITY_ID_PATTERN.fullmatch(
            self.facility_id
        ):
            raise InfrastructureError(
                f"facility_id must look like CHK-01 or WAIT-03, got {self.facility_id!r}"
            )
        prefix = FACILITY_ID_PREFIXES[self.facility_type]
        if not self.facility_id.startswith(f"{prefix}-"):
            raise InfrastructureError(
                f"facility_id {self.facility_id!r} does not match type "
                f"{self.facility_type.value!r} (expected prefix {prefix}-)"
            )
        if (
            isinstance(self.capacity, bool)
            or not isinstance(self.capacity, int)
            or self.capacity <= 0
        ):
            raise InfrastructureError("facility capacity must be a positive integer")
        if not isinstance(self.operating_cost_per_hour, (int, float)) or isinstance(
            self.operating_cost_per_hour, bool
        ):
            raise InfrastructureError("operating_cost_per_hour must be numeric")
        if (
            not math.isfinite(self.operating_cost_per_hour)
            or self.operating_cost_per_hour < 0
        ):
            raise InfrastructureError(
                "operating_cost_per_hour must be finite and non-negative"
            )
        if not isinstance(self.status, FacilityStatus):
            raise InfrastructureError("status must be a FacilityStatus")
        if (
            isinstance(self.upgrade_level, bool)
            or not isinstance(self.upgrade_level, int)
            or self.upgrade_level < 0
        ):
            raise InfrastructureError("upgrade_level must be a non-negative integer")

    @property
    def is_operational(self) -> bool:
        return self.status is FacilityStatus.OPERATIONAL

    def to_dict(self) -> dict:
        return {
            "facility_id": self.facility_id,
            "facility_type": self.facility_type.value,
            "capacity": self.capacity,
            "operating_cost_per_hour": float(self.operating_cost_per_hour),
            "status": self.status.value,
            "upgrade_level": self.upgrade_level,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Facility":
        if not isinstance(data, dict):
            raise InfrastructureError("facility must be a JSON object")
        allowed = {
            "facility_id",
            "facility_type",
            "capacity",
            "operating_cost_per_hour",
            "status",
            "upgrade_level",
        }
        unknown = set(data) - allowed
        if unknown:
            raise InfrastructureError(f"unknown facility keys: {sorted(unknown)}")
        missing = allowed - set(data)
        if missing:
            raise InfrastructureError(f"missing facility keys: {sorted(missing)}")
        try:
            facility_type = FacilityType(data["facility_type"])
            status = FacilityStatus(data["status"])
        except ValueError as exc:
            raise InfrastructureError(f"invalid facility enum value: {exc}") from exc
        return cls(
            facility_id=data["facility_id"],
            facility_type=facility_type,
            capacity=data["capacity"],
            operating_cost_per_hour=data["operating_cost_per_hour"],
            status=status,
            upgrade_level=data["upgrade_level"],
        )


@dataclass(frozen=True, slots=True)
class InfrastructureState:
    """Immutable inventory, capacities and cash position of one airport."""

    airport: AirportIdentity
    economy: Economy
    facilities: tuple[Facility, ...]

    def __post_init__(self):
        if not isinstance(self.airport, AirportIdentity):
            raise InfrastructureError("airport must be an AirportIdentity")
        if not isinstance(self.economy, Economy):
            raise InfrastructureError("economy must be an Economy")
        if not isinstance(self.facilities, tuple) or not self.facilities:
            raise InfrastructureError("facilities must be a non-empty tuple")
        seen: set[str] = set()
        for facility in self.facilities:
            if not isinstance(facility, Facility):
                raise InfrastructureError("every facility must be a Facility")
            if facility.facility_id in seen:
                raise InfrastructureError(f"duplicate facility id: {facility.facility_id}")
            seen.add(facility.facility_id)
        canonical = tuple(sorted(self.facilities, key=_facility_sort_key))
        if canonical != self.facilities:
            object.__setattr__(self, "facilities", canonical)

    def facility(self, facility_id: str) -> Facility:
        for facility in self.facilities:
            if facility.facility_id == facility_id:
                return facility
        raise InfrastructureError(f"unknown facility id: {facility_id}")

    def facilities_of_type(self, facility_type: FacilityType) -> tuple[Facility, ...]:
        return tuple(
            facility
            for facility in self.facilities
            if facility.facility_type is facility_type
        )

    def units(self, facility_type: FacilityType) -> int:
        return len(self.facilities_of_type(facility_type))

    def capacity(self, facility_type: FacilityType) -> int:
        """Operational capacity of one facility type in that type's unit."""
        return sum(
            facility.capacity
            for facility in self.facilities_of_type(facility_type)
            if facility.is_operational
        )

    def capacity_by_type(self) -> dict[FacilityType, int]:
        return {facility_type: self.capacity(facility_type) for facility_type in FacilityType}

    @property
    def operating_cost_per_hour(self) -> float:
        return sum(
            float(facility.operating_cost_per_hour)
            for facility in self.facilities
            if facility.is_operational
        )

    def operating_cost_for_minutes(self, minutes: int) -> float:
        if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
            raise InfrastructureError("operating period minutes must be a positive integer")
        return self.operating_cost_per_hour * minutes / 60.0

    def accrue_operating_costs(self, minutes: int) -> "InfrastructureState":
        """Charge operating cost for an explicit simulation-time period."""
        cost = self.operating_cost_for_minutes(minutes)
        return replace(
            self,
            economy=self.economy.with_operating_cost(cost, minutes),
        )

    def to_dict(self) -> dict:
        return {
            "airport": self.airport.to_dict(),
            "economy": self.economy.to_dict(),
            "facilities": [facility.to_dict() for facility in self.facilities],
            "capacity_by_type": {
                facility_type.value: capacity
                for facility_type, capacity in self.capacity_by_type().items()
            },
            "operating_cost_per_hour": float(self.operating_cost_per_hour),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "InfrastructureState":
        if not isinstance(data, dict):
            raise InfrastructureError("infrastructure state must be a JSON object")
        allowed = {
            "airport",
            "economy",
            "facilities",
            "capacity_by_type",
            "operating_cost_per_hour",
        }
        unknown = set(data) - allowed
        if unknown:
            raise InfrastructureError(f"unknown infrastructure state keys: {sorted(unknown)}")
        for required in ("airport", "economy", "facilities"):
            if required not in data:
                raise InfrastructureError(f"missing infrastructure state key: {required}")
        raw_airport = data["airport"]
        if not isinstance(raw_airport, dict):
            raise InfrastructureError("airport must be an object")
        airport = AirportIdentity(
            code=raw_airport["code"], name=raw_airport["name"]
        )
        raw_facilities = data["facilities"]
        if not isinstance(raw_facilities, list):
            raise InfrastructureError("facilities must be a list")
        return cls(
            airport=airport,
            economy=Economy.from_dict(data["economy"]),
            facilities=tuple(Facility.from_dict(item) for item in raw_facilities),
        )


class ActionType(str, Enum):
    CONSTRUCT = "construct"
    UPGRADE = "upgrade"


@dataclass(frozen=True, slots=True)
class ConstructionAction:
    """A validated request to build a facility unit or upgrade an existing one."""

    action_type: ActionType
    facility_type: FacilityType | None = None
    units: int = 1
    facility_id: str | None = None

    def __post_init__(self):
        if not isinstance(self.action_type, ActionType):
            raise InfrastructureError("action_type must be an ActionType")
        if self.action_type is ActionType.CONSTRUCT:
            if not isinstance(self.facility_type, FacilityType):
                raise InfrastructureError("a construct action requires a facility_type")
            if self.facility_id is not None:
                raise InfrastructureError("a construct action must not name a facility_id")
            if isinstance(self.units, bool) or not isinstance(self.units, int) or self.units <= 0:
                raise InfrastructureError("construct units must be a positive integer")
        else:
            if not isinstance(self.facility_id, str) or not self.facility_id:
                raise InfrastructureError("an upgrade action requires a facility_id")
            if self.facility_type is not None:
                raise InfrastructureError("an upgrade action must not name a facility_type")
            if self.units != 1:
                raise InfrastructureError("an upgrade action always upgrades one facility")


@dataclass(frozen=True, slots=True)
class ActionReceipt:
    """What an accepted action changed."""

    action: ConstructionAction
    affected_facility_ids: tuple[str, ...]
    capex: float
    state: InfrastructureState

    @property
    def operating_cost_per_hour_after(self) -> float:
        return self.state.operating_cost_per_hour

    @property
    def available_budget_after(self) -> float:
        return self.state.economy.available_budget

    def to_dict(self) -> dict:
        return {
            "action_type": self.action.action_type.value,
            "facility_type": (
                self.action.facility_type.value if self.action.facility_type else None
            ),
            "units": self.action.units,
            "facility_id": self.action.facility_id,
            "affected_facility_ids": list(self.affected_facility_ids),
            "capex": float(self.capex),
            "available_budget_after": float(self.available_budget_after),
            "operating_cost_per_hour_after": float(self.operating_cost_per_hour_after),
        }


def _next_facility_ids(state: InfrastructureState, facility_type: FacilityType, count: int) -> tuple[str, ...]:
    prefix = FACILITY_ID_PREFIXES[facility_type]
    existing = [
        int(facility.facility_id.split("-", 1)[1])
        for facility in state.facilities_of_type(facility_type)
    ]
    next_index = max(existing, default=0) + 1
    return tuple(f"{prefix}-{next_index + offset:02d}" for offset in range(count))


def _require_budget(state: InfrastructureState, capex: float) -> None:
    available = state.economy.available_budget
    if capex > available + 1e-9:
        raise InfrastructureError(
            f"insufficient budget: action needs {capex:,.2f} {state.economy.currency}, "
            f"only {available:,.2f} available"
        )


def _require_prerequisite(
    state: InfrastructureState, spec: FacilityTypeSpec, catalog: FacilityCatalog
) -> None:
    if not spec.requires_prerequisite:
        return
    prerequisite = spec.prerequisite
    assert prerequisite is not None
    if state.units(prerequisite) < 1:
        prerequisite_name = catalog.spec(prerequisite).display_name
        raise InfrastructureError(
            f"{spec.display_name} requires at least one {prerequisite_name} "
            f"({prerequisite.value}) to exist first"
        )


def construct_facility(
    state: InfrastructureState,
    catalog: FacilityCatalog,
    facility_type: FacilityType,
    units: int = 1,
) -> InfrastructureState:
    """Return a new state with ``units`` additional facilities of one type.

    Raises ``InfrastructureError`` without changing ``state`` when the request
    is invalid, over budget, or blocked by a facility limit/prerequisite.
    """
    if not isinstance(state, InfrastructureState):
        raise InfrastructureError("state must be an InfrastructureState")
    if not isinstance(catalog, FacilityCatalog):
        raise InfrastructureError("catalog must be a FacilityCatalog")
    if not isinstance(facility_type, FacilityType):
        raise InfrastructureError("facility_type must be a FacilityType")
    if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
        raise InfrastructureError("units must be a positive integer")

    spec = catalog.spec(facility_type)
    current_units = state.units(facility_type)
    if current_units + units > spec.max_units:
        raise InfrastructureError(
            f"cannot build {units} {spec.display_name}(s): facility limit is "
            f"{spec.max_units} and {current_units} already exist"
        )
    _require_prerequisite(state, spec, catalog)

    capex = float(spec.construction_cost_per_unit) * units
    _require_budget(state, capex)

    new_ids = _next_facility_ids(state, facility_type, units)
    new_facilities = tuple(
        Facility(
            facility_id=facility_id,
            facility_type=facility_type,
            capacity=spec.capacity_per_unit,
            operating_cost_per_hour=float(spec.operating_cost_per_hour_per_unit),
        )
        for facility_id in new_ids
    )
    return InfrastructureState(
        airport=state.airport,
        economy=state.economy.with_capital_expenditure(capex),
        facilities=state.facilities + new_facilities,
    )


def upgrade_facility(
    state: InfrastructureState,
    catalog: FacilityCatalog,
    facility_id: str,
) -> InfrastructureState:
    """Return a new state with one existing facility's capacity upgraded."""
    if not isinstance(state, InfrastructureState):
        raise InfrastructureError("state must be an InfrastructureState")
    if not isinstance(catalog, FacilityCatalog):
        raise InfrastructureError("catalog must be a FacilityCatalog")
    if not isinstance(facility_id, str) or not facility_id:
        raise InfrastructureError("facility_id must be a non-empty string")

    facility = state.facility(facility_id)
    spec = catalog.spec(facility.facility_type)
    if not spec.upgrade_supported:
        raise InfrastructureError(
            f"{spec.display_name} ({facility_id}) cannot be upgraded; "
            "build another unit instead"
        )
    new_capacity = facility.capacity + spec.upgrade_capacity_step
    if new_capacity > spec.max_capacity_per_unit:
        raise InfrastructureError(
            f"{facility_id} is already at or above the maximum capacity "
            f"of {spec.max_capacity_per_unit} {spec.capacity_unit}"
        )

    capex = float(spec.upgrade_cost)
    _require_budget(state, capex)

    upgraded = replace(
        facility,
        capacity=new_capacity,
        upgrade_level=facility.upgrade_level + 1,
    )
    facilities = tuple(
        upgraded if item.facility_id == facility_id else item for item in state.facilities
    )
    return InfrastructureState(
        airport=state.airport,
        economy=state.economy.with_capital_expenditure(capex),
        facilities=facilities,
    )


def apply_action(
    state: InfrastructureState, catalog: FacilityCatalog, action: ConstructionAction
) -> ActionReceipt:
    """Apply one validated action and describe the accepted change."""
    if not isinstance(action, ConstructionAction):
        raise InfrastructureError("action must be a ConstructionAction")

    previous_ids = {facility.facility_id for facility in state.facilities}
    previous_capacity = {
        facility.facility_id: facility.capacity for facility in state.facilities
    }

    if action.action_type is ActionType.CONSTRUCT:
        assert action.facility_type is not None
        new_state = construct_facility(
            state, catalog, action.facility_type, action.units
        )
    else:
        assert action.facility_id is not None
        new_state = upgrade_facility(state, catalog, action.facility_id)

    affected = tuple(
        sorted(
            facility.facility_id
            for facility in new_state.facilities
            if facility.facility_id not in previous_ids
            or previous_capacity[facility.facility_id] != facility.capacity
        )
    )
    capex = new_state.economy.capital_spent - state.economy.capital_spent
    return ActionReceipt(
        action=action,
        affected_facility_ids=affected,
        capex=capex,
        state=new_state,
    )


def build_initial_state(
    config: InfrastructureConfig, catalog: FacilityCatalog
) -> InfrastructureState:
    """Create the scenario's starting inventory, capacities and budget."""
    if not isinstance(config, InfrastructureConfig):
        raise InfrastructureError("config must be an InfrastructureConfig")
    if not isinstance(catalog, FacilityCatalog):
        raise InfrastructureError("catalog must be a FacilityCatalog")

    present = {
        seed.facility_type: seed.units for seed in config.initial_facilities
    }
    for facility_type, units in present.items():
        spec = catalog.spec(facility_type)
        if units > spec.max_units:
            raise InfrastructureError(
                f"initial {spec.display_name} count {units} exceeds the facility "
                f"limit of {spec.max_units}"
            )

    for facility_type in FacilityType:
        spec = catalog.spec(facility_type)
        if spec.prerequisite is not None and present.get(facility_type, 0) > 0:
            if present.get(spec.prerequisite, 0) < 1:
                raise InfrastructureError(
                    f"initial {spec.display_name} requires at least one "
                    f"{catalog.spec(spec.prerequisite).display_name}"
                )

    facilities: list[Facility] = []
    for facility_type in FacilityType:
        units = present.get(facility_type, 0)
        if units <= 0:
            continue
        spec = catalog.spec(facility_type)
        prefix = FACILITY_ID_PREFIXES[facility_type]
        for index in range(1, units + 1):
            facilities.append(
                Facility(
                    facility_id=f"{prefix}-{index:02d}",
                    facility_type=facility_type,
                    capacity=spec.capacity_per_unit,
                    operating_cost_per_hour=float(
                        spec.operating_cost_per_hour_per_unit
                    ),
                )
            )

    return InfrastructureState(
        airport=config.airport,
        economy=Economy(
            currency=catalog.currency,
            starting_capital=float(config.starting_capital_inr),
        ),
        facilities=tuple(facilities),
    )


def capacity_kind_for(catalog: FacilityCatalog, facility_type: FacilityType) -> CapacityKind:
    """Expose the capacity kind so flow code cannot treat units as interchangeable."""
    return catalog.spec(facility_type).capacity_kind
