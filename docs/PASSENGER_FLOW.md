# Passenger Flow, Queues and Facility Processing (Milestone 4)

This document defines how Milestone 2 demand is converted into airport arrivals, how
passengers move through check-in and security, how the finite post-security area behaves,
and exactly how each metric is computed.

All numbers are synthetic modelling assumptions. No service time, arrival pattern or
capacity is claimed to be calibrated to a real airport.

## Scope

Implemented:

- A configurable adapter from M2 demand requests to airport arrival events.
- An explicit passenger-processing state machine.
- FIFO queues and finite service channels driven by the M3 facility inventory.
- A finite post-security waiting area with explicit upstream blocking.
- Deterministic event-driven processing on the M2 clock, with an independent RNG stream.
- Machine-readable outputs and a text summary.

Not implemented: boarding, gate assignment, flight departure, missed flights, ticket
revenue, optimisation and any frontend.

## From demand request to airport arrival

Milestone 2 generates route-level demand requests with a `booking_time` and a
`preferred_departure_time`. It does **not** provide a verified airport arrival timetable
or a claimed departure schedule. The M4 adapter therefore:

1. Admits only requests whose `origin` equals the playable airport (`DEL`). Requests with
   another origin are counted as `excluded_not_originating`, not silently discarded.
2. Sets the arrival time to `booking_time + offset`, where the offset is drawn once per
   departing request from a normal distribution with configured mean, standard deviation
   and clipping bounds. This is an explicit modelling assumption: the request generation
   time stands in for terminal arrival time.
3. Does **not** use `preferred_departure_time`, because M2 does not verify those
   departures. Milestone 5 introduces an explicit synthetic flight schedule and boards
   post-security passengers against it.
4. Clamps arrivals before the window start to the start and counts them
   (`clamped_to_start`); arrivals at or after the horizon are excluded and counted
   (`not_admitted_after_horizon`).

The offset draws come from `FlowRandomStreams`, derived from
`SeedSequence([seed, 0x464C4F57])`. M2's streams spawn from `SeedSequence(seed)` only, so
flow draws cannot change M2 demand.

Configuration (`flow.arrivals`):

| Field | Meaning |
|---|---|
| `mode` | `request_time` (the only implemented adapter). |
| `offset_mean_minutes` | Mean offset added to `booking_time`. |
| `offset_sd_minutes` | Standard deviation; 0 makes offsets deterministic. |
| `offset_min_minutes`, `offset_max_minutes` | Clipping bounds; the mean must lie between them. |

## Passenger-processing state machine

```text
AWAITING_PROCESSING
   ├─ check-in required → CHECK_IN_QUEUE → CHECK_IN_SERVICE
   │                                          ├─ security required → SECURITY_QUEUE → SECURITY_SERVICE
   │                                          └─ security skipped  → post-security
   └─ check-in skipped  → SECURITY_QUEUE → SECURITY_SERVICE
                                                 ├─ area space  → WAITING_AREA
                                                 ├─ area full   → BLOCKED_UPSTREAM → (space frees) → WAITING_AREA
                                                 └─ area skipped → COMPLETED

At the horizon, any non-terminal state becomes UNRESOLVED with `unresolved_stage`
recording exactly where the passenger stopped. Terminal states are WAITING_AREA and
COMPLETED.
```

Rules enforced by construction and asserted in tests:

- A passenger can only enter security service after check-in service is completed when
  check-in is required.
- A passenger can only enter the waiting area after security service is completed.
- Each passenger has at most one check-in and one security service start.
- `WAITING_AREA` passengers always have `waiting_area_entered` set and occupy one stored
  place; `BLOCKED_UPSTREAM` passengers do not.
- 80%+ of the state model lives in the transition methods; there is no public API that
  lets a caller set an arbitrary state.

Stage requirements are configurable:

