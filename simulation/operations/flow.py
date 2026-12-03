"""Event-driven airport passenger processing.

Passengers arrive, queue FIFO for required stages, receive service on a finite
number of channels, and end in the post-security waiting area. Queue discipline
is FIFO with deterministic tie-breaking by event time, event priority and
insertion order (Milestone 2's ``EventQueue``).

Capacity mapping
----------------
Each operational Milestone 3 facility unit is one service channel. A channel's
mean service time is ``60 / facility.capacity`` minutes, so the facility's
declared capacity (passengers per hour) is authoritative. Configuration chooses
only the service-time variability.

Post-security waiting area
--------------------------
The area is finite storage (Milestone 3 storage capacity). A passenger whose
security service completes while the area is full is placed in an explicit
``BLOCKED_UPSTREAM`` FIFO queue: the service channel is released, the passenger
is not inside the area, and a blocking event is counted. This prevents the
simulation from treating the waiting area as unlimited while avoiding a
deadlock, because Milestone 4 has no flight departures to free space.

No boarding, gate assignment or departure exists in Milestone 4.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from simulation.core.events import EventQueue
from simulation.infrastructure.facilities import FacilityType
from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.arrivals import AirportArrival, ArrivalBuildResult
from simulation.operations.flow_config import (
    FlowConfig,
    FlowError,
    ServiceDistribution,
)
from simulation.operations.random import FlowRandomStreams
from simulation.passengers.models import Passenger


class ProcessingState(str, Enum):
    AWAITING_PROCESSING = "awaiting_processing"
    CHECK_IN_QUEUE = "check_in_queue"
    CHECK_IN_SERVICE = "check_in_service"
    SECURITY_QUEUE = "security_queue"
    SECURITY_SERVICE = "security_service"
    WAITING_AREA = "waiting_area"
    BLOCKED_UPSTREAM = "blocked_upstream"
    COMPLETED = "completed"
    UNRESOLVED = "unresolved"


SERVICE_STATES = {ProcessingState.CHECK_IN_SERVICE, ProcessingState.SECURITY_SERVICE}
QUEUE_STATES = {ProcessingState.CHECK_IN_QUEUE, ProcessingState.SECURITY_QUEUE}
TERMINAL_STATES = {ProcessingState.WAITING_AREA, ProcessingState.COMPLETED}

_EVENT_ARRIVAL = 0
_EVENT_CHECK_IN_COMPLETE = 1
_EVENT_SECURITY_COMPLETE = 2


def _minutes_between(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 60.0


@dataclass
class FlowPassenger:
    """One passenger's mutable processing record."""

    passenger: Passenger
    arrival_time: datetime
    requires_check_in: bool
    state: ProcessingState = ProcessingState.AWAITING_PROCESSING
    check_in_queue_entered: datetime | None = None
    check_in_service_started: datetime | None = None
    check_in_service_completed: datetime | None = None
    check_in_channel: str | None = None
    check_in_wait_minutes: float | None = None
    check_in_service_minutes: float | None = None
    security_queue_entered: datetime | None = None
    security_service_started: datetime | None = None
    security_service_completed: datetime | None = None
    security_channel: str | None = None
    security_wait_minutes: float | None = None
    security_service_minutes: float | None = None
    waiting_area_entered: datetime | None = None
    blocked_since: datetime | None = None
    blocked_minutes: float | None = None
    unresolved_stage: str | None = None

    @property
    def passenger_id(self) -> str:
        return self.passenger.passenger_id

    @property
    def total_processing_minutes(self) -> float | None:
        if self.waiting_area_entered is None:
            return None
        return round(_minutes_between(self.waiting_area_entered, self.arrival_time), 3)

    def to_record(self) -> dict[str, object]:
        return {
            "passenger_id": self.passenger_id,
            "origin": self.passenger.origin,
            "destination": self.passenger.destination,
            "category": self.passenger.category.value,
            "baggage_required": self.passenger.baggage_required,
            "arrival_time": self.arrival_time.isoformat(),
            "requires_check_in": self.requires_check_in,
            "final_state": self.state.value,
            "unresolved_stage": self.unresolved_stage or "",
            "check_in_queue_entered": (
                self.check_in_queue_entered.isoformat()
                if self.check_in_queue_entered
                else ""
            ),
            "check_in_service_started": (
                self.check_in_service_started.isoformat()
                if self.check_in_service_started
                else ""
            ),
            "check_in_service_completed": (
                self.check_in_service_completed.isoformat()
                if self.check_in_service_completed
                else ""
            ),
            "check_in_channel": self.check_in_channel or "",
            "check_in_wait_minutes": (
                round(self.check_in_wait_minutes, 3)
                if self.check_in_wait_minutes is not None
                else ""
            ),
            "check_in_service_minutes": (
                round(self.check_in_service_minutes, 3)
                if self.check_in_service_minutes is not None
                else ""
            ),
            "security_queue_entered": (
                self.security_queue_entered.isoformat()
                if self.security_queue_entered
                else ""
            ),
            "security_service_started": (
                self.security_service_started.isoformat()
                if self.security_service_started
                else ""
            ),
            "security_service_completed": (
                self.security_service_completed.isoformat()
                if self.security_service_completed
                else ""
            ),
            "security_channel": self.security_channel or "",
            "security_wait_minutes": (
                round(self.security_wait_minutes, 3)
                if self.security_wait_minutes is not None
                else ""
            ),
            "security_service_minutes": (
                round(self.security_service_minutes, 3)
                if self.security_service_minutes is not None
                else ""
            ),
            "waiting_area_entered": (
                self.waiting_area_entered.isoformat() if self.waiting_area_entered else ""
            ),
            "blocked_minutes": (
                round(self.blocked_minutes, 3)
                if self.blocked_minutes is not None
                else ""
            ),
            "total_processing_minutes": (
                self.total_processing_minutes
                if self.total_processing_minutes is not None
                else ""
            ),
        }

    def fingerprint_record(self) -> dict[str, object]:
        return {
            "passenger_id": self.passenger_id,
            "arrival_time": self.arrival_time.isoformat(),
            "requires_check_in": self.requires_check_in,
            "state": self.state.value,
            "unresolved_stage": self.unresolved_stage or "",
            "check_in_service_started": (
                self.check_in_service_started.isoformat()
                if self.check_in_service_started
                else ""
            ),
            "check_in_service_completed": (
                self.check_in_service_completed.isoformat()
                if self.check_in_service_completed
                else ""
            ),
            "security_service_started": (
                self.security_service_started.isoformat()
                if self.security_service_started
                else ""
            ),
            "security_service_completed": (
                self.security_service_completed.isoformat()
                if self.security_service_completed
                else ""
            ),
            "waiting_area_entered": (
                self.waiting_area_entered.isoformat() if self.waiting_area_entered else ""
            ),
            "blocked_minutes": (
                round(self.blocked_minutes, 3)
                if self.blocked_minutes is not None
                else ""
            ),
        }


