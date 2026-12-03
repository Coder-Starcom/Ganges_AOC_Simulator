"""Typed airport facilities and the scenario-independent facility catalogue.

Every capacity and cost in the catalogue is a **synthetic modelling assumption**
for a fictional airport. Nothing here is presented as an observation of a real
airport.

Facility capacity is deliberately not a single interchangeable number:

``throughput``
    The facility processes ``capacity`` passengers per hour (check-in counters,
    security lanes).
``storage``
    The facility holds ``capacity`` persons at one time (waiting areas).
``concurrent``
    The facility supports ``capacity`` simultaneous aircraft (gates).

Milestone 4 may only map a facility type into a queue when the capacity kind
matches the operational use.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CATALOG_PATH = PROJECT_ROOT / "data" / "config" / "facility_catalog.json"


class InfrastructureError(ValueError):
    """Raised when infrastructure data, configuration or an action is invalid."""


class FacilityType(str, Enum):
    CHECK_IN_COUNTER = "check_in_counter"
    SECURITY_LANE = "security_lane"
    GATE = "gate"
    WAITING_AREA = "waiting_area"


FACILITY_ID_PREFIXES: dict[FacilityType, str] = {
    FacilityType.CHECK_IN_COUNTER: "CHK",
    FacilityType.SECURITY_LANE: "SEC",
    FacilityType.GATE: "GATE",
    FacilityType.WAITING_AREA: "WAIT",
}


class CapacityKind(str, Enum):
    THROUGHPUT = "throughput"
    STORAGE = "storage"
    CONCURRENT = "concurrent"


class FacilityStatus(str, Enum):
    """Construction state.

    Milestone 3 builds every facility instantaneously, so a newly constructed
    facility is immediately ``OPERATIONAL``. ``UNDER_CONSTRUCTION`` exists so a
    later milestone can model construction time without changing the model.
    """

    OPERATIONAL = "operational"
    UNDER_CONSTRUCTION = "under_construction"


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_finite_non_negative(value: object, field_name: str) -> float:
    if not _is_number(value):
        raise InfrastructureError(f"{field_name} must be numeric")
    amount = float(value)
    if not math.isfinite(amount) or amount < 0:
        raise InfrastructureError(f"{field_name} must be finite and non-negative")
    return amount


@dataclass(frozen=True, slots=True)
class FacilityTypeSpec:
    """Per-unit definition of one facility type."""

    facility_type: FacilityType
    display_name: str
    description: str
    capacity_kind: CapacityKind
    capacity_unit: str
    capacity_per_unit: int
    construction_cost_per_unit: float
    operating_cost_per_hour_per_unit: float
    max_units: int
    upgrade_supported: bool
    upgrade_capacity_step: int
    max_capacity_per_unit: int
    upgrade_cost: float
    prerequisite: FacilityType | None = None

    def __post_init__(self):
        if not isinstance(self.facility_type, FacilityType):
            raise InfrastructureError("facility_type must be a FacilityType")
        for field_name in ("display_name", "description", "capacity_unit"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise InfrastructureError(f"{field_name} must be a non-empty string")
        if not isinstance(self.capacity_kind, CapacityKind):
            raise InfrastructureError("capacity_kind must be a CapacityKind")
        if (
            isinstance(self.capacity_per_unit, bool)
            or not isinstance(self.capacity_per_unit, int)
            or self.capacity_per_unit <= 0
        ):
            raise InfrastructureError("capacity_per_unit must be a positive integer")
        if (
            isinstance(self.max_units, bool)
            or not isinstance(self.max_units, int)
            or self.max_units < 1
        ):
            raise InfrastructureError("max_units must be an integer of at least 1")
        if (
            isinstance(self.max_capacity_per_unit, bool)
            or not isinstance(self.max_capacity_per_unit, int)
            or self.max_capacity_per_unit < self.capacity_per_unit
        ):
            raise InfrastructureError(
                "max_capacity_per_unit must be an integer at least as large as capacity_per_unit"
            )
        _require_finite_non_negative(
            self.construction_cost_per_unit, "construction_cost_per_unit"
        )
        _require_finite_non_negative(
            self.operating_cost_per_hour_per_unit,
            "operating_cost_per_hour_per_unit",
        )
        if not isinstance(self.upgrade_supported, bool):
            raise InfrastructureError("upgrade_supported must be a bool")

        if self.upgrade_supported:
            if (
                isinstance(self.upgrade_capacity_step, bool)
                or not isinstance(self.upgrade_capacity_step, int)
                or self.upgrade_capacity_step <= 0
            ):
                raise InfrastructureError(
                    "upgrade_capacity_step must be a positive integer when upgrades are supported"
                )
            if self.max_capacity_per_unit <= self.capacity_per_unit:
                raise InfrastructureError(
                    "upgrade_supported requires max_capacity_per_unit above capacity_per_unit"
                )
            if _require_finite_non_negative(self.upgrade_cost, "upgrade_cost") <= 0:
                raise InfrastructureError("upgrade_cost must be positive when upgrades are supported")
        else:
            if self.upgrade_capacity_step != 0:
                raise InfrastructureError(
                    "upgrade_capacity_step must be 0 when upgrades are not supported"
                )
            if _require_finite_non_negative(self.upgrade_cost, "upgrade_cost") != 0:
                raise InfrastructureError(
                    "upgrade_cost must be 0 when upgrades are not supported"
                )
            if self.max_capacity_per_unit != self.capacity_per_unit:
                raise InfrastructureError(
                    "max_capacity_per_unit must equal capacity_per_unit when upgrades are not supported"
                )

        if self.prerequisite is not None:
            if not isinstance(self.prerequisite, FacilityType):
                raise InfrastructureError("prerequisite must be a FacilityType or None")
            if self.prerequisite is self.facility_type:
                raise InfrastructureError("a facility type cannot require itself")

    @property
    def requires_prerequisite(self) -> bool:
        return self.prerequisite is not None

    def to_dict(self) -> dict:
        return {
            "display_name": self.display_name,
            "description": self.description,
            "capacity_kind": self.capacity_kind.value,
            "capacity_unit": self.capacity_unit,
            "capacity_per_unit": self.capacity_per_unit,
            "construction_cost_per_unit": float(self.construction_cost_per_unit),
            "operating_cost_per_hour_per_unit": float(
                self.operating_cost_per_hour_per_unit
            ),
            "max_units": self.max_units,
            "upgrade_supported": self.upgrade_supported,
            "upgrade_capacity_step": self.upgrade_capacity_step,
            "max_capacity_per_unit": self.max_capacity_per_unit,
            "upgrade_cost": float(self.upgrade_cost),
            "prerequisite": self.prerequisite.value if self.prerequisite else None,
        }


CATALOG_KEYS = {"catalog_version", "currency", "note", "facility_types"}
SPEC_KEYS = {
    "display_name",
    "description",
    "capacity_kind",
    "capacity_unit",
    "capacity_per_unit",
    "construction_cost_per_unit",
    "operating_cost_per_hour_per_unit",
    "max_units",
    "upgrade_supported",
    "upgrade_capacity_step",
    "max_capacity_per_unit",
    "upgrade_cost",
    "prerequisite",
}


@dataclass(frozen=True, slots=True)
class FacilityCatalog:
    """Validated per-unit facility definitions for one currency."""

    currency: str
    facility_types: dict[FacilityType, FacilityTypeSpec]
    catalog_version: int = 1

    def __post_init__(self):
        if not isinstance(self.currency, str) or not self.currency.strip():
            raise InfrastructureError("currency must be a non-empty string")
        if (
            isinstance(self.catalog_version, bool)
            or not isinstance(self.catalog_version, int)
            or self.catalog_version < 1
        ):
            raise InfrastructureError("catalog_version must be a positive integer")
        if not isinstance(self.facility_types, dict) or not self.facility_types:
            raise InfrastructureError("facility_types must be a non-empty mapping")
        for key, spec in self.facility_types.items():
            if not isinstance(key, FacilityType):
                raise InfrastructureError(f"unknown facility type key: {key!r}")
            if not isinstance(spec, FacilityTypeSpec):
                raise InfrastructureError(f"facility spec for {key.value} is invalid")
            if spec.facility_type is not key:
                raise InfrastructureError(
                    f"facility spec key {key.value} does not match its facility_type"
                )
        missing = set(FacilityType) - set(self.facility_types)
        if missing:
            raise InfrastructureError(
                f"catalogue is missing facility types: {sorted(item.value for item in missing)}"
            )

    def spec(self, facility_type: FacilityType) -> FacilityTypeSpec:
        try:
            return self.facility_types[facility_type]
        except KeyError as exc:
            raise InfrastructureError(
                f"facility type is not in the catalogue: {facility_type!r}"
            ) from exc

    def to_dict(self) -> dict:
        return {
            "catalog_version": self.catalog_version,
            "currency": self.currency,
            "facility_types": {
                facility_type.value: self.facility_types[facility_type].to_dict()
                for facility_type in FacilityType
                if facility_type in self.facility_types
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FacilityCatalog":
        if not isinstance(data, dict):
            raise InfrastructureError("facility catalogue must be a JSON object")
        unknown = set(data) - CATALOG_KEYS
        if unknown:
            raise InfrastructureError(f"unknown catalogue keys: {sorted(unknown)}")
        for required in ("currency", "facility_types"):
            if required not in data:
                raise InfrastructureError(f"missing catalogue key: {required}")
        raw_types = data["facility_types"]
        if not isinstance(raw_types, dict) or not raw_types:
            raise InfrastructureError("facility_types must be a non-empty object")

        specs: dict[FacilityType, FacilityTypeSpec] = {}
        for raw_name, raw_spec in raw_types.items():
            try:
                facility_type = FacilityType(raw_name)
            except ValueError as exc:
                raise InfrastructureError(f"unknown facility type: {raw_name!r}") from exc
            if not isinstance(raw_spec, dict):
                raise InfrastructureError(f"facility spec for {raw_name} must be an object")
            unknown_spec = set(raw_spec) - SPEC_KEYS
            if unknown_spec:
                raise InfrastructureError(
                    f"unknown keys for facility {raw_name}: {sorted(unknown_spec)}"
                )
            missing_spec = SPEC_KEYS - set(raw_spec)
            if missing_spec:
                raise InfrastructureError(
                    f"missing keys for facility {raw_name}: {sorted(missing_spec)}"
                )
            try:
                capacity_kind = CapacityKind(raw_spec["capacity_kind"])
            except ValueError as exc:
                raise InfrastructureError(
                    f"unknown capacity_kind for {raw_name}: {raw_spec['capacity_kind']!r}"
                ) from exc
            prerequisite = raw_spec["prerequisite"]
            if prerequisite is not None:
                try:
                    prerequisite = FacilityType(prerequisite)
                except ValueError as exc:
                    raise InfrastructureError(
                        f"unknown prerequisite for {raw_name}: {prerequisite!r}"
                    ) from exc

            specs[facility_type] = FacilityTypeSpec(
                facility_type=facility_type,
                display_name=raw_spec["display_name"],
                description=raw_spec["description"],
                capacity_kind=capacity_kind,
                capacity_unit=raw_spec["capacity_unit"],
                capacity_per_unit=raw_spec["capacity_per_unit"],
                construction_cost_per_unit=raw_spec["construction_cost_per_unit"],
                operating_cost_per_hour_per_unit=raw_spec[
                    "operating_cost_per_hour_per_unit"
                ],
                max_units=raw_spec["max_units"],
                upgrade_supported=raw_spec["upgrade_supported"],
                upgrade_capacity_step=raw_spec["upgrade_capacity_step"],
                max_capacity_per_unit=raw_spec["max_capacity_per_unit"],
                upgrade_cost=raw_spec["upgrade_cost"],
                prerequisite=prerequisite,
            )

        return cls(
            currency=data["currency"],
            facility_types=specs,
            catalog_version=data.get("catalog_version", 1),
        )

    @classmethod
    def load(cls, path: str | Path | None = None) -> "FacilityCatalog":
        path = Path(path or DEFAULT_CATALOG_PATH)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise InfrastructureError(f"facility catalogue not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise InfrastructureError(f"invalid JSON in facility catalogue {path}: {exc}") from exc
        return cls.from_dict(data)
