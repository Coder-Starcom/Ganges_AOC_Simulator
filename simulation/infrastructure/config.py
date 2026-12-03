"""Validated scene-level infrastructure configuration.

An infrastructure configuration describes one playable airport: its identity,
its starting cash budget, the facilities it already owns and the period used for
operating-cost estimates. Costs and capacities themselves live in the facility
catalogue so that a scenario cannot quietly invent new economics.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from simulation.infrastructure.facilities import (
    FacilityType,
    InfrastructureError,
)

AIRPORT_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")

AIRPORT_KEYS = {"code", "name"}
INFRASTRUCTURE_KEYS = {
    "airport",
    "starting_capital_inr",
    "operating_cost_period_hours",
    "initial_facilities",
}
INITIAL_FACILITY_KEYS = {"facility_type", "units"}


@dataclass(frozen=True, slots=True)
class AirportIdentity:
    """Static identity of the single playable airport."""

    code: str
    name: str

    def __post_init__(self):
        if not isinstance(self.code, str) or not AIRPORT_CODE_PATTERN.fullmatch(self.code):
            raise InfrastructureError(
                f"airport code must be a three-letter uppercase IATA-style code, got {self.code!r}"
            )
        if not isinstance(self.name, str) or not self.name.strip():
            raise InfrastructureError("airport name must be a non-empty string")

    def to_dict(self) -> dict:
        return {"code": self.code, "name": self.name}


@dataclass(frozen=True, slots=True)
class FacilitySeed:
    """A group of identical facility units that exist at scenario start."""

    facility_type: FacilityType
    units: int

    def __post_init__(self):
        if not isinstance(self.facility_type, FacilityType):
            raise InfrastructureError("initial facility type must be a FacilityType")
        if isinstance(self.units, bool) or not isinstance(self.units, int) or self.units <= 0:
            raise InfrastructureError("initial facility units must be a positive integer")

    def to_dict(self) -> dict:
        return {"facility_type": self.facility_type.value, "units": self.units}


@dataclass(frozen=True, slots=True)
class InfrastructureConfig:
    """Scenario-supplied starting infrastructure and budget."""

    airport: AirportIdentity
    starting_capital_inr: float
    operating_cost_period_hours: int
    initial_facilities: tuple[FacilitySeed, ...]

    def __post_init__(self):
        if not isinstance(self.airport, AirportIdentity):
            raise InfrastructureError("airport must be an AirportIdentity")
        if not isinstance(self.starting_capital_inr, (int, float)) or isinstance(
            self.starting_capital_inr, bool
        ):
            raise InfrastructureError("starting_capital_inr must be numeric")
        if (
            not math.isfinite(self.starting_capital_inr)
            or self.starting_capital_inr < 0
        ):
            raise InfrastructureError("starting_capital_inr must be finite and non-negative")
        if (
            isinstance(self.operating_cost_period_hours, bool)
            or not isinstance(self.operating_cost_period_hours, int)
            or self.operating_cost_period_hours <= 0
        ):
            raise InfrastructureError(
                "operating_cost_period_hours must be a positive integer"
            )
        if not isinstance(self.initial_facilities, tuple) or not self.initial_facilities:
            raise InfrastructureError("initial_facilities must be a non-empty tuple")

        seen: set[FacilityType] = set()
        for seed in self.initial_facilities:
            if not isinstance(seed, FacilitySeed):
                raise InfrastructureError("every initial facility must be a FacilitySeed")
            if seed.facility_type in seen:
                raise InfrastructureError(
                    f"duplicate initial facility type: {seed.facility_type.value}"
                )
            seen.add(seed.facility_type)

    def seed_for(self, facility_type: FacilityType) -> FacilitySeed | None:
        for seed in self.initial_facilities:
            if seed.facility_type is facility_type:
                return seed
        return None

    def to_dict(self) -> dict:
        return {
            "airport": self.airport.to_dict(),
            "starting_capital_inr": float(self.starting_capital_inr),
            "operating_cost_period_hours": self.operating_cost_period_hours,
            "initial_facilities": [seed.to_dict() for seed in self.initial_facilities],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "InfrastructureConfig":
        if not isinstance(data, dict):
            raise InfrastructureError("infrastructure must be a JSON object")
        unknown = set(data) - INFRASTRUCTURE_KEYS
        if unknown:
            raise InfrastructureError(f"unknown infrastructure keys: {sorted(unknown)}")
        missing = INFRASTRUCTURE_KEYS - set(data)
        if missing:
            raise InfrastructureError(f"missing infrastructure keys: {sorted(missing)}")

        raw_airport = data["airport"]
        if not isinstance(raw_airport, dict):
            raise InfrastructureError("infrastructure.airport must be an object")
        unknown_airport = set(raw_airport) - AIRPORT_KEYS
        if unknown_airport:
            raise InfrastructureError(
                f"unknown infrastructure.airport keys: {sorted(unknown_airport)}"
            )
        missing_airport = AIRPORT_KEYS - set(raw_airport)
        if missing_airport:
            raise InfrastructureError(
                f"missing infrastructure.airport keys: {sorted(missing_airport)}"
            )
        airport = AirportIdentity(code=raw_airport["code"], name=raw_airport["name"])

        raw_facilities = data["initial_facilities"]
        if not isinstance(raw_facilities, list) or not raw_facilities:
            raise InfrastructureError("initial_facilities must be a non-empty list")
        seeds = []
        for index, raw_seed in enumerate(raw_facilities):
            if not isinstance(raw_seed, dict):
                raise InfrastructureError(f"initial_facilities[{index}] must be an object")
            unknown_seed = set(raw_seed) - INITIAL_FACILITY_KEYS
            if unknown_seed:
                raise InfrastructureError(
                    f"unknown keys in initial_facilities[{index}]: {sorted(unknown_seed)}"
                )
            missing_seed = INITIAL_FACILITY_KEYS - set(raw_seed)
            if missing_seed:
                raise InfrastructureError(
                    f"missing keys in initial_facilities[{index}]: {sorted(missing_seed)}"
                )
            try:
                facility_type = FacilityType(raw_seed["facility_type"])
            except ValueError as exc:
                raise InfrastructureError(
                    f"unknown facility type in initial_facilities[{index}]: "
                    f"{raw_seed['facility_type']!r}"
                ) from exc
            seeds.append(FacilitySeed(facility_type=facility_type, units=raw_seed["units"]))

        return cls(
            airport=airport,
            starting_capital_inr=data["starting_capital_inr"],
            operating_cost_period_hours=data["operating_cost_period_hours"],
            initial_facilities=tuple(seeds),
        )