@dataclass
class _Channel:
    facility_id: str
    capacity_per_hour: int
    busy_since: datetime | None = None
    passenger_id: str | None = None
    busy_minutes: float = 0.0

    @property
    def mean_service_minutes(self) -> float:
        return 60.0 / self.capacity_per_hour


@dataclass
class _QueueStat:
    max_length: int = 0
    length: int = 0
    area_minutes: float = 0.0
    last_change: datetime = field(default_factory=lambda: datetime.min)


@dataclass(frozen=True)
class FlowResult:
    scenario_id: str
    seed: int
    start: datetime
    end: datetime
    summary: dict
    passengers: tuple[FlowPassenger, ...]
    arrivals: ArrivalBuildResult

    @property
    def run_id(self) -> str:
        return f"{self.scenario_id}_seed{self.seed}"

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "seed": self.seed,
            "summary": self.summary,
            "passenger_fingerprint": flow_fingerprint(self.passengers),
        }


def flow_fingerprint(passengers: tuple[FlowPassenger, ...]) -> str:
    payload = json.dumps(
        [
            passenger.fingerprint_record()
            for passenger in sorted(passengers, key=lambda item: item.passenger_id)
        ],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AirportFlowSimulator:
    """Deterministic processing of arrivals through the airport terminal."""

    def __init__(
        self,
        infrastructure: AirportInfrastructure,
        arrivals: tuple[AirportArrival, ...],
        config: FlowConfig,
        start: datetime,
        end: datetime,
        seed: int,
        arrival_build: ArrivalBuildResult | None = None,
        scenario_id: str = "flow",
    ):
        if not isinstance(infrastructure, AirportInfrastructure):
            raise FlowError("infrastructure must be an AirportInfrastructure")
        if not isinstance(config, FlowConfig):
            raise FlowError("config must be a FlowConfig")
        for label, value in (("start", start), ("end", end)):
            if not isinstance(value, datetime):
                raise FlowError(f"{label} must be a datetime")
            if value.tzinfo is None or value.utcoffset() is None:
                raise FlowError(f"{label} must be timezone-aware")
        if end <= start:
            raise FlowError("end must be after start")

        seen: set[str] = set()
        for item in arrivals:
            if not isinstance(item, AirportArrival):
                raise FlowError("arrivals must be AirportArrival records")
            if item.passenger.passenger_id in seen:
                raise FlowError(
                    f"duplicate arrival passenger: {item.passenger.passenger_id}"
                )
            seen.add(item.passenger.passenger_id)
            if not start <= item.arrival_time < end:
                raise FlowError("arrival time is outside the simulation horizon")

        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise FlowError("scenario_id must be a non-empty string")
        self._scenario_id = scenario_id
        self._infrastructure = infrastructure
        self._config = config
        self._start = start
        self._end = end
        self._seed = seed
        self._arrivals_build = arrival_build
        self._streams = FlowRandomStreams.from_seed(seed)
        self._events = EventQueue()
        self._now = start
        self._finished = False
        self._waiting_capacity = infrastructure.state.capacity(FacilityType.WAITING_AREA)

        self._channels: dict[FacilityType, list[_Channel]] = {
            FacilityType.CHECK_IN_COUNTER: self._build_channels(
                FacilityType.CHECK_IN_COUNTER
            ),
            FacilityType.SECURITY_LANE: self._build_channels(FacilityType.SECURITY_LANE),
        }
        self._validate_required_capacity()

        self._queues: dict[FacilityType, deque[FlowPassenger]] = {
            FacilityType.CHECK_IN_COUNTER: deque(),
            FacilityType.SECURITY_LANE: deque(),
        }
        self._queue_stats: dict[FacilityType, _QueueStat] = {
            facility_type: _QueueStat(last_change=start)
            for facility_type in (
                FacilityType.CHECK_IN_COUNTER,
                FacilityType.SECURITY_LANE,
            )
        }

        self._flow_passengers: dict[str, FlowPassenger] = {}
        ordered = sorted(
            arrivals, key=lambda item: (item.arrival_time, item.passenger.passenger_id)
        )
        for item in ordered:
            flow_passenger = FlowPassenger(
                passenger=item.passenger,
                arrival_time=item.arrival_time,
                requires_check_in=False,
            )
            self._flow_passengers[flow_passenger.passenger_id] = flow_passenger
            self._events.push(
                item.arrival_time,
                ("arrival", flow_passenger),
                priority=_EVENT_ARRIVAL,
            )

        self._area: dict[str, FlowPassenger] = {}
        self._blocked: deque[FlowPassenger] = deque()
        self._max_area_occupancy = 0
        self._blocking_events = 0
        self._completed_without_area = 0

    # -- construction helpers ------------------------------------------------

    def _build_channels(self, facility_type: FacilityType) -> list[_Channel]:
        return [
            _Channel(
                facility_id=facility.facility_id,
                capacity_per_hour=facility.capacity,
            )
            for facility in self._infrastructure.state.facilities_of_type(facility_type)
            if facility.is_operational
        ]

    def _validate_required_capacity(self) -> None:
        config = self._config
        check_in_possible = (
            config.check_in_probability > 0 or config.check_in_if_baggage
        )
        if check_in_possible and not self._channels[FacilityType.CHECK_IN_COUNTER]:
            raise FlowError(
                "check-in is required by the scenario but the airport has no "
                "operational check-in counter"
            )
        if config.security_required and not self._channels[FacilityType.SECURITY_LANE]:
            raise FlowError(
                "security is required by the scenario but the airport has no "
                "operational security lane"
            )

    # -- public properties ---------------------------------------------------

    @property
    def now(self) -> datetime:
        return self._now

    @property
    def horizon_minutes(self) -> float:
        return _minutes_between(self._end, self._start)

    @property
    def passengers(self) -> tuple[FlowPassenger, ...]:
        return tuple(
            sorted(self._flow_passengers.values(), key=lambda item: item.passenger_id)
        )

    @property
    def waiting_area_capacity(self) -> int:
        return self._waiting_capacity

    @property
    def max_waiting_area_occupancy(self) -> int:
        return self._max_area_occupancy

    @property
    def blocking_events(self) -> int:
        return self._blocking_events

    def queue_summary(self) -> dict:
        self._flush_queue_stats()
        return {
            facility_type.value: {
                "max_length": stat.max_length,
                "mean_length": round(stat.area_minutes / self.horizon_minutes, 3),
                "final_length": stat.length,
            }
            for facility_type, stat in self._queue_stats.items()
        }

    def facility_summary(self) -> dict:
        summary = {}
        for facility_type, channels in self._channels.items():
            self._flush_channel_busy_minutes(channels)
            units = len(channels)
            available_minutes = units * self.horizon_minutes
            busy_minutes = round(sum(channel.busy_minutes for channel in channels), 3)
            summary[facility_type.value] = {
                "units": units,
                "capacity_per_hour": sum(
                    channel.capacity_per_hour for channel in channels
                ),
                "busy_channel_minutes": busy_minutes,
                "available_channel_minutes": round(available_minutes, 3),
                "utilisation": (
                    round(busy_minutes / available_minutes, 4)
                    if available_minutes > 0
                    else None
                ),
            }
        return summary

    def waiting_area_summary(self) -> dict:
        return {
            "capacity": self._waiting_capacity,
            "occupancy_at_horizon": len(self._area),
            "max_occupancy": self._max_area_occupancy,
            "blocking_events": self._blocking_events,
            "blocked_at_horizon": sum(
                1
                for passenger in self._flow_passengers.values()
                if passenger.unresolved_stage == ProcessingState.BLOCKED_UPSTREAM.value
            ),
            "capacity_violations": 1 if len(self._area) > self._waiting_capacity else 0,
        }

    # -- event processing ----------------------------------------------------

    def advance(self, until: datetime | None = None) -> None:
        """Process events up to ``until`` (inclusive) without finalising."""
        if self._finished:
            raise FlowError("cannot advance a finished simulation")
        target = self._end if until is None else until
        if not isinstance(target, datetime) or target.tzinfo is None:
            raise FlowError("until must be a timezone-aware datetime")
        if target <= self._start or target > self._end:
            raise FlowError("until must be inside the simulation horizon")

        while self._events and self._events.peek().time <= target:
            event = self._events.pop()
            self._now = event.time
            kind, flow_passenger = event.payload
            if kind == "arrival":
                self._handle_arrival(flow_passenger)
            elif kind == "check_in_complete":
                self._handle_check_in_complete(flow_passenger)
            elif kind == "security_complete":
                self._handle_security_complete(flow_passenger)
            else:  # pragma: no cover - defensive
                raise FlowError(f"unknown event kind: {kind}")
        if target > self._now:
            self._now = target

    def run(self) -> FlowResult:
        if self._finished:
            raise FlowError("simulation has already run")
        self.advance(self._end)
        self._finalise()
        self._finished = True
        return self._build_result()

    def release_waiting_area(self, passenger_ids: tuple[str, ...] | list[str]) -> tuple[str, ...]:
        """Release passengers from the post-security area (used by later flight logic).

        Frees storage and admits blocked passengers in FIFO order. Milestone 4
        scenarios never call this, so their areas only fill.
        """
        released: list[str] = []
        for passenger_id in sorted(set(passenger_ids)):
            flow_passenger = self._area.pop(passenger_id, None)
            if flow_passenger is None:
                continue
            flow_passenger.state = ProcessingState.COMPLETED
            released.append(passenger_id)
        self._admit_blocked()
        return tuple(released)

    # -- handlers ------------------------------------------------------------

    def _handle_arrival(self, flow_passenger: FlowPassenger) -> None:
        flow_passenger.state = ProcessingState.AWAITING_PROCESSING
        # Always consume one requirement draw per admitted passenger so the
        # stream stays aligned regardless of the probability configuration.
        draw = float(self._streams.requirements.random())
        probability = float(self._config.check_in_probability)
        requires_check_in = (
            draw < probability
            or (
                self._config.check_in_if_baggage
                and flow_passenger.passenger.baggage_required
            )
        )
        flow_passenger.requires_check_in = requires_check_in
        if requires_check_in:
            self._enqueue(FacilityType.CHECK_IN_COUNTER, flow_passenger)
        elif self._config.security_required:
            self._enqueue(FacilityType.SECURITY_LANE, flow_passenger)
        else:
            self._try_admit_to_area(flow_passenger)

    def _handle_check_in_complete(self, flow_passenger: FlowPassenger) -> None:
        flow_passenger.check_in_service_completed = self._now
        self._free_channel(
            FacilityType.CHECK_IN_COUNTER, flow_passenger.check_in_channel
        )
        if self._config.security_required:
            self._enqueue(FacilityType.SECURITY_LANE, flow_passenger)
        else:
            self._try_admit_to_area(flow_passenger)
        self._dispatch(FacilityType.CHECK_IN_COUNTER)

    def _handle_security_complete(self, flow_passenger: FlowPassenger) -> None:
        flow_passenger.security_service_completed = self._now
        self._free_channel(FacilityType.SECURITY_LANE, flow_passenger.security_channel)
        self._try_admit_to_area(flow_passenger)
        self._dispatch(FacilityType.SECURITY_LANE)

    # -- queueing ------------------------------------------------------------

    def _enqueue(self, facility_type: FacilityType, flow_passenger: FlowPassenger) -> None:
        now = self._now
        if facility_type is FacilityType.CHECK_IN_COUNTER:
            flow_passenger.state = ProcessingState.CHECK_IN_QUEUE
            flow_passenger.check_in_queue_entered = now
        else:
            flow_passenger.state = ProcessingState.SECURITY_QUEUE
            flow_passenger.security_queue_entered = now
        self._queues[facility_type].append(flow_passenger)
        self._dispatch(facility_type)

    def _dispatch(self, facility_type: FacilityType) -> None:
        queue = self._queues[facility_type]
        while queue:
            channel = self._next_free_channel(facility_type)
            if channel is None:
                break
            flow_passenger = queue.popleft()
            self._record_queue_change(facility_type)
            self._start_service(facility_type, channel, flow_passenger)
        self._record_queue_change(facility_type)

    def _next_free_channel(self, facility_type: FacilityType) -> _Channel | None:
        for channel in self._channels[facility_type]:
            if channel.busy_since is None:
                return channel
        return None

    def _start_service(
        self,
        facility_type: FacilityType,
        channel: _Channel,
        flow_passenger: FlowPassenger,
    ) -> None:
        now = self._now
        channel.busy_since = now
        channel.passenger_id = flow_passenger.passenger_id
        mean_minutes = channel.mean_service_minutes
        duration = self._sample_service_minutes(facility_type, mean_minutes)
        completion = now + timedelta(minutes=duration)

        if facility_type is FacilityType.CHECK_IN_COUNTER:
            flow_passenger.state = ProcessingState.CHECK_IN_SERVICE
            flow_passenger.check_in_service_started = now
            flow_passenger.check_in_channel = channel.facility_id
            flow_passenger.check_in_service_minutes = duration
            if flow_passenger.check_in_queue_entered is not None:
                flow_passenger.check_in_wait_minutes = _minutes_between(
                    now, flow_passenger.check_in_queue_entered
                )
            self._events.push(
                completion,
                ("check_in_complete", flow_passenger),
                priority=_EVENT_CHECK_IN_COMPLETE,
            )
        else:
            flow_passenger.state = ProcessingState.SECURITY_SERVICE
            flow_passenger.security_service_started = now
            flow_passenger.security_channel = channel.facility_id
            flow_passenger.security_service_minutes = duration
            if flow_passenger.security_queue_entered is not None:
                flow_passenger.security_wait_minutes = _minutes_between(
                    now, flow_passenger.security_queue_entered
                )
            self._events.push(
                completion,
                ("security_complete", flow_passenger),
                priority=_EVENT_SECURITY_COMPLETE,
            )

    def _sample_service_minutes(
        self, facility_type: FacilityType, mean_minutes: float
    ) -> float:
        config = self._config.service_config(facility_type)
        if config.distribution is ServiceDistribution.DETERMINISTIC:
            return mean_minutes
        cv = float(config.coefficient_of_variation)
        sigma = math.sqrt(math.log(1.0 + cv * cv))
        mu = math.log(mean_minutes) - sigma * sigma / 2.0
        return float(self._streams.service.lognormal(mu, sigma))

    def _free_channel(self, facility_type: FacilityType, facility_id: str | None) -> None:
        if facility_id is None:
            return
        for channel in self._channels[facility_type]:
            if channel.facility_id == facility_id:
                if channel.busy_since is not None:
                    channel.busy_minutes += _minutes_between(self._now, channel.busy_since)
                channel.busy_since = None
                channel.passenger_id = None
                return
        raise FlowError(f"unknown channel: {facility_id}")

    def _record_queue_change(self, facility_type: FacilityType) -> None:
        stat = self._queue_stats[facility_type]
        if self._now > stat.last_change:
            stat.area_minutes += (
                _minutes_between(self._now, stat.last_change) * stat.length
            )
            stat.last_change = self._now
        stat.length = len(self._queues[facility_type])
        stat.max_length = max(stat.max_length, stat.length)

    # -- post-security area --------------------------------------------------

    def _try_admit_to_area(self, flow_passenger: FlowPassenger) -> None:
        if not self._config.waiting_area_required:
            flow_passenger.state = ProcessingState.COMPLETED
            self._completed_without_area += 1
            return
        if len(self._area) < self._waiting_capacity:
            self._admit(flow_passenger)
        else:
            flow_passenger.state = ProcessingState.BLOCKED_UPSTREAM
            flow_passenger.blocked_since = self._now
            self._blocked.append(flow_passenger)
            self._blocking_events += 1

    def _admit(self, flow_passenger: FlowPassenger) -> None:
        flow_passenger.state = ProcessingState.WAITING_AREA
        flow_passenger.waiting_area_entered = self._now
        flow_passenger.blocked_minutes = (
            _minutes_between(self._now, flow_passenger.blocked_since)
            if flow_passenger.blocked_since is not None
            else None
        )
        flow_passenger.blocked_since = None
        self._area[flow_passenger.passenger_id] = flow_passenger
        self._max_area_occupancy = max(self._max_area_occupancy, len(self._area))

    def _admit_blocked(self) -> None:
        while self._blocked and len(self._area) < self._waiting_capacity:
            self._admit(self._blocked.popleft())

    # -- finalisation --------------------------------------------------------

    def _flush_queue_stats(self) -> None:
        for stat in self._queue_stats.values():
            if self._now > stat.last_change:
                stat.area_minutes += (
                    _minutes_between(self._now, stat.last_change) * stat.length
                )
                stat.last_change = self._now

    def _flush_channel_busy_minutes(self, channels: list[_Channel]) -> None:
        for channel in channels:
            if channel.busy_since is not None:
                end = min(self._now, self._end)
                if end > channel.busy_since:
                    channel.busy_minutes += _minutes_between(end, channel.busy_since)
                channel.busy_since = end
                channel.passenger_id = None

    def _finalise(self) -> None:
        self._flush_queue_stats()
        for facility_type, channels in self._channels.items():
            self._flush_channel_busy_minutes(channels)

        for blocked in self._blocked:
            blocked.blocked_minutes = _minutes_between(self._end, blocked.blocked_since)
            blocked.blocked_since = None
        for queue in self._queues.values():
            queue.clear()
        self._blocked.clear()

        for flow_passenger in self._flow_passengers.values():
            if flow_passenger.state in TERMINAL_STATES:
                continue
            flow_passenger.unresolved_stage = flow_passenger.state.value
            if (
                flow_passenger.state is ProcessingState.AWAITING_PROCESSING
                and flow_passenger.arrival_time >= self._end
            ):
                flow_passenger.unresolved_stage = "not_admitted"
            flow_passenger.state = ProcessingState.UNRESOLVED

    def _build_result(self) -> FlowResult:
        from simulation.operations.metrics import build_flow_summary

        passengers = self.passengers
        summary = build_flow_summary(
            simulator=self,
            passengers=passengers,
            config=self._config,
            infrastructure=self._infrastructure,
            start=self._start,
            end=self._end,
            seed=self._seed,
            scenario_id=self._scenario_id,
            arrivals=self._arrivals_build,
            completed_without_area=self._completed_without_area,
        )
        return FlowResult(
            scenario_id=self._scenario_id,
            seed=self._seed,
            start=self._start,
            end=self._end,
            summary=summary,
            passengers=passengers,
            arrivals=self._arrivals_build
            or ArrivalBuildResult((), 0, 0, 0, 0, 0),
        )


def state_counts(passengers: tuple[FlowPassenger, ...]) -> dict[str, int]:
    counts = Counter(passenger.state.value for passenger in passengers)
    return {state.value: counts.get(state.value, 0) for state in ProcessingState}