| Field | Meaning |
|---|---|
| `check_in_probability` | Probability that an admitted passenger requires check-in. Exactly one draw is consumed per admitted passenger, so the stream stays aligned. |
| `check_in_if_baggage` | Forces check-in when the passenger has baggage, regardless of the probability. |
| `security_required` | Whether security is a required stage. |
| `waiting_area_required` | When false, passengers become `COMPLETED` after the last required service and do not occupy the area. |

## Queues and service capacity

- **Discipline:** FIFO for each facility type. Simultaneous events are ordered by event
  time, then event priority (arrival before completion), then insertion order. Passenger
  IDs are assigned deterministically by M2, so ties are stable.
- **Channels:** one operational M3 facility unit is one service channel. A channel's mean
  service time is `60 / facility.capacity` minutes, so the M3 declared capacity
  (passengers/hour) is authoritative. Upgrading a facility reduces its service time;
  building another unit adds a channel.
- **Variability:** the scenario chooses only a service-time distribution:
  - `deterministic` — every service takes the mean exactly (`coefficient_of_variation: 0`).
  - `lognormal` — mean stays `60 / capacity` minutes and the coefficient of variation
    controls spread. The draw comes from the dedicated service RNG stream.
- **Zero/missing capacity:** if check-in can be required but no operational counter exists
  (or security is required with no lane), the run fails with a clear `FlowError`. The
  simulator never creates free facilities.
- **Simulation horizon:** a service that extends past the horizon is not truncated in the
  state machine: its passenger is `UNRESOLVED` in service, the channel is counted busy up
  to the horizon, and the passenger appears in `in_service_at_horizon`. Queue time is only
  recorded when service actually starts.

## Finite post-security waiting area

The area's capacity is the sum of operational M3 `waiting_area` storage (persons).

When security service completes and the area is full, the passenger:

- is **not** placed inside the area,
- moves to `BLOCKED_UPSTREAM` and joins a FIFO waiting list,
- is counted once in `blocking_events`,
- releases the security channel so security can keep processing.

`release_waiting_area(ids)` frees places and admits blocked passengers in FIFO order. M4
scenarios never call it, because no flight departs and the area cannot drain; Milestone 5
uses this to board passengers. Because of that, long M4 horizons can saturate the area and
block passengers near the end. This is an honest consequence of omitting departures, not
an unlimited capacity: occupancy never exceeds capacity (`capacity_violations` is 0 in all
scenarios and tests).

## Determinism and clock

- One clock only: the scenario's M2 `SimulationClock` window. The flow engine uses
  simulation timestamps and `EventQueue` from `simulation/core`.
- No wall-clock reads; the independence test enforces this.
- `AirportFlowSimulator.advance(until)` processes events up to a point without finalising;
  `run()` processes the rest and builds the result. Pause/resume semantics of the clock
  remain owned by M2; the flow engine is a deterministic run over a fixed window.
- Same scenario + seed + infrastructure produces an identical `flow_fingerprint`, which
  hashes every passenger's arrival, requirement, service timestamps, area entry and
  blocking time.

## Metrics (definitions)

