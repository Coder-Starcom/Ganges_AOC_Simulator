from datetime import datetime, timedelta, timezone

import pytest

from simulation.core.clock import (
    ClockConfig,
    ClockError,
    ClockState,
    SimulationClock,
)


def make_clock(start=datetime(2026, 6, 1, tzinfo=timezone.utc), duration=120, step=15):
    return SimulationClock(ClockConfig(start_time=start, duration_minutes=duration, step_minutes=step))


def test_clock_starts_at_configured_time_not_wall_clock():
    start = datetime(1999, 1, 1, 8, 30, tzinfo=timezone.utc)
    clock = make_clock(start=start)
    assert clock.current_time == start
    assert clock.start_time == start
    assert clock.end_time == datetime(1999, 1, 1, 10, 30, tzinfo=timezone.utc)
    assert clock.state is ClockState.RUNNING


def test_clock_advances_exactly_and_completes():
    clock = make_clock()
    assert clock.advance() == datetime(2026, 6, 1, 0, 15, tzinfo=timezone.utc)
    assert clock.elapsed_steps == 1
    assert clock.advance(3) == datetime(2026, 6, 1, 1, 0, tzinfo=timezone.utc)
    assert clock.elapsed_steps == 4
    assert not clock.is_complete
    clock.advance(4)
    assert clock.is_complete
    assert clock.state is ClockState.FINISHED
    with pytest.raises(ClockError):
        clock.advance()


def test_pause_resume_and_paused_advance_rejected():
    clock = make_clock()
    clock.pause()
    assert clock.state is ClockState.PAUSED
    with pytest.raises(ClockError):
        clock.advance()
    clock.resume()
    assert clock.state is ClockState.RUNNING
    clock.advance()
    assert clock.elapsed_steps == 1
    with pytest.raises(ClockError):
        clock.resume()


def test_reset_restores_initial_state():
    clock = make_clock()
    clock.advance(5)
    clock.pause()
    clock.reset()
    assert clock.elapsed_steps == 0
    assert clock.current_time == clock.start_time
    assert clock.state is ClockState.RUNNING


def test_iter_steps_is_ordered_and_covers_whole_window():
    clock = make_clock()
    steps = list(clock.iter_steps())
    assert len(steps) == 8
    assert [step.index for step in steps] == list(range(8))
    assert steps[0].start == clock.start_time
    assert steps[-1].end == clock.end_time
    for first, second in zip(steps, steps[1:]):
        assert first.end == second.start
        assert first.duration_minutes == 15
    assert clock.state is ClockState.FINISHED


def test_clock_serialization_roundtrip_preserves_state():
    clock = make_clock()
    clock.advance(3)
    clock.pause()
    restored = SimulationClock.from_dict(clock.to_dict())
    assert restored.current_time == clock.current_time
    assert restored.elapsed_steps == 3
    assert restored.state is ClockState.PAUSED
    restored.resume()
    restored.advance()
    assert restored.elapsed_steps == 4


def test_finished_clock_roundtrip_is_finished():
    clock = make_clock()
    clock.advance(8)
    restored = SimulationClock.from_dict(clock.to_dict())
    assert restored.is_complete
    assert restored.state is ClockState.FINISHED


@pytest.mark.parametrize(
    "kwargs",
    [
        {"start_time": datetime(2026, 1, 1), "duration_minutes": 60, "step_minutes": 10},
        {"start_time": datetime(2026, 1, 1, tzinfo=timezone.utc), "duration_minutes": 0, "step_minutes": 10},
        {"start_time": datetime(2026, 1, 1, tzinfo=timezone.utc), "duration_minutes": 60, "step_minutes": 0},
        {"start_time": datetime(2026, 1, 1, tzinfo=timezone.utc), "duration_minutes": 55, "step_minutes": 10},
    ],
)
def test_invalid_clock_configuration_is_rejected(kwargs):
    with pytest.raises(ClockError):
        ClockConfig(**kwargs)


def test_invalid_serialized_clock_is_rejected():
    with pytest.raises(ClockError):
        SimulationClock.from_dict({"start_time": "not-a-date"})
