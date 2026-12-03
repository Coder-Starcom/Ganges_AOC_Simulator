"""Validated, reproducible scenario configuration.

Scenarios are explicit JSON files. Every value is a synthetic modelling
assumption; nothing here is presented as observed passenger demand.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from simulation.core.clock import ClockConfig
from simulation.flights.schedule import FlightOperationsConfig, FlightScheduleError
from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.facilities import InfrastructureError
from simulation.operations.flow_config import FlowConfig, FlowError
from simulation.passengers.categories import LEAD_TIME_BUCKETS
from simulation.passengers.models import PassengerCategory

SCENARIO_ID_PATTERN = re.compile(r"^[a-z0-9_]+$")
AIRPORT_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")

TOP_LEVEL_KEYS = {
    "scenario_id",
    "name",
    "description",
    "simulation",
    "random_seed",
    "demand_intensity",
    "willingness_to_pay_scale",
    "price_sensitivity_scale",
    "routes",
    "category_proportions",
    "time_of_day_multipliers",
    "day_of_week_multipliers",
    "lead_time_multipliers",
    "infrastructure",
    "flow",
    "flights",
}
# Optional blocks keep earlier demand-only scenarios working unchanged.
REQUIRED_TOP_LEVEL_KEYS = TOP_LEVEL_KEYS - {"infrastructure", "flow", "flights"}
SIMULATION_KEYS = {"start_time", "duration_hours", "time_step_minutes"}
ROUTE_KEYS = {"origin", "destination", "base_daily_rate"}


class ScenarioValidationError(ValueError):
    """Raised when a scenario is missing fields or internally inconsistent."""


@dataclass(frozen=True, slots=True)
class RouteDemandConfig:
    origin: str
    destination: str
    base_daily_rate: float

    def __post_init__(self):
        for label, value in (("origin", self.origin), ("destination", self.destination)):
            if not isinstance(value, str) or not AIRPORT_CODE_PATTERN.fullmatch(value):
                raise ScenarioValidationError(
                    f"route {label} must be a three-letter uppercase airport code, got {value!r}"
                )
        if self.origin == self.destination:
            raise ScenarioValidationError("route origin and destination must differ")
        if not isinstance(self.base_daily_rate, (int, float)) or isinstance(
            self.base_daily_rate, bool
        ):
            raise ScenarioValidationError("base_daily_rate must be numeric")
        if not math.isfinite(self.base_daily_rate) or self.base_daily_rate <= 0:
            raise ScenarioValidationError("base_daily_rate must be finite and positive")

    def to_dict(self) -> dict:
        return {
            "origin": self.origin,
            "destination": self.destination,
            "base_daily_rate": float(self.base_daily_rate),
        }


@dataclass(frozen=True, slots=True)
class SimulationSettings:
    start_time: datetime
    duration_hours: float
    time_step_minutes: int

    def __post_init__(self):
        if not isinstance(self.start_time, datetime):
            raise ScenarioValidationError("simulation.start_time must be a datetime")
        if self.start_time.tzinfo is None or self.start_time.utcoffset() is None:
            raise ScenarioValidationError("simulation.start_time must be timezone-aware")
        if not isinstance(self.duration_hours, (int, float)) or isinstance(
            self.duration_hours, bool
        ):
            raise ScenarioValidationError("simulation.duration_hours must be numeric")
        if not math.isfinite(self.duration_hours) or self.duration_hours <= 0:
            raise ScenarioValidationError("simulation.duration_hours must be finite and positive")
        if not isinstance(self.time_step_minutes, int) or self.time_step_minutes <= 0:
            raise ScenarioValidationError("simulation.time_step_minutes must be a positive integer")
        minutes = self.duration_hours * 60.0
        if not math.isclose(minutes, round(minutes), abs_tol=1e-9):
            raise ScenarioValidationError("simulation.duration_hours must resolve to whole minutes")
        if int(round(minutes)) % self.time_step_minutes != 0:
            raise ScenarioValidationError(
                "simulation.time_step_minutes must divide the duration exactly"
            )

    @property
    def duration_minutes(self) -> int:
        return int(round(self.duration_hours * 60.0))

    @property
    def clock_config(self) -> ClockConfig:
        return ClockConfig(
            start_time=self.start_time,
            duration_minutes=self.duration_minutes,
            step_minutes=self.time_step_minutes,
        )

    def to_dict(self) -> dict:
        return {
            "start_time": self.start_time.isoformat(),
            "duration_hours": float(self.duration_hours),
            "time_step_minutes": self.time_step_minutes,
        }


@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: str
    name: str
    description: str
    simulation: SimulationSettings
    random_seed: int
    demand_intensity: float
    willingness_to_pay_scale: float
    price_sensitivity_scale: float
    routes: tuple[RouteDemandConfig, ...]
    category_proportions: dict[str, float]
    time_of_day_multipliers: tuple[float, ...]
    day_of_week_multipliers: tuple[float, ...]
    lead_time_multipliers: dict[str, float]
    infrastructure: InfrastructureConfig | None = None
    flow: FlowConfig | None = None
    flights: FlightOperationsConfig | None = None

    def __post_init__(self):
        if not isinstance(self.scenario_id, str) or not SCENARIO_ID_PATTERN.fullmatch(
            self.scenario_id
        ):
            raise ScenarioValidationError(
                "scenario_id must contain only lowercase letters, digits and underscores"
            )
        if not isinstance(self.name, str) or not self.name.strip():
            raise ScenarioValidationError("name must be a non-empty string")
        if not isinstance(self.description, str):
            raise ScenarioValidationError("description must be a string")
        if not isinstance(self.simulation, SimulationSettings):
            raise ScenarioValidationError("simulation must be SimulationSettings")
        if self.infrastructure is not None and not isinstance(
            self.infrastructure, InfrastructureConfig
        ):
            raise ScenarioValidationError("infrastructure must be InfrastructureConfig or None")
        if self.flow is not None and not isinstance(self.flow, FlowConfig):
            raise ScenarioValidationError("flow must be FlowConfig or None")
        if self.flights is not None and not isinstance(
            self.flights, FlightOperationsConfig
        ):
            raise ScenarioValidationError(
                "flights must be FlightOperationsConfig or None"
            )
        if isinstance(self.random_seed, bool) or not isinstance(self.random_seed, int):
            raise ScenarioValidationError("random_seed must be an integer")
        if not 0 <= self.random_seed < 2**32:
            raise ScenarioValidationError("random_seed must be in [0, 2**32)")
        for field_name, value in (
            ("demand_intensity", self.demand_intensity),
            ("willingness_to_pay_scale", self.willingness_to_pay_scale),
            ("price_sensitivity_scale", self.price_sensitivity_scale),
        ):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ScenarioValidationError(f"{field_name} must be numeric")
            if not math.isfinite(value) or value <= 0:
                raise ScenarioValidationError(f"{field_name} must be finite and positive")

        if not isinstance(self.routes, tuple) or not self.routes:
            raise ScenarioValidationError("routes must be a non-empty list")
        pairs = set()
        for route in self.routes:
            if not isinstance(route, RouteDemandConfig):
                raise ScenarioValidationError("every route must be RouteDemandConfig")
            pair = (route.origin, route.destination)
            if pair in pairs:
                raise ScenarioValidationError(f"duplicate route: {route.origin}->{route.destination}")
            pairs.add(pair)

        expected_categories = {category.value for category in PassengerCategory}
        if set(self.category_proportions) != expected_categories:
            raise ScenarioValidationError(
                f"category_proportions must contain exactly {sorted(expected_categories)}"
            )
        for category, proportion in self.category_proportions.items():
            if not isinstance(proportion, (int, float)) or isinstance(proportion, bool):
                raise ScenarioValidationError(f"proportion for {category} must be numeric")
            if not math.isfinite(proportion) or proportion < 0:
                raise ScenarioValidationError(f"proportion for {category} must be finite and non-negative")
        total = sum(self.category_proportions.values())
        if not math.isclose(total, 1.0, abs_tol=1e-6):
            raise ScenarioValidationError(
                f"category_proportions must sum to 1.0 (got {total:.6f})"
            )

        if len(self.time_of_day_multipliers) != 24:
            raise ScenarioValidationError("time_of_day_multipliers must contain 24 values")
        if len(self.day_of_week_multipliers) != 7:
            raise ScenarioValidationError("day_of_week_multipliers must contain 7 values")
        for label, values in (
            ("time_of_day_multipliers", self.time_of_day_multipliers),
            ("day_of_week_multipliers", self.day_of_week_multipliers),
        ):
            for index, value in enumerate(values):
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    raise ScenarioValidationError(f"{label}[{index}] must be numeric")
                if not math.isfinite(value) or value <= 0:
                    raise ScenarioValidationError(f"{label}[{index}] must be finite and positive")
        if sum(self.time_of_day_multipliers) <= 0 or sum(self.day_of_week_multipliers) <= 0:
            raise ScenarioValidationError("multiplier shapes need positive mass")

        unknown_lead_keys = set(self.lead_time_multipliers) - set(LEAD_TIME_BUCKETS)
        if unknown_lead_keys:
            raise ScenarioValidationError(
                f"unknown lead_time_multipliers keys: {sorted(unknown_lead_keys)}"
            )
        for bucket, multiplier in self.lead_time_multipliers.items():
            if not isinstance(multiplier, (int, float)) or isinstance(multiplier, bool):
                raise ScenarioValidationError(f"lead-time multiplier for {bucket} must be numeric")
            if not math.isfinite(multiplier) or multiplier <= 0:
                raise ScenarioValidationError(
                    f"lead-time multiplier for {bucket} must be finite and positive"
                )

    @property
    def clock_config(self) -> ClockConfig:
        return self.simulation.clock_config

    def category_proportion(self, category: PassengerCategory) -> float:
        return float(self.category_proportions[category.value])

    def to_dict(self) -> dict:
        payload = {
            "scenario_id": self.scenario_id,
            "name": self.name,
            "description": self.description,
            "simulation": self.simulation.to_dict(),
            "random_seed": self.random_seed,
            "demand_intensity": float(self.demand_intensity),
            "willingness_to_pay_scale": float(self.willingness_to_pay_scale),
            "price_sensitivity_scale": float(self.price_sensitivity_scale),
            "routes": [route.to_dict() for route in self.routes],
            "category_proportions": {
                key: float(value) for key, value in self.category_proportions.items()
            },
            "time_of_day_multipliers": [float(v) for v in self.time_of_day_multipliers],
            "day_of_week_multipliers": [float(v) for v in self.day_of_week_multipliers],
            "lead_time_multipliers": {
                key: float(value) for key, value in self.lead_time_multipliers.items()
            },
        }
        # Omit the key entirely for demand-only scenarios so their serialised
        # output stays identical to Milestone 2.
        if self.infrastructure is not None:
            payload["infrastructure"] = self.infrastructure.to_dict()
        if self.flow is not None:
            payload["flow"] = self.flow.to_dict()
        if self.flights is not None:
            payload["flights"] = self.flights.to_dict()
        return payload

    @classmethod
    def from_dict(cls, data: dict) -> "Scenario":
        if not isinstance(data, dict):
            raise ScenarioValidationError("scenario must be a JSON object")
        unknown = set(data) - TOP_LEVEL_KEYS
        if unknown:
            raise ScenarioValidationError(f"unknown scenario keys: {sorted(unknown)}")
        missing = REQUIRED_TOP_LEVEL_KEYS - set(data)
        if missing:
            raise ScenarioValidationError(f"missing scenario keys: {sorted(missing)}")

        raw_simulation = data["simulation"]
        if not isinstance(raw_simulation, dict):
            raise ScenarioValidationError("simulation must be an object")
        unknown_sim = set(raw_simulation) - SIMULATION_KEYS
        if unknown_sim:
            raise ScenarioValidationError(f"unknown simulation keys: {sorted(unknown_sim)}")
        missing_sim = SIMULATION_KEYS - set(raw_simulation)
        if missing_sim:
            raise ScenarioValidationError(f"missing simulation keys: {sorted(missing_sim)}")

        try:
            start_time = datetime.fromisoformat(raw_simulation["start_time"])
            simulation = SimulationSettings(
                start_time=start_time,
                duration_hours=raw_simulation["duration_hours"],
                time_step_minutes=raw_simulation["time_step_minutes"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ScenarioValidationError):
                raise
            raise ScenarioValidationError(f"invalid simulation settings: {exc}") from exc

        raw_routes = data["routes"]
        if not isinstance(raw_routes, list) or not raw_routes:
            raise ScenarioValidationError("routes must be a non-empty list")
        routes = []
        for index, raw_route in enumerate(raw_routes):
            if not isinstance(raw_route, dict):
                raise ScenarioValidationError(f"routes[{index}] must be an object")
            unknown_route = set(raw_route) - ROUTE_KEYS
            if unknown_route:
                raise ScenarioValidationError(
                    f"unknown keys in routes[{index}]: {sorted(unknown_route)}"
                )
            missing_route = ROUTE_KEYS - set(raw_route)
            if missing_route:
                raise ScenarioValidationError(
                    f"missing keys in routes[{index}]: {sorted(missing_route)}"
                )
            routes.append(
                RouteDemandConfig(
                    origin=raw_route["origin"],
                    destination=raw_route["destination"],
                    base_daily_rate=raw_route["base_daily_rate"],
                )
            )

        proportions = data["category_proportions"]
        if not isinstance(proportions, dict):
            raise ScenarioValidationError("category_proportions must be an object")
        tod = data["time_of_day_multipliers"]
        dow = data["day_of_week_multipliers"]
        if not isinstance(tod, list):
            raise ScenarioValidationError("time_of_day_multipliers must be a list")
        if not isinstance(dow, list):
            raise ScenarioValidationError("day_of_week_multipliers must be a list")
        lead = data.get("lead_time_multipliers", {})
        if not isinstance(lead, dict):
            raise ScenarioValidationError("lead_time_multipliers must be an object")

        raw_infrastructure = data.get("infrastructure")
        if raw_infrastructure is not None:
            if not isinstance(raw_infrastructure, dict):
                raise ScenarioValidationError("infrastructure must be an object")
            try:
                infrastructure = InfrastructureConfig.from_dict(raw_infrastructure)
            except InfrastructureError as exc:
                raise ScenarioValidationError(f"invalid infrastructure: {exc}") from exc
        else:
            infrastructure = None

        raw_flow = data.get("flow")
        if raw_flow is not None:
            if not isinstance(raw_flow, dict):
                raise ScenarioValidationError("flow must be an object")
            try:
                flow = FlowConfig.from_dict(raw_flow)
            except FlowError as exc:
                raise ScenarioValidationError(f"invalid flow: {exc}") from exc
        else:
            flow = None

        raw_flights = data.get("flights")
        if raw_flights is not None:
            if not isinstance(raw_flights, dict):
                raise ScenarioValidationError("flights must be an object")
            try:
                flights = FlightOperationsConfig.from_dict(raw_flights)
            except FlightScheduleError as exc:
                raise ScenarioValidationError(f"invalid flights: {exc}") from exc
        else:
            flights = None

        return cls(
            scenario_id=data["scenario_id"],
            name=data["name"],
            description=data["description"],
            simulation=simulation,
            random_seed=data["random_seed"],
            demand_intensity=data["demand_intensity"],
            willingness_to_pay_scale=data["willingness_to_pay_scale"],
            price_sensitivity_scale=data["price_sensitivity_scale"],
            routes=tuple(routes),
            category_proportions=dict(proportions),
            time_of_day_multipliers=tuple(tod),
            day_of_week_multipliers=tuple(dow),
            lead_time_multipliers=dict(lead),
            infrastructure=infrastructure,
            flow=flow,
            flights=flights,
        )

    @classmethod
    def load(cls, path: str | Path) -> "Scenario":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ScenarioValidationError(f"scenario file not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise ScenarioValidationError(f"invalid JSON in {path}: {exc}") from exc
        return cls.from_dict(data)
