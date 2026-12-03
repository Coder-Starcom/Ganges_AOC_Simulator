# Flight Operations, Gates and Boarding (Milestone 5)

This document defines the scheduled-flight lifecycle that sits on top of the M4
post-security population: the schedule source, gate allocation, passenger matching,
boarding outcomes and metric definitions.

Everything is synthetic. No schedule, gate rule or boarding assumption is claimed to
reflect a real airline or airport.

## Schedule source

The repository's validated `data/raw/staged_flights.csv` is **synthetic** (fixed 180
seats, all departures in one UTC hour, no provenance) and does not align with the flow
simulation window. It is therefore not used. Milestone 5 uses an explicit schedule in the
scenario's `flights` block and records that source in the summary.

Each flight has:

| Field | Meaning |
|---|---|
| `flight_id` | Stable ID such as `GA101`. |
| `origin` / `destination` | Three-letter airport codes. For these scenarios origin is the playable airport. |
| `scheduled_departure` | Timezone-aware simulation timestamp. |
| `seat_capacity` | Positive integer seats. |
| `boarding_start` | Derived: departure − `boarding_lead_minutes`. |
| `boarding_close` | Derived: departure − `boarding_close_minutes`. |
| `status` | `boarded` for an operated (gated) flight, `unallocated` when no gate was free, `scheduled` reserved for flights outside an operated window. |

The scenario also sets `gate_occupancy_before_minutes` and
`gate_occupancy_after_minutes`, the synthetic window a flight occupies a gate around its
departure. All boarding windows and departures must lie inside the simulation window;
a schedule that violates this is rejected before any state is changed.

No airline, fleet, fare, cancellation, rebooking or air-traffic-control concept exists.

## Gate allocation

M3 operational gates are the only gates. The policy is deterministic and is **not** an
optimiser:

1. Process flights in `(scheduled_departure, flight_id)` order.
2. The flight's gate interval is `[departure - before, departure + after]`.
3. Give it the first gate by facility ID whose existing intervals do not overlap
   (half-open intervals; touching endpoints are allowed).
4. If no gate is free, the flight is `unallocated`. No gate is created or expanded.

The allocator records every interval. `find_conflicts` independently re-checks the
allocation; a correct run reports zero conflicts. Gate utilisation is occupied
gate-minutes clipped to the simulation window divided by
`gate_count × horizon_minutes`, and is `null` when there are no gates.

An unallocated flight does not board passengers. Passengers whose destination has only
unallocated flights receive the distinct `no_gate` outcome.

## Passenger-flight matching and boarding

Post-security passengers (those with a `waiting_area_entered` timestamp from M4) are
matched by destination, not by the M2 `preferred_departure_time`. M2 does not verify
departures, so claiming a preferred-flight match would be invented precision.

For each gated flight in departure order:

1. Candidates are not-yet-boarded post-security passengers whose demand destination equals
   the flight destination and who reached the post-security area at or before the flight's
   boarding close.
2. Candidates are ordered by `(post_security_at, passenger_id)` — a deterministic FIFO
   with stable tie-breaking.
3. Up to `seat_capacity` candidates board. Their boarding time is
   `max(post_security_at, boarding_start)`, so waiting in the area before boarding opens
   does not count as lateness.
4. Passengers not boarded remain eligible for a later flight to the same destination.

After all flights, unboarded post-security passengers are classified, in this order:

| Outcome | Meaning |
|---|---|
| `no_scheduled_flight` | No flight to the passenger's destination exists at all. |
| `no_gate` | Flights exist, but none of them received a gate. |
| `late_boarding` | Every gated flight to the destination closed before the passenger reached post-security. |
| `no_seat` | A gated flight was still open when the passenger arrived but all seats were taken. |
| `not_processed` | The passenger was still in airport processing at the horizon (M4 unresolved, including blocked upstream). |

Passengers are not bookings and have no guaranteed seat. No passenger is silently dropped:
the outcomes of all admitted passengers sum to the admitted count.

## Metrics (definitions)

| Metric | Definition |
|---|---|
| `scheduled_flights` | Flights in the scenario schedule. |
| `allocated_flights` | Flights with a gate; equals operated flights in these scenarios. |
| `unallocated_flights` | Flights with no free gate in their interval. |
| `conflict_count` | Overlapping allocations on the same gate; must be 0. |
| Gate utilisation | Occupied gate-minutes clipped to the window / (`gates × horizon_minutes`). |
| Flight `eligible` | Post-security, unboarded passengers matching the destination and inside the boarding window when the flight is processed. |
| Flight `boarded` | Passengers assigned a seat on that flight. |
| Flight `load_factor` | `boarded / seat_capacity`; per flight. |
| Overall load factor | `boarded / seats_offered`, where `seats_offered` is the sum of seat capacity on **operated** flights only (unallocated flights offer no boarding). |
| `still_processing_at_close` | M4 unresolved passengers whose destination matches the flight. Because they are unresolved at the horizon, they were unresolved at every earlier boarding close. |
| `boarding_minutes_before_departure` | `(departure - last boarded_at) / 60` for a flight with boardings; `null` otherwise. |
| Boarded share of admitted | `boarded / admitted_to_processing`; `null` if no passengers were admitted. |
| Boarded share of demand | `boarded / demand_requests`. |

