# The airport operations-control view

An airport operations manager is a coordinator, not a queuing theorist. The job is to keep
the day safe and moving while balancing passenger service, cost and the reliability of the
next wave. This page describes the perspective the research workstation models.

## 1. What a shift team watches

| Area | Typical questions | In this simulator |
|---|---|---|
| **Demand** | How many passengers are expected, when, and on which flights? | Admitted passenger count, arrival wave and flight schedule. |
| **Facility availability** | Are counters, lanes, waiting space and gates open and staffed? | Facility counts and capacities; no staff rostering or faults. |
| **Queues** | Where is waiting growing, and for how long? | Mean and p95 check-in/security waits, time-weighted queue length. |
| **Waiting area** | Is post-security space filling up? | Occupancy, capacity and blocking events. |
| **Flights and gates** | Which flights have gates, are boarding, or are at risk? | Gate allocations, boarding outcomes, load factor, no-gate/no-seat counts. |
| **Service failure** | Who missed boarding or was still unresolved? | Late, no-gate, no-seat, no-flight and not-processed counts. |
| **Cost** | What did the configuration cost to build and run? | Capital spent, remaining budget and hourly operating-cost rate. |

A real control room also watches aircraft turnarounds, stand conflicts, baggage system
alarms, immigration queues, weather, runway configuration, staff availability and
connectors. These are outside the model; do not infer them from the workstation dashboard.

## 2. Decisions and trade-offs

Operations decisions are usually about allocating scarce capacity under uncertainty:

- **Open more counters or lanes?** Faster service, but more staff and operating cost.
- **Build more waiting space?** Reduces upstream blocking, but terminal space is expensive
  and may not be the binding constraint.
- **Add gates?** Avoids no-gate outcomes, but gates are capital-intensive and a gate alone
  does not process passengers.
- **Protect a departure or the whole bank?** A short-haul wave may need different priority
  from a long-haul departure with connections.
- **Accept a queue or add cost?** Some waiting is normal; the question is whether it causes
  missed boarding or unsafe crowding.

The scenario's objectives reflect this trade-off: board passengers, keep mean wait under a
target, and stay within capital. It does not model staff scheduling, service-level
contracts, safety limits or airline penalties.

A useful discipline is to ask **which constraint binds**. If check-in is the longest queue
but the waiting area is full, adding counters may only move passengers into a blocked
security lane. The measured bottleneck panel encodes this priority explicitly.

## 3. Why the bottleneck moves

Suppose check-in is the only constrained stage and you add counters. Throughput rises until
one of the following becomes binding:

1. security lane capacity;
2. waiting-area storage;
3. gate availability or seat capacity;
4. the horizon itself (passengers still in the terminal when the run ends).

This is a general property of serial systems, not a quirk of the simulator. At high demand,
a chain of resources can only move as fast as its slowest link; improving a non-binding
link produces little or no end-to-end benefit. At low demand, adding capacity can even
worsen the objective once its capital and operating costs are counted.

The project's optimiser and experiments test exactly this point: the best plan depends on
demand, budget and the cost weights, and more capacity is not always better. See
[Research and limitations](RESEARCH_AND_LIMITATIONS.md).

## 4. What a simulator can and cannot teach

**Can teach:**

- the difference between average demand and peak demand;
- why queues form even when daily capacity looks adequate;
- how blocking and finite storage propagate congestion;
- how gate and seat constraints turn passenger-flow problems into missed-boardings;
- how capital and operating-cost trade-offs change the preferred plan;
- how sensitive a conclusion is to demand and service variability.

**Cannot replace:**

- a real operations control room, safety management or emergency response;
- staff rostering, labour agreements, union rules or training;
- aircraft turnaround, maintenance, crew duty and slot coordination;
- border control, security threat assessment or regulatory compliance;
- passenger behaviour, accessibility needs and service quality beyond waiting time;
- live data, weather, incidents or recovery decisions.

The simulator is a **decision laboratory for a synthetic model**, not a training
simulator certified for operational use. Its results cannot justify staffing, investment,
safety or flight-planning decisions at a real airport.

## 5. Reading a shift in `ideal_morning`

The player starts at 05:30 with a fixed terminal and eight fictional departures. The
interesting decisions are not “build everything”; they are:

- whether the first wave needs more check-in capacity before security or waiting space;
- whether an upgrade is cheaper than a new unit;
- whether a gate is worth its capital cost when the schedule already fits the five
  available gates;
- whether the plan still works when the morning peak arrives.

The briefing's story beats are narrative anchors. Only the scenario inputs, facility
catalog and engine rules affect the result. The [research workstation guide](RESEARCH_WORKSTATION.md) separates
those categories in detail.

Back to: [How an airport works](AIRPORT_OPERATIONS.md) · Next:
[Operations research behind the simulator](OPERATIONS_RESEARCH.md)
