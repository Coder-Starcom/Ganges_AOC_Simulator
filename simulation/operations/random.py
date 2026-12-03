"""Independent random streams for Milestone 4 processing.

The stream namespace is derived from the scenario seed with a fixed domain
separator, using ``SeedSequence([seed, 0x464C4F57])`` ("FLOW"). Milestone 2's
``RandomStreams`` spawns from ``SeedSequence(seed)`` alone, so adding or
changing flow draws cannot shift demand draws, and vice versa.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from simulation.operations.flow_config import FlowError

FLOW_STREAM_DOMAIN = 0x464C4F57  # "FLOW"


@dataclass(frozen=True)
class FlowRandomStreams:
    seed: int
    arrival_offsets: np.random.Generator
    requirements: np.random.Generator
    service: np.random.Generator

    @classmethod
    def from_seed(cls, seed: int) -> "FlowRandomStreams":
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise FlowError("seed must be an integer")
        if not 0 <= seed < 2**32:
            raise FlowError("seed must be in [0, 2**32)")
        children = np.random.SeedSequence([seed, FLOW_STREAM_DOMAIN]).spawn(3)
        return cls(
            seed=seed,
            arrival_offsets=np.random.default_rng(children[0]),
            requirements=np.random.default_rng(children[1]),
            service=np.random.default_rng(children[2]),
        )

    def to_dict(self) -> dict:
        return {
            "seed": self.seed,
            "domain": FLOW_STREAM_DOMAIN,
            "streams": ["arrival_offsets", "requirements", "service"],
        }
