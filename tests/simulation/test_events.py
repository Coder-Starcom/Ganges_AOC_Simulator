from datetime import datetime, timezone

import pytest

from simulation.core.events import EventError, EventQueue

T0 = datetime(2026, 6, 1, tzinfo=timezone.utc)


def test_events_are_ordered_by_time_then_priority_then_insertion():
    queue = EventQueue()
    queue.push(T0, "late", priority=0)
    queue.push(T0, "emergency", priority=-1)
    queue.push(T0, "same-priority-first", priority=0)
    queue.push(T0, "same-priority-second", priority=0)
    queue.push(T0.replace(hour=1), "later", priority=-99)

    order = [queue.pop().payload for _ in range(len(queue))]
    assert order == [
        "emergency",
        "late",
        "same-priority-first",
        "same-priority-second",
        "later",
    ]


def test_peek_does_not_remove_and_length_updates():
    queue = EventQueue()
    queue.push(T0, "a")
    assert len(queue) == 1
    assert queue.peek().payload == "a"
    assert len(queue) == 1
    assert queue.pop().payload == "a"
    assert len(queue) == 0
    assert not queue
    with pytest.raises(EventError):
        queue.pop()
    with pytest.raises(EventError):
        queue.peek()


def test_naive_event_time_is_rejected():
    queue = EventQueue()
    with pytest.raises(EventError):
        queue.push(datetime(2026, 6, 1))


def test_clear_resets_sequence_for_reproducibility():
    queue = EventQueue()
    first = queue.push(T0, "a")
    queue.clear()
    second = queue.push(T0, "b")
    assert first.sequence == 0
    assert second.sequence == 0
