"""Deterministic event ordering for event-driven simulation stages."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


class EventError(ValueError):
    """Raised for invalid event scheduling."""


@dataclass(frozen=True, slots=True)
class ScheduledEvent:
    time: datetime
    priority: int
    sequence: int
    payload: Any = field(compare=False)


class EventQueue:
    """Priority queue ordered by ``(time, priority, insertion sequence)``.

    The insertion sequence guarantees a stable order for events that share a
    timestamp and priority, which keeps simulation runs reproducible.
    """

    def __init__(self):
        self._heap: list[tuple[datetime, int, int, Any]] = []
        self._sequence = 0

    def push(self, time: datetime, payload: Any = None, priority: int = 0) -> ScheduledEvent:
        if not isinstance(time, datetime):
            raise EventError("event time must be a datetime")
        if time.tzinfo is None or time.utcoffset() is None:
            raise EventError("event time must be timezone-aware")
        if not isinstance(priority, int):
            raise EventError("event priority must be an integer")
        event = ScheduledEvent(
            time=time, priority=priority, sequence=self._sequence, payload=payload
        )
        heapq.heappush(self._heap, (time, priority, self._sequence, payload))
        self._sequence += 1
        return event

    def pop(self) -> ScheduledEvent:
        if not self._heap:
            raise EventError("cannot pop from an empty event queue")
        time, priority, sequence, payload = heapq.heappop(self._heap)
        return ScheduledEvent(
            time=time, priority=priority, sequence=sequence, payload=payload
        )

    def peek(self) -> ScheduledEvent:
        if not self._heap:
            raise EventError("cannot peek an empty event queue")
        time, priority, sequence, payload = self._heap[0]
        return ScheduledEvent(
            time=time, priority=priority, sequence=sequence, payload=payload
        )

    def __len__(self) -> int:
        return len(self._heap)

    def __bool__(self) -> bool:
        return bool(self._heap)

    def clear(self) -> None:
        self._heap.clear()
        self._sequence = 0