| Metric | Definition |
|---|---|
| `demand_requests` | M2 requests generated in the window (all origins). |
| `departing_requests` | Requests whose origin is the playable airport. |
| `admitted_to_processing` | Arrivals with time inside the horizon. |
| `completed_check_in` | Passengers whose check-in service completed before the horizon. |
| `completed_security` | Passengers whose security service completed before the horizon. |
| `reached_post_security_area` | Passengers admitted to the area at least once. |
| `in_waiting_area_at_horizon` | Passengers still occupying area storage at the horizon. |
| `completed_processing_at_horizon` | Passengers in `WAITING_AREA` or `COMPLETED` at the horizon. |
| `unresolved_at_horizon` | Non-terminal passengers at the horizon, broken down by `unresolved_stage`. |
| `in_service_at_horizon` / `queued_at_horizon` / `blocked_upstream_at_horizon` | Subsets of unresolved. |
| Check-in/security waiting time | `service_started - queue_entered`, for passengers whose service **started** before the horizon. Passengers still queueing are excluded from the mean but counted as unresolved. |
| `p95` | Linear-interpolated 95th percentile; `null` when there are fewer than 20 observations. |
| Total processing time | `waiting_area_entered - arrival_time` for passengers admitted to the area; blocked/unfinished passengers are excluded from the mean but counted. |
| Utilisation | `busy_channel_minutes / (units * horizon_minutes)` over operational units; `null` when there are no units. Busy time is capped at the horizon. |
| Queue length | `max_length` is the maximum observed queue; `mean_length` is the exact time-weighted mean over the horizon; `final_length` is the queue at the horizon. |
| Blocking | `blocking_events` counts security completions that found the area full; `blocked_at_horizon` counts those still waiting upstream. |
| Costs | Capital spent, accrued operating cost, available budget from M3; the horizon operating-cost figure is an estimate and is **not** accrued by the flow engine. |
| Completion rates | `null` when the denominator is zero. |

## Scenarios

All four use seed 202, an 8-hour window starting `2026-06-01T00:00:00Z`, and synthetic
service times (lognormal CV 0.35 check-in, 0.30 security).

| Scenario | Infrastructure | Purpose |
|---|---|---|
| `flow_constrained` | 2 counters (90/h), 1 lane (180/h), 3 gates, 2 waiting areas (700) | Limited processing capacity. |
| `flow_expanded` | 8 counters (360/h), 2 lanes (360/h), same gates/area | Same demand and seed; infrastructure is the controlled difference. |
| `flow_stress` | Constrained infrastructure, demand intensity 3.6 | Higher demand on the same capacity. |
| `flow_area_blocked` | Expanded processing, 1 waiting area (350) | Finite storage and explicit upstream blocking. |

Actual output (not hand-written):

| Scenario | Admitted | Completed | Unresolved | Check-in mean / p95 (min) | Max queue | Check-in utilisation | Blocking events |
|---|---|---|---|---|---|---|---|
| constrained | 525 | 395 | 130 | 8.347 / 38.052 | 132 | 0.5643 | 0 |
| expanded | 525 | 523 | 2 | 0.008 / 0.0 | 3 | 0.1840 | 0 |
| stress | 1,032 | 532 | 500 | 19.936 / 81.795 | 500 | 0.7568 | 0 |
| area blocked | 525 | 350 | 175 | 0.008 / 0.0 | 3 | 0.1840 | 173 |

Interpretation: more processing capacity removes the check-in queue for the same demand;
higher demand on constrained capacity lengthens it sharply; a smaller area blocks
passengers upstream without ever exceeding its capacity. The expanded terminal has a
higher operating cost per hour (INR 16,100 vs 12,500), which is reported, not optimised.

## Reproducibility

- Same scenario + seed twice → identical summary and fingerprint
  `3669644f63e0f649eca4a2bb876dcd303cd5c60ff9850c6a5cc6e958939102bc` for
  `flow_constrained`.
- Seed 303 → fingerprint `c803331bae92e78ed90d32955720f4e18efb535a8897e241ae1bee5fc9cb30bb`
  and 521 admitted instead of 525.

## Limitations

- Arrival times are a synthetic mapping from demand-request time, not an airport timetable.
- Service times are synthetic and derive from synthetic M3 capacities; not calibrated.
- No boarding, departures, gate assignment or flight outcomes (Milestone 5).
- The waiting area cannot drain in M4; it fills if admissions exceed capacity, and
  blocked passengers wait upstream until a later milestone releases space.
- Check-in-to-security queues and the blocked-upstream list are unbounded, so blocking does
  not propagate back into check-in.
- No escalators/walk times, no differentiated passenger types inside processing, no
  staff shifts, no disruption events.
- `flow_runs/` outputs are generated artefacts and are gitignored.
