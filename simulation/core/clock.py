"""A simulation clock that is independent of the computer's real-world clock."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum


class ClockError(ValueError):
    """Raised when a clock operation is invalid for its current state."""


class ClockState(str, Enum):
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"


@dataclass(frozen=True, slots=True)
class ClockConfig:
    """Immutable clock configuration.

    ``duration_minutes`` is expressed in whole minutes so that step arithmetic is
    exact and deterministic. The time step must divide the duration exactly.
    """

    start_time: datetime
    duration_minutes: int
    step_minutes: int

    def __post_init__(self):
        if not isinstance(self.start_time, datetime):
            raise ClockError("start_time must be a datetime")
        if self.start_time.tzinfo is None or self.start_time.utcoffset() is None:
            raise ClockError("start_time must be timezone-aware")
        if not isinstance(self.duration_minutes, int) or self.duration_minutes <= 0:
            raise ClockError("duration_minutes must be a positive integer")
        if not isinstance(self.step_minutes, int) or self.step_minutes <= 0:
            raise ClockError("step_minutes must be a positive integer")
        if self.duration_minutes % self.step_minutes != 0:
            raise ClockError("step_minutes must divide duration_minutes exactly")

    @property
    def total_steps(self) -> int:
        return self.duration_minutes // self.step_minutes

    @property
    def end_time(self) -> datetime:
        return self.start_time + timedelta(minutes=self.duration_minutes)


@dataclass(frozen=True, slots=True)
class SimulationStep:
    """One deterministic time step."""

    index: int
    start: datetime
    end: datetime

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


class SimulationClock:
    """A serialisable clock with pause/resume/reset and deterministic stepping."""

    def __init__(self, config: ClockConfig):
        if not isinstance(config, ClockConfig):
            raise ClockError("config must be a ClockConfig")
        self._config = config
        self._elapsed_steps = 0
        self._state = ClockState.RUNNING

    @property
    def config(self) -> ClockConfig:
        return self._config

    @property
    def state(self) -> ClockState:
        return self._state

    @property
    def elapsed_steps(self) -> int:
        return self._elapsed_steps

    @property
    def total_steps(self) -> int:
        return self._config.total_steps

    @property
    def start_time(self) -> datetime:
        return self._config.start_time

    @property
    def end_time(self) -> datetime:
        return self._config.end_time

    @property
    def current_time(self) -> datetime:
        return self._config.start_time + timedelta(
            minutes=self._elapsed_steps * self._config.step_minutes
        )

    @property
    def is_complete(self) -> bool:
        return self._elapsed_steps >= self._config.total_steps

    def advance(self, steps: int = 1) -> datetime:
        """Advance by ``steps`` and return the new current time."""
        if not isinstance(steps, int) or steps < 1:
            raise ClockError("steps must be a positive integer")
        if self._state is ClockState.PAUSED:
            raise ClockError("cannot advance a paused clock; call resume() first")
        if self.is_complete:
            raise ClockError("cannot advance a finished clock; call reset() first")

        self._elapsed_steps = min(self._elapsed_steps + steps, self.total_steps)
        if self.is_complete:
            self._state = ClockState.FINISHED
        return self.current_time

    def pause(self) -> None:
        if self.is_complete:
            raise ClockError("cannot pause a finished clock")
        self._state = ClockState.PAUSED

    def resume(self) -> None:
        if self._state is not ClockState.PAUSED:
            raise ClockError("clock is not paused")
        self._state = ClockState.RUNNING

    def reset(self) -> None:
        self._elapsed_steps = 0
        self._state = ClockState.RUNNING

    def iter_steps(self):
        """Yield remaining steps in ascending order, advancing the clock."""
        while not self.is_complete:
            if self._state is ClockState.PAUSED:
                raise ClockError("cannot iterate steps while the clock is paused")
            start = self.current_time
            index = self._elapsed_steps
            self.advance()
            yield SimulationStep(index=index, start=start, end=self.current_time)

    def to_dict(self) -> dict:
        return {
            "start_time": self._config.start_time.isoformat(),
            "duration_minutes": self._config.duration_minutes,
            "step_minutes": self._config.step_minutes,
            "elapsed_steps": self._elapsed_steps,
            "state": self._state.value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SimulationClock":
        try:
            config = ClockConfig(
                start_time=datetime.fromisoformat(data["start_time"]),
                duration_minutes=int(data["duration_minutes"]),
                step_minutes=int(data["step_minutes"]),
            )
            elapsed = int(data.get("elapsed_steps", 0))
            state = ClockState(data.get("state", ClockState.RUNNING.value))
        except (KeyError, TypeError, ValueError) as exc:
            raise ClockError(f"invalid serialized clock: {exc}") from exc
        if not 0 <= elapsed <= config.total_steps:
            raise ClockError("elapsed_steps is outside the configured duration")

        clock = cls(config)
        clock._elapsed_steps = elapsed
        if state is ClockState.PAUSED and elapsed >= config.total_steps:
            raise ClockError("a finished clock cannot be restored as paused")
        clock._state = state
        if elapsed >= config.total_steps:
            clock._state = ClockState.FINISHED
        return clock

    @staticmethod
    def utc(*, year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
        """Convenience constructor for a UTC datetime (explicit, not wall-clock)."""
        return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
