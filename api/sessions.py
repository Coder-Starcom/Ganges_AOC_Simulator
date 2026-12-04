"""In-memory game sessions over the verified simulation engine.

Single-player prototype policy: each game is an independent in-memory session
with no authentication, persistence or multiplayer. Sessions disappear when the
process stops. The API layer never contains simulation logic; it drives the
existing M3 infrastructure manager and M4/M5 runners.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from simulation.airport.network import AirportNetwork
from simulation.flights.runner import FlightRun, run_flights
from simulation.flights.schedule import FlightScheduleError
from simulation.infrastructure.facilities import (
    FacilityCatalog,
    FacilityType,
    InfrastructureError,
)
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.flow_config import FlowError
from simulation.operations.runner import run_flow
from simulation.scenario import Scenario, ScenarioValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"

GAME_STATUSES = {"ready", "running", "paused", "completed"}

# Explicit single-player scenario set. Only scenarios with a schedule are playable.
PLAYABLE_SCENARIOS = (
    "ideal_morning",
    "flight_normal",
    "flight_gate_constrained",
    "flight_bottleneck",
    "flight_overbooked",
    "flight_unmatched",
)


class GameError(ValueError):
    """A validated request that the game cannot satisfy."""

    status_code = 400


class GameNotFound(GameError):
    status_code = 404


@dataclass
class GameSession:
    game_id: str
    scenario: Scenario
    catalog: FacilityCatalog
    network: AirportNetwork
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    infrastructure: AirportInfrastructure = field(init=False)
    initial_state: dict = field(init=False)
    baseline_snapshot: dict = field(init=False)
    status: str = "ready"
    clock_minutes: int = 0
    result: FlightRun | None = None
    actions_log: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.infrastructure = AirportInfrastructure.from_scenario(
            self.scenario, catalog=self.catalog, network=self.network
        )
        self.initial_state = self.infrastructure.to_dict()
        self.baseline_snapshot = {
            "economy": self.initial_state["economy"],
            "capacity_by_type": self.initial_state["capacity_by_type"],
            "facilities": self._facility_rows(self.initial_state),
        }

    # -- snapshot -----------------------------------------------------------

    def _facility_rows(self, state: dict) -> list[dict]:
        counts: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        for facility in state["facilities"]:
            counts[facility["facility_type"]] = counts.get(facility["facility_type"], 0) + 1
            ids.setdefault(facility["facility_type"], []).append(facility["facility_id"])
        rows = []
        for facility_type in FacilityType:
            spec = self.catalog.spec(facility_type)
            units = counts.get(facility_type.value, 0)
            if units == 0:
                continue
            rows.append(
                {
                    "facility_type": facility_type.value,
                    "display_name": spec.display_name,
                    "units": units,
                    "facility_ids": ids.get(facility_type.value, []),
                    "capacity": state["capacity_by_type"].get(facility_type.value, 0),
                    "capacity_unit": spec.capacity_unit,
                    "capacity_kind": spec.capacity_kind.value,
                    "capacity_per_unit": spec.capacity_per_unit,
                    "operating_cost_per_hour": sum(
                        facility["operating_cost_per_hour"]
                        for facility in state["facilities"]
                        if facility["facility_type"] == facility_type.value
                    ),
                    "construction_cost_per_unit": spec.construction_cost_per_unit,
                    "upgrade_supported": spec.upgrade_supported,
                    "upgrade_cost": spec.upgrade_cost,
                }
            )
        return rows

    def _catalog_rows(self) -> list[dict]:
        rows = []
        for facility_type in FacilityType:
            spec = self.catalog.spec(facility_type)
            rows.append(
                {
                    "facility_type": facility_type.value,
                    "display_name": spec.display_name,
                    "description": spec.description,
                    "capacity_kind": spec.capacity_kind.value,
                    "capacity_unit": spec.capacity_unit,
                    "capacity_per_unit": spec.capacity_per_unit,
                    "construction_cost_per_unit": float(spec.construction_cost_per_unit),
                    "operating_cost_per_hour_per_unit": float(
                        spec.operating_cost_per_hour_per_unit
                    ),
                    "max_units": spec.max_units,
                    "upgrade_supported": spec.upgrade_supported,
                    "upgrade_cost": float(spec.upgrade_cost),
                    "max_capacity_per_unit": spec.max_capacity_per_unit,
                    "prerequisite": (
                        spec.prerequisite.value if spec.prerequisite else None
                    ),
                }
            )
        return rows

    def _playback(self) -> dict:
        if self.result is None:
            return {"arrived": 0, "post_security": 0, "boarded": 0, "in_processing": 0}
        clock = self.scenario.simulation.start_time + timedelta(minutes=self.clock_minutes)
        arrived = sum(
            1
            for passenger in self.result.flow_run.result.passengers
            if passenger.arrival_time <= clock
        )
        post_security = sum(
            1
            for passenger in self.result.flow_run.result.passengers
            if passenger.waiting_area_entered is not None
            and passenger.waiting_area_entered <= clock
        )
        boarded = sum(
            1
            for passenger in self.result.boarding.passengers
            if passenger.boarded_at is not None and passenger.boarded_at <= clock
        )
        return {
            "arrived": arrived,
            "post_security": post_security,
            "boarded": boarded,
            "in_processing": max(arrived - post_security, 0),
        }

    def _bottleneck(self) -> dict | None:
        """Metric-based bottleneck hint, in documented priority order."""
        if self.result is None:
            return None
        flow = self.result.flow_run.summary
        flight = self.result.summary
        if flight["gates"]["unallocated_flights"]:
            return {
                "area": "gates",
                "reason": f"{len(flight['gates']['unallocated_flights'])} flights had no free gate",
                "metric": "unallocated_flights",
                "value": len(flight["gates"]["unallocated_flights"]),
            }
        outcomes = flight["passengers"]["outcomes"]
        if outcomes["no_seat"] > 0:
            return {
                "area": "seats",
                "reason": f"{outcomes['no_seat']} eligible passengers found no seat",
                "metric": "no_seat_passengers",
                "value": outcomes["no_seat"],
            }
        if flow["waiting_area"]["blocked_at_horizon"] > 0:
            return {
                "area": "waiting_area",
                "reason": (
                    f"{flow['waiting_area']['blocked_at_horizon']} passengers were blocked "
                    "waiting for post-security space"
                ),
                "metric": "blocked_at_horizon",
                "value": flow["waiting_area"]["blocked_at_horizon"],
            }
        best = None
        for facility_type in ("check_in_counter", "security_lane"):
            mean_wait = flow["waiting_times_minutes"][
                "check_in" if facility_type == "check_in_counter" else "security"
            ]["mean"]
            # Treat sub-30-second means as measurement noise, not a bottleneck.
            if mean_wait is None or mean_wait < 0.5:
                continue
            if best is None or mean_wait > best[1]:
                best = (facility_type, mean_wait)
        if best is not None:
            name = "check-in" if best[0] == "check_in_counter" else "security"
            return {
                "area": best[0],
                "reason": f"highest mean {name} wait: {best[1]:.2f} minutes",
                "metric": f"{name}_mean_wait_minutes",
                "value": best[1],
            }
        if outcomes["not_processed"] > 0:
            return {
                "area": "processing",
                "reason": f"{outcomes['not_processed']} passengers were still processing at the horizon",
                "metric": "not_processed",
                "value": outcomes["not_processed"],
            }
        return {"area": "none", "reason": "no measured bottleneck", "metric": None, "value": 0}

    def _metrics(self) -> dict | None:
        if self.result is None:
            return None
        flow = self.result.flow_run.summary
        flight = self.result.summary
        return {
            "flow": {
                "passengers": flow["passengers"],
                "completion_rates": flow["completion_rates"],
                "waiting_times_minutes": flow["waiting_times_minutes"],
                "facilities": flow["facilities"],
                "queues": flow["queues"],
                "waiting_area": flow["waiting_area"],
                "capacities": flow["capacities"],
            },
            "flights": {
                "gates": flight["gates"],
                "flight_rows": flight["flights"]["rows"],
                "load_factor": flight["flights"]["load_factor"],
                "seats_offered": flight["flights"]["seats_offered"],
                "boarded": flight["flights"]["boarded"],
                "outcomes": flight["passengers"]["outcomes"],
                "scheduled_flights": flight["schedule"]["scheduled_flights"],
                "boarding": flight["boarding"],
            },
            "end_to_end": flight["end_to_end"],
            "costs": flight["costs"],
            "flow_fingerprint": flow["flow_fingerprint"],
            "boarding_fingerprint": flight["boarding_fingerprint"],
        }

    def snapshot(self) -> dict:
        with self._lock:
            state = self.infrastructure.to_dict()
            return {
                "game_id": self.game_id,
                "scenario": {
                    "id": self.scenario.scenario_id,
                    "name": self.scenario.name,
                    "description": self.scenario.description,
                    "airport_code": self.infrastructure.airport.code,
                    "airport_name": self.infrastructure.airport.name,
                    "start_time": self.scenario.simulation.start_time.isoformat(),
                    "duration_hours": self.scenario.simulation.duration_hours,
                },
                "status": self.status,
                "clock_minutes": self.clock_minutes,
                "economy": state["economy"],
                "facilities": self._facility_rows(state),
                "catalog": self._catalog_rows(),
                "metrics": self._metrics(),
                "bottleneck": self._bottleneck(),
                "playback": self._playback(),
                "baseline": self.baseline_snapshot,
                "actions_log": self.actions_log[-10:],
            }

    # -- actions ------------------------------------------------------------

    def _invalidate_result(self) -> None:
        self.result = None
        self.status = "ready"
        self.clock_minutes = 0

    def construct(self, facility_type: FacilityType, units: int) -> dict:
        with self._lock:
            try:
                receipt = self.infrastructure.construct(facility_type, units)
            except InfrastructureError as exc:
                raise GameError(str(exc)) from exc
            self._invalidate_result()
            entry = {
                "action": "construct",
                "facility_type": facility_type.value,
                "units": units,
                "capex": receipt.capex,
            }
            self.actions_log.append(entry)
            return entry

    def upgrade(self, facility_id: str) -> dict:
        with self._lock:
            try:
                receipt = self.infrastructure.upgrade(facility_id)
            except InfrastructureError as exc:
                raise GameError(str(exc)) from exc
            self._invalidate_result()
            entry = {
                "action": "upgrade",
                "facility_id": facility_id,
                "capex": receipt.capex,
            }
            self.actions_log.append(entry)
            return entry

    def preview_construct(self, facility_type: FacilityType, units: int) -> dict:
        with self._lock:
            spec = self.catalog.spec(facility_type)
            expected = float(spec.construction_cost_per_unit) * units
            clone = AirportInfrastructure.from_dict(
                self.infrastructure.to_dict(), catalog=self.catalog
            )
            try:
                receipt = clone.construct(facility_type, units)
            except InfrastructureError as exc:
                return {
                    "valid": False,
                    "error": str(exc),
                    "facility_type": facility_type.value,
                    "units": units,
                    "capex": expected,
                    "available_budget": self.infrastructure.economy.available_budget,
                    "available_budget_after": None,
                }
            return {
                "valid": True,
                "error": None,
                "facility_type": facility_type.value,
                "units": units,
                "capex": receipt.capex,
                "available_budget": self.infrastructure.economy.available_budget,
                "available_budget_after": receipt.available_budget_after,
                "operating_cost_per_hour_after": receipt.operating_cost_per_hour_after,
            }

    def simulate(self, action: str, minutes: int = 15) -> dict:
        with self._lock:
            if action == "start":
                if self.status == "running":
                    raise GameError("simulation is already running")
                if self.status == "paused":
                    raise GameError("resume the paused simulation instead of starting again")
                if self.result is None:
                    self._compute()
                self.status = "running"
                self.clock_minutes = 0
            elif action == "pause":
                if self.status != "running":
                    raise GameError("only a running simulation can be paused")
                self.status = "paused"
            elif action == "resume":
                if self.status != "paused":
                    raise GameError("only a paused simulation can be resumed")
                self.status = "running"
            elif action == "advance":
                if self.status != "running":
                    raise GameError("advance requires a running simulation")
                duration = int(self.scenario.simulation.duration_hours * 60)
                self.clock_minutes = min(self.clock_minutes + minutes, duration)
                if self.clock_minutes >= duration:
                    self.status = "completed"
            elif action == "reset":
                self.infrastructure = AirportInfrastructure.from_dict(
                    self.initial_state, catalog=self.catalog
                )
                self.result = None
                self.status = "ready"
                self.clock_minutes = 0
                self.actions_log.append({"action": "reset"})
            else:  # pragma: no cover - request model restricts values
                raise GameError(f"unknown simulation action: {action}")
            return self.snapshot()

    def _compute(self) -> None:
        try:
            flow_run = run_flow(
                self.scenario,
                network=self.network,
                catalog=self.catalog,
                infrastructure=self.infrastructure,
            )
            self.result = run_flights(
                self.scenario,
                network=self.network,
                catalog=self.catalog,
                flow_run=flow_run,
            )
        except (FlowError, FlightScheduleError, InfrastructureError, ScenarioValidationError) as exc:
            raise GameError(f"simulation failed: {exc}") from exc


class GameSessionManager:
    """In-memory session registry with WebSocket subscriber queues."""

    def __init__(self, scenario_dir: Path | None = None):
        self.scenario_dir = Path(scenario_dir or SCENARIO_DIR)
        self.catalog = FacilityCatalog.load()
        self.network = AirportNetwork.load()
        self._sessions: dict[str, GameSession] = {}
        self._lock = threading.RLock()
        self._subscribers: dict[str, set] = {}

    def list_scenarios(self) -> list[dict]:
        scenarios = []
        for scenario_id in PLAYABLE_SCENARIOS:
            path = self.scenario_dir / f"{scenario_id}.json"
            if not path.is_file():
                continue
            scenario = Scenario.load(path)
            scenarios.append(
                {
                    "id": scenario.scenario_id,
                    "name": scenario.name,
                    "description": scenario.description,
                    "airport_code": (
                        scenario.infrastructure.airport.code
                        if scenario.infrastructure
                        else None
                    ),
                    "duration_hours": scenario.simulation.duration_hours,
                    "starting_capital_inr": (
                        scenario.infrastructure.starting_capital_inr
                        if scenario.infrastructure
                        else None
                    ),
                    "initial_facilities": (
                        [
                            {
                                "facility_type": seed.facility_type.value,
                                "units": seed.units,
                            }
                            for seed in scenario.infrastructure.initial_facilities
                        ]
                        if scenario.infrastructure
                        else []
                    ),
                    "flights": (
                        [
                            {
                                "flight_id": flight.flight_id,
                                "destination": flight.destination,
                                "scheduled_departure": flight.scheduled_departure.isoformat(),
                                "seat_capacity": flight.seat_capacity,
                            }
                            for flight in scenario.flights.flights
                        ]
                        if scenario.flights
                        else []
                    ),
                }
            )
        return scenarios

    def create(self, scenario_id: str) -> GameSession:
        if scenario_id not in PLAYABLE_SCENARIOS:
            raise GameError(f"unknown scenario: {scenario_id!r}")
        path = self.scenario_dir / f"{scenario_id}.json"
        if not path.is_file():
            raise GameError(f"scenario file not found: {scenario_id}")
        scenario = Scenario.load(path)
        if scenario.flights is None or scenario.flow is None:
            raise GameError(f"scenario {scenario_id!r} is not playable")
        session = GameSession(
            game_id=uuid.uuid4().hex,
            scenario=scenario,
            catalog=self.catalog,
            network=self.network,
        )
        with self._lock:
            self._sessions[session.game_id] = session
        return session

    def get(self, game_id: str) -> GameSession:
        with self._lock:
            session = self._sessions.get(game_id)
        if session is None:
            raise GameNotFound(f"game not found: {game_id}")
        return session

    def snapshot(self, game_id: str) -> dict:
        return self.get(game_id).snapshot()

    def subscribe(self, game_id: str):
        session = self.get(game_id)
        import asyncio

        queue: asyncio.Queue = asyncio.Queue(maxsize=32)
        with self._lock:
            self._subscribers.setdefault(session.game_id, set()).add(queue)
        return queue

    def unsubscribe(self, game_id: str, queue) -> None:
        with self._lock:
            subscribers = self._subscribers.get(game_id)
            if subscribers is not None:
                subscribers.discard(queue)
                if not subscribers:
                    self._subscribers.pop(game_id, None)

    async def broadcast(self, game_id: str, snapshot: dict) -> None:
        with self._lock:
            queues = list(self._subscribers.get(game_id, ()))
        for queue in queues:
            try:
                queue.put_nowait(snapshot)
            except Exception:  # full queue: skip this update, client can poll
                pass
