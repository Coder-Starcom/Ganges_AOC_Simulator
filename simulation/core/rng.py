"""Injectable, independent random-number streams.

The simulation never touches global random state. Every scenario runs from an
explicit seed, and independent streams prevent a change in one sampling area
from silently shifting draws in another.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class RNGError(ValueError):
    """Raised for invalid random seed configuration."""


@dataclass(frozen=True)
class RandomStreams:
    seed: int
    arrivals: np.random.Generator
    attributes: np.random.Generator
    itineraries: np.random.Generator

    @classmethod
    def from_seed(cls, seed: int) -> "RandomStreams":
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise RNGError("seed must be an integer")
        if not 0 <= seed < 2**32:
            raise RNGError("seed must be in [0, 2**32)")
        children = np.random.SeedSequence(seed).spawn(3)
        return cls(
            seed=seed,
            arrivals=np.random.default_rng(children[0]),
            attributes=np.random.default_rng(children[1]),
            itineraries=np.random.default_rng(children[2]),
        )

    def to_dict(self) -> dict:
        return {"seed": self.seed, "streams": ["arrivals", "attributes", "itineraries"]}
