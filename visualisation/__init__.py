"""Presentation layer that turns engine results into a 3D digital-twin payload.

Nothing in this package feeds back into the simulation. It only *reads* a
finished ``FlowRun`` / ``FlightRun`` and derives spatial tracks that the
frontend can render and interpolate.

Honesty rules enforced here and in ``docs/DIGITAL_TWIN.md``:

* The engine records passenger *states and timestamps*, not coordinates.
  Positions are produced by a documented schematic layout, not by pedestrian
  simulation. Walking transitions are presentation-only and may begin up to a
  minute before the recorded state change.
* Queue slot positions come from the passenger's real FIFO rank, so congestion
  grows because the engine's queue grew.
* Service positions come from the counter/lane the engine actually assigned.
* Aircraft are shown only while the engine's gate allocation says they occupy a
  stand, and are removed at the scheduled departure. Taxi, runway, turnaround
  and pushback are not modelled and are not animated.
* No facility exists in the layout unless it exists in the engine's inventory.
"""
