import numpy as np
import pytest

from simulation.core.rng import RNGError, RandomStreams


def test_same_seed_produces_identical_streams():
    a = RandomStreams.from_seed(42)
    b = RandomStreams.from_seed(42)
    assert np.array_equal(a.arrivals.random(20), b.arrivals.random(20))
    assert np.array_equal(a.attributes.normal(size=20), b.attributes.normal(size=20))
    assert np.array_equal(a.itineraries.integers(0, 100, 20), b.itineraries.integers(0, 100, 20))


def test_different_seeds_produce_different_streams():
    a = RandomStreams.from_seed(1)
    b = RandomStreams.from_seed(2)
    assert not np.array_equal(a.arrivals.random(20), b.arrivals.random(20))


def test_streams_are_independent():
    a = RandomStreams.from_seed(7)
    b = RandomStreams.from_seed(7)
    _ = a.arrivals.random(1000)  # consuming arrival draws must not shift attributes
    assert np.array_equal(a.attributes.random(10), b.attributes.random(10))


@pytest.mark.parametrize("seed", [-1, 2**32, 1.5, True])
def test_invalid_seeds_are_rejected(seed):
    with pytest.raises(RNGError):
        RandomStreams.from_seed(seed)