## Scenarios

All scenarios use seed 202, the same 8-hour demand realisation and synthetic schedule
assumptions (boarding 40 minutes before departure, close 10 minutes before, gate occupied
50 minutes before to 20 minutes after). They mix separately for the gate, processing and
seat dimensions.

| Scenario | Difference | Purpose |
|---|---|---|
| `flight_normal` | 8 counters/lanes, 8 gates, full schedule | Adequate capacity baseline. |
| `flight_gate_constrained` | 3 gates, same demand/schedule | Overlapping gate demand and unallocated flights. |
| `flight_bottleneck` | 2 counters, 1 lane, same demand/schedule | Processing bottleneck reduces boarding. |
| `flight_overbooked` | Both BLR flights have 10 seats | More eligible passengers than seats. |
| `flight_unmatched` | No VIE flight scheduled | Demand with no matching flight. |

Actual output:

| Scenario | Flights | Allocated | Unallocated | Gate util. | Boarded | No seat | Late | No gate | No flight | Not processed | Load factor |
|---|---|---|---|---|---|---|---|---|---|---|---|
| flight_normal | 13 | 13 | 0 | 0.2305 | 318 | 0 | 205 | 0 | 0 | 2 | 0.134746 |
| flight_gate_constrained | 13 | 9 | 4 | 0.4201 | 258 | 0 | 144 | 121 | 0 | 2 | 0.155422 |
| flight_bottleneck | 13 | 13 | 0 | 0.3688 | 275 | 0 | 120 | 0 | 0 | 130 | 0.116525 |
| flight_overbooked | 13 | 13 | 0 | 0.2305 | 291 | 27 | 205 | 0 | 0 | 2 | 0.146970 |
| flight_unmatched | 12 | 12 | 0 | 0.2122 | 302 | 0 | 200 | 0 | 21 | 2 | 0.137273 |

Reading the table:

- Gate shortage removes 4 flights from operation and adds 121 `no_gate` outcomes while
  gate utilisation rises to 0.4201.
- The processing bottleneck leaves 130 passengers unprocessed and reduces boardings from
  318 to 275, even though every flight is gated.
- Overbooking produces 27 `no_seat` outcomes; the unmatched schedule produces 21
  `no_scheduled_flight` outcomes.
- Boarding is dominated by `late_boarding` because synthetic demand keeps arriving through
  the 8-hour window while the last boarding closes 10 minutes before the 08:00 departure.
  This is a property of the synthetic schedule/window, not evidence that real passengers
  miss flights at this rate.

Example CLI output for `flight_normal` (actual run):

```text
Scenario: flight_normal | seed=202
Schedule: 13 flights | gates: 8 | gate utilisation: 0.2305
Gate allocation: allocated=13 unallocated=0 conflicts=0

Flights:
  GA101  BLR dep=05:00 gate=GATE-01 seats=200 eligible= 24 boarded= 24 load=0.12 status=boarded board_done=12.596min_before_dep processing_at_close=1
  ...
Passenger outcomes:
  boarded              318
  no_seat              0
  late_boarding        205
  no_gate              0
  no_scheduled_flight  0
  not_processed        2

End-to-end: demand=528 admitted=525 processed=523 boarded=318 still_in_airport=2
Boarded share: 0.605714 of admitted, 0.602273 of demand
Overall load factor: 0.134746 (318/2360 seats on operated flights)
Boarding fingerprint: a81483249b5fdd1abc063a5a02228e1243d1ec5c4ef8a61c2d37b4fc60ee1bc4
```

## Reproducibility

- Same scenario + seed twice → identical `flight_summary.json`, gate allocations and
  `boarding_fingerprint` `a81483249b5fdd1abc063a5a02228e1243d1ec5c4ef8a61c2d37b4fc60ee1bc4`
  for `flight_normal`.
- Gate allocation is deterministic; the same schedule and gate inventory always produce
  the same gate IDs and intervals.
- The flow fingerprint for `flight_normal`, `flight_gate_constrained`, `flight_overbooked`
  and `flight_unmatched` is identical
  `daba5dc51a06137d861376f1256699d6c239610045c0ad1b907594472d7d00b8`, because those
  scenarios differ only in gates/schedule, which do not affect M4 processing.

## Limitations

- The schedule is synthetic; the staged flight file remains unused.
- Preferred departure times are not used for matching; destination + boarding window is
  the whole rule.
- All flights require a gate; there are no remote stands.
- Gate allocation is greedy and deterministic, not optimal; no towing, gate changes or
  terminal constraints.
- Boarding has no service time, no cabin/seat assignment, no no-show or cancellation.
- Load factors are low because the synthetic schedule's seat capacity is much larger than
  the synthetic demand per destination.
- Late boarding is high because flights stop boarding near the end of the demand window.
- No revenue, fares, fleet assignment, rebooking or optimisation.
