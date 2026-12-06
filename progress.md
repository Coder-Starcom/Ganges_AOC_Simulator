# Ganges Airport — Project Progress Log

This file is the canonical progress log for **Ganges Airport — Build, Operate & Optimise**.

## Project identity

The repository started as the *Ganges International Airline Operations Center (AOC)
Simulator*: a Streamlit dashboard plus a PostgreSQL booking-stress engine. It is being
transformed into an airport management game backed by a transparent, reproducible
simulation and optimisation framework.

## Permanent roadmap

| Milestone | Deliverable | Status |
|---|---|---|
| 1 | Repository audit, data validation and architecture redesign | Complete |
| 2 | Passenger generation and deterministic simulation clock | Complete |
| 3 | Airport infrastructure and construction economy | Complete |
| 4 | Passenger flow, queues and facility processing | Complete |
| 5 | Flight operations, gates and boarding | Complete |
| 6 | Interactive airport-builder game | Complete |
| 7 | Infrastructure optimisation engine | Complete |
| 8 | Research experiments and benchmarking | Complete |
| 9 | Research paper, documentation and final audit | Complete |

---

## State before Milestone 1 (recorded before implementation)

### Repository inspected

- `app.py` — Streamlit entrypoint; imports `engines.pathfinder`, `engines.topology`
  and four tab modules in `views/`.
- `engines/` — `pathfinder.py` (DOC/fare formulas and time-dependent route search),
  `topology.py` (union-find network analysis), `stress_test_bookings.py` (atomic
  PostgreSQL booking worker), `demand_simulator.py` (threaded booking storm).
- `views/` — tactical radar, executive P&L, IROPS ledger and strategic playbook tabs.
- `setup/` — schema initialisation, route/fleet seeding, synthetic user seeding.
- `research/` — EDA notebook and ad-hoc DB inspection scripts.
- `data/` — `airports_config.json`, `global_graph_nodes_clean.csv`,
  `staged_airports.csv`, `staged_flights.csv`, `staged_routes.csv`, `schema.sql`.
- `Cost.md` — unit-economics reference; `README.md` — old AOC product description;
  `requirements.txt` — pandas/numpy/plotly/psycopg2/SQLAlchemy/dotenv/Streamlit.

### Environment and Git state

- Branch `main`, 11 commits, working tree had uncommitted edits in
  `engines/stress_test_bookings.py` and `views/tab_irops_ledger.py`; `.venv/` and
  `Ganges_AOC_Audit.zip` untracked. Those edits are preserved.
- System Python 3.12.9 has the project dependencies and pytest. The project `.venv`
  contains only `python-dotenv`/`python-multipart`, so it is not a complete environment.
- `.env` exists locally and is gitignored. It has not been opened or committed.

### Initial data observations

- 150 airport nodes; 3,276 directed synthetic route edges; 13,815 staged flights over
  2026-05-21 → 2026-05-27.
- All staged flights use a 180-seat aircraft, every departure is in the 06:00 hour,
  and implied speed is ~800 km/h. No provenance metadata exists. This is consistent
  with a script-generated synthetic schedule, not an airline schedule feed.
- Route distances match Haversine great-circle distances to < 0.01 km.

### Milestone 1 plan

1. Move raw datasets to `data/raw/`; keep them byte-identical.
2. Add `scripts/validate_data.py` producing `data/processed/` cleaned network files
   and machine/human-readable validation reports.
3. Move the old AOC stack to `legacy/aoc/` and repair imports/paths without changing
   its behaviour or database records.
4. Move database schema to `database/` and write architecture/data documentation.
5. Add Milestone 1 tests and verify imports plus application startup.
6. Commit Milestone 1.

---

## Milestone 1 outcome — complete

- Raw data moved unchanged to `data/raw/`; processed headed copies and validation
  reports live in `data/processed/`.
- `python scripts/validate_data.py` exits 0 with 0 errors and 2 warnings (synthetic
  flight provenance, destructive schema teardown). All 150 airports, 3,276 routes and
  13,815 flights pass identifier, coordinate, distance, timestamp and capacity checks.
- Legacy AOC code moved to `legacy/aoc/`; imports and root-relative paths repaired;
  uncommitted user edits preserved. Schema moved to `database/schema.sql` unchanged.
- Architecture, data dictionary, validation, migration map and README written.
- 10 Milestone 1 tests pass. `app.py` compiles and the Streamlit server returned HTTP 200
  in a headless smoke test using an intentionally invalid database URL (fallback path).
- No database was migrated or reset; no credentials were read or committed.

## Milestone 2 outcome — complete

### Delivered

- `simulation/core/clock.py` — timezone-aware, configurable start/duration/step clock with
  advance, pause, resume, reset, completion, step iteration and serialisation. It never
  reads wall-clock time.
- `simulation/core/events.py` — priority queue ordered by `(time, priority, insertion
  sequence)` for deterministic event ordering.
- `simulation/core/rng.py` — three independent numpy generators spawned from one explicit
  seed; no global random state.
- `simulation/passengers/models.py` — typed and validated `Passenger`, category, status,
  candidate itinerary and generation-metadata models.
- `simulation/passengers/categories.py` — five distinct behavioural profiles (WTP,
  price sensitivity, flexibility, baggage, lead time, preferred hours, connection need).
- `simulation/airport/network.py` — validated processed network loader and deterministic
  one-stop connection search.
- `simulation/passengers/generator.py` — tick-based Poisson demand requests, category
  sampling, lead-time sampling, WTP/baggage sampling and candidate itineraries.
- `simulation/scenario.py` — strict scenario JSON validation.
- `simulation/passengers/summaries.py` + `simulation/runner.py` — deterministic summaries,
  passenger fingerprint, CSV/JSON outputs.
- Three scenarios in `data/scenarios/`: low (0.4 intensity), normal (1.0), peak (2.2).
- `scripts/run_scenario.py` and `scripts/reproducibility_experiment.py`.

### Demand model assumptions

- Poisson arrivals: `N(t) ~ Poisson(rate_per_day * delta_t_days)` per route, category and
  tick; route rate is split by configured category proportions.
- Time-of-day and day-of-week shapes are normalised to mean 1.0, so expected daily demand
  per route is `base_daily_rate * demand_intensity`.
- Time remaining before departure is modelled through each category's lead-time bucket
  distribution and scenario `lead_time_multipliers`.
- WTP is lognormal around a category mean; all rates, WTP values and proportions are
  synthetic assumptions, not observed market data.
- Demand requests are explicitly not bookings. No revenue management, check-in, security,
  queues or boarding was implemented.

### Verification actually run

- `python -m pytest -q` → **95 passed**.
- `python scripts/run_scenario.py --scenario data/scenarios/low_demand.json` → **527**
  requests, 0 unserved, fingerprint `3243d857…036c37`.
- Normal scenario → **1,269** requests, 0 unserved, fingerprint `5cf65dae…974d6b`.
- Peak scenario → **2,862** requests, 0 unserved, fingerprint `034362a1…3e46c`.
- `python scripts/reproducibility_experiment.py --scenario data/scenarios/normal_demand.json`
  → same-seed fingerprints identical (`5cf65dae…974d6b`) and both runs had 1,269 requests;
  seed 203 produced a different fingerprint (`8e296500…e795990`) and 1,235 requests.
- CLI writes `passengers.csv`, `summary.json`, `run_config.json`, demand-by-route,
  demand-by-category, demand-by-interval, demand-by-travel-date and WTP-by-category files.

### Legacy decision

`legacy/aoc/` is retained, not deleted. It still contains working code used by `app.py`
(Streamlit dashboard), the PostgreSQL ACID booking stress engine, time-dependent route
search and network topology analysis. Removing it now would break the application entry
point and discard useful database transaction logic; the new simulation has no imports
from it. The decision and reasoning are recorded in `docs/MIGRATION_MAP.md`.

### Known limitations

- Connecting demand has a *static* one-stop network feasibility check only. Connection
  timing cannot be validated until flight operations and schedules are modelled (M5).
- The validated flight file is synthetic and is not consumed by the M2 generator; demand
  is generated from route-level rates, not from a real timetable.
- Demand rates and WTP distributions are illustrative; no calibration to real passenger
  data is possible with the current repository.
- Time resolution is a discrete tick; no intra-tick event scheduling is needed yet.
- No booking, cancellation, capacity allocation, queues, facilities or economics beyond
  the demand request are implemented.
- The local `.venv` is incomplete (only dotenv/multipart); the verified runs used system
  Python 3.12.9 with the project dependencies installed.

### Commands

```bash
python scripts/validate_data.py
python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json --seed 42
python scripts/reproducibility_experiment.py --scenario data/scenarios/normal_demand.json
python -m pytest -q
```

---

## State before Milestone 3 (recorded before implementation)

- `git status` clean at `a8b1b73`; M1 `a7c4c4e` and M2 `a8b1b73` preserved.
- Baseline suite re-run under the project `.venv`: **95 passed** after repairing the
  environment (a corrupted partial `pyarrow` directory broke `pandas`; it was removed and
  `numpy`, `pandas`, `pytest`, `psycopg2-binary`, `SQLAlchemy` and `python-dotenv` were
  installed into `.venv`).
- Inspected all M2 modules, the scenario loader and runner, the three scenarios, the 95
  tests and the generated-output conventions. No inconsistent or broken M2 work found.
- The M2 demand data is route-level booking requests and does **not** provide airport
  arrival times, so Milestone 4 will need an explicit synthetic airport-arrival adapter.

## Milestone 3 outcome — complete

### Delivered

- `simulation/infrastructure/facilities.py` — typed `FacilityType`, `CapacityKind`
  (`throughput`, `storage`, `concurrent`), `FacilityStatus`, `FacilityTypeSpec` and the
  validated `FacilityCatalog`.
- `simulation/infrastructure/config.py` — `AirportIdentity`, `FacilitySeed`,
  `InfrastructureConfig` (airport, starting budget, operating period, initial units),
  strict JSON validation.
- `simulation/infrastructure/economy.py` — immutable `Economy` keeping capital
  expenditure and accrued operating cost in separate fields.
- `simulation/infrastructure/state.py` — immutable `Facility`/`InfrastructureState`,
  validated `ConstructionAction`, pure construct/upgrade/apply functions, stable facility
  IDs, deterministic ordering and JSON serialisation, operating-cost accrual.
- `simulation/infrastructure/manager.py` — `AirportInfrastructure` facade that only
  replaces state after a successful action.
- `simulation/infrastructure/reporting.py` — text reporting used by the demo.
- `data/config/facility_catalog.json` — synthetic capacity/cost/limit configuration for
  check-in counters, security lanes, gates and waiting areas.
- `scripts/demo_infrastructure.py` — repeatable demonstration with text and `--json`
  output.
- `normal_demand.json` now carries an `infrastructure` block for `DEL`; no demand field
  changed.
- Documentation: `docs/INFRASTRUCTURE.md`; architecture, data dictionary and README
  updated.

### Capacity semantics

| Facility type | Kind | Unit | Per unit | Max units | Upgrade |
|---|---|---|---|---|---|
| check-in counter | throughput | passengers/hour | 45 | 60 | +15/h to 90/h |
| security lane | throughput | passengers/hour | 180 | 16 | +60/h to 300/h |
| gate | concurrent | aircraft stands | 1 | 30 | not supported |
| waiting area | storage | persons | 350 | 6 | +150 to 800 |

All values are synthetic assumptions. Costs are INR: counters INR 250,000 capex /
INR 400 per hour; security INR 1,500,000 / 1,200; gates INR 8,000,000 / 2,500; waiting
area INR 12,000,000 / 1,500. Upgrades cost INR 75,000, 450,000 and 3,000,000
respectively; gates cannot be upgraded. The waiting area requires a security lane.

### Construction economy rules

- Construction and upgrades are instantaneous (documented simplification).
- A construct action checks the facility limit, prerequisite and available budget before
  creating anything; an upgrade checks support, capacity ceiling and budget.
- A rejected action raises `InfrastructureError` and leaves the immutable state and
  finances byte-identical (asserted in tests).
- Capital expenditure is charged once on success; operating cost is accrued only when an
  explicit simulation-time period is charged (`operating_cost * minutes / 60`).
- `available_budget = starting_capital - capital_spent - operating_cost_accrued`.
- No revenue, fares or profit model.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **179 passed in 30.50s** (95 existing +
  82 M3 unit/integration tests + 2 demand-only serialisation regression tests).
- `python scripts/demo_infrastructure.py` → exit 0; initial 3 counters / 1 lane /
  5 gates / 1 waiting area, capacity 135 + 180 passengers/hour, INR 16,400/hour,
  24h estimate INR 393,600; after building 2 counters: 225 passengers/hour, capex
  INR 500,000, budget INR 24,500,000, INR 17,200/hour, 24h estimate INR 412,800.
- `python scripts/demo_infrastructure.py --json` → exit 0; parsed values:
  initial `{check_in_counter: 135, gate: 5, security_lane: 180, waiting_area: 350}`,
  updated `{check_in_counter: 225, gate: 5, security_lane: 180, waiting_area: 350}`,
  capex `500000.0`, budget `24500000.0`, estimate `412800.0`.
- `python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json` → still
  **1,269 requests**, 0 unserved, fingerprint
  `5cf65dae40c84fcd6df65e2101a5e3e33cfc551633e0fddb4dbbeec8ab974d6b` (unchanged from M2).
- `python scripts/reproducibility_experiment.py --scenario data/scenarios/normal_demand.json`
  → `same_seed_identical: true`; seed 202 twice both fingerprint
  `5cf65dae…974d6b`; seed 203 fingerprint `8e296500…e795990` with 1,235 requests.
- Demand-only serialisation regression test confirms `low_demand`/`peak_demand`
  `to_dict()` contain no `infrastructure` key and still round-trip, so M2 output is
  unchanged.
- `python scripts/validate_data.py` was not re-run because no raw data changed.

### Commit

Milestone 3 implementation commit: `3432323` (24 files, 3,126 insertions). The working
tree was clean after the commit.

### Known limitations

- All facility capacities, costs and prerequisites are synthetic game parameters.
- Only the `DEL` identity is grounded in validated data; its facility layout is invented.
- Construction time, partial capacity and facility condition are not modelled.
- Gates exist in the inventory but have no operational role until Milestone 5.
- Operating cost is not automatically integrated per tick; it accrues only on an explicit
  call.
- No passenger queues, service times, waiting-area blocking, throughput loss, revenue
  management, frontend or optimisation.

### Commands

```bash
python scripts/demo_infrastructure.py
python scripts/demo_infrastructure.py --construct security_lane:1 --upgrade CHK-01
python scripts/demo_infrastructure.py --json
python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json
python -m pytest -q
```

---

## State before Milestone 4 (recorded before implementation)

- `git status` clean at `3432323`; M3 infrastructure model, catalogue and 179 tests in place.
- Inspected the real M2 passenger schema, scenario loader, clock, RNG streams, network and
  the M3 infrastructure interfaces before designing flow.
- M2 demand provides booking and preferred-departure times but no verified airport arrival
  timetable, so M4 introduces an explicit synthetic arrival adapter rather than inferring
  departures.
- Reused the M2 `SimulationClock`, `EventQueue` and scenario-seed convention; no second
  clock was introduced.

## Milestone 4 outcome — complete

### Delivered

- `simulation/operations/flow_config.py` — validated `FlowConfig` (arrival adapter,
  per-facility service variability, configurable stage requirements).
- `simulation/operations/arrivals.py` — documented adapter from M2 requests to airport
  arrivals: origin filter, seeded offset, start clamping and horizon exclusion counts.
- `simulation/operations/random.py` — independent flow RNG streams from a separate
  `SeedSequence([seed, 0x464C4F57])` domain.
- `simulation/operations/flow.py` — event-driven FIFO queueing engine with one channel per
  operational facility unit, explicit `ProcessingState` transitions, finite post-security
  storage and `BLOCKED_UPSTREAM` handling, plus `advance`/`release_waiting_area`.
- `simulation/operations/metrics.py` — documented deterministic metric definitions.
- `simulation/operations/runner.py` + `scripts/run_flow.py` — orchestration, CLI and
  structured outputs.
- Four flow scenarios: constrained, expanded (identical demand/seed), demand stress and a
  finite-waiting-area blocking case.
- `docs/PASSENGER_FLOW.md`; architecture, data dictionary, README and structure tests
  updated.

### Model and metric definitions

- Check-in/security service mean is `60 / facility capacity` minutes, so M3 capacity is
  authoritative; the scenario chooses only deterministic or lognormal variability
  (CV 0.35 check-in, 0.30 security).
- FIFO queues; ties broken by event time, event priority, then insertion order.
- Waiting time = service start minus queue entry, only for passengers whose service
  started before the horizon. Unfinished passengers appear in explicit unresolved counts.
- Utilisation = busy channel minutes / (units × horizon minutes).
- Mean queue length is time-weighted; max queue length is the observed maximum.
- The post-security area is finite storage. When full, the security channel is released
  and the passenger waits in `BLOCKED_UPSTREAM`; occupancy never exceeds capacity. M4 has
  no departures, so areas can saturate late in a run; this is reported, not hidden.

### Actual scenario outputs (seed 202, 8h window)

| Scenario | Admitted | Completed | Unresolved | Check-in mean / p95 (min) | Max queue | Utilisation | Blocking events | Flow fingerprint (first 16) |
|---|---|---|---|---|---|---|---|---|
| flow_constrained | 525 | 395 | 130 | 8.347 / 38.052 | 132 | 0.5643 | 0 | `3669644f63e0f649` |
| flow_expanded | 525 | 523 | 2 | 0.008 / 0.0 | 3 | 0.1840 | 0 | `daba5dc51a06137d` |
| flow_stress | 1,032 | 532 | 500 | 19.936 / 81.795 | 500 | 0.7568 | 0 | `1156562ca607381f` |
| flow_area_blocked | 525 | 350 | 175 | 0.008 / 0.0 | 3 | 0.1840 | 173 | `fc24402333bb12f9` |

Full fingerprints: constrained `3669644f63e0f649eca4a2bb876dcd303cd5c60ff9850c6a5cc6e958939102bc`,
expanded `daba5dc51a06137d861376f1256699d6c239610045c0ad1b907594472d7d00b8`,
stress `1156562ca607381fa011c8056829cab676a63d418364bafabaa422860ef61fe8`,
area-blocked `fc24402333bb12f9d7e0d4bccbd6727d85653eddd6180ca46a1ed28debd89b0d`.

Capital spent is 0 in every flow run because M4 flow never constructs or charges; the
horizon operating-cost figure is an estimate (INR 100,000 constrained, 128,800 expanded,
116,800 area-blocked, 100,000 stress).

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **232 passed in 21.18s** (179 M1–M3 tests +
  53 M4 unit/integration tests). M1–M3 regression tests all still pass.
- All four `scripts/run_flow.py` scenarios exit 0 and write
  `flow_summary.json`, `flow_passengers.csv` and `flow_config.json`.
- Same scenario + seed twice → summaries identical and both constrained fingerprints
  `3669644f63e0f649eca4a2bb876dcd303cd5c60ff9850c6a5cc6e958939102bc`.
- Seed 303 → fingerprint `c803331bae92e78ed90d32955720f4e18efb535a8897e241ae1bee5fc9cb30bb`,
  521 admitted (vs 525 at seed 202), confirming the seed controls the run.
- Constrained vs expanded share demand and seed (525 admitted each); expanded check-in
  mean wait 0.008 min vs 8.347 min and max queue 3 vs 132, while its operating rate is
  higher (INR 16,100/h vs 12,500/h).
- `flow_area_blocked`: 173 blocking events, 350/350 occupancy, 0 capacity violations.

### Commit

Milestone 4 implementation commit: `e35aacf (26 files, 3,644 insertions). The working tree was clean after the commit.`.

### Known limitations

- Arrival times are the demand request generation time plus a synthetic offset, not an
  airport timetable.
- Service times are synthetic and not calibrated.
- No boarding, flights, gate assignment or departure (Milestone 5), so the waiting area
  cannot drain and can block late in a long run.
- Blocking does not propagate back into check-in; the blocked list is unbounded.
- No walk times, staff shifts, disruptions, revenue or optimisation.
- Generated flow outputs are gitignored.

---

## State before Milestone 5 (recorded before implementation)

- `git status` clean at `41580a1` (M4 implementation `e35aacf`).
- Inspected the validated staged flight file and its M1 findings: synthetic (fixed 180
  seats, departures in one UTC hour, no provenance) and not aligned with the 8-hour flow
  window, so it is not used as a schedule.
- Reused M2/M3/M4 interfaces directly: M4 `FlowResult` post-security passengers, M3 gate
  inventory, scenario seed and deterministic event ordering.
- No new clock, no gate creation, no changes to M2 demand.

## Milestone 5 outcome — complete

### Delivered

- `simulation/flights/schedule.py` — `Flight`, `FlightStatus` and
  `FlightOperationsConfig`: explicit synthetic schedule, derived boarding start/close,
  strict validation and window checks.
- `simulation/flights/gates.py` — deterministic greedy gate allocation over operational
  M3 gates, occupancy intervals, independent conflict detection and gate utilisation.
- `simulation/flights/boarding.py` — destination/boarding-window matching, FIFO boarding
  order with stable tie-breaks, seat limits and distinct outcomes.
- `simulation/flights/runner.py` + `scripts/run_flights.py` — orchestration, summary and
  outputs (`flight_summary.json`, `flight_passengers.csv`, `flights.csv`,
  `gate_allocations.csv`, `flight_config.json`).
- Scenario `flights` block integrated into the scenario loader/serialiser.
- Five scenarios: normal, gate constrained, processing bottleneck, overbooked and
  unmatched demand.
- `docs/FLIGHT_OPERATIONS.md`; architecture, data dictionary and README updated.

### Model assumptions

- All flights are synthetic and require a gate. Boarding starts 40 minutes before
  departure and closes 10 minutes before; a gate is occupied from 50 minutes before to
  20 minutes after departure.
- Gate allocation processes flights by `(departure, flight_id)` and takes the first gate
  (by facility ID) with no overlapping interval; half-open intervals allow touching
  endpoints.
- Passenger matching uses destination only, not M2 preferred departure times, which are
  not a verified schedule.
- Outcome precedence: `no_scheduled_flight`, `no_gate`, `late_boarding`, `no_seat`;
  M4-unresolved passengers are `not_processed`. No admitted passenger is dropped.

### Actual scenario outputs (seed 202, 8h window)

| Scenario | Flights | Allocated | Unallocated | Gate util. | Boarded | No seat | Late | No gate | No flight | Not processed | Load factor |
|---|---|---|---|---|---|---|---|---|---|---|---|
| flight_normal | 13 | 13 | 0 | 0.2305 | 318 | 0 | 205 | 0 | 0 | 2 | 0.134746 |
| flight_gate_constrained | 13 | 9 | 4 | 0.4201 | 258 | 0 | 144 | 121 | 0 | 2 | 0.155422 |
| flight_bottleneck | 13 | 13 | 0 | 0.3688 | 275 | 0 | 120 | 0 | 0 | 130 | 0.116525 |
| flight_overbooked | 13 | 13 | 0 | 0.2305 | 291 | 27 | 205 | 0 | 0 | 2 | 0.146970 |
| flight_unmatched | 12 | 12 | 0 | 0.2122 | 302 | 0 | 200 | 0 | 21 | 2 | 0.137273 |

No gate conflicts in any scenario. Overbooked BLR flights board 20 of 10+10 seats; the
unmatched scenario has 21 VIE passengers with no scheduled flight. The bottleneck
scenario has 130 passengers still processing at the horizon versus 2 in normal operations,
reducing boardings from 318 to 275.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **285 passed in 23.43s** (232 M1–M4 tests +
  53 M5 unit/integration tests).
- All five `scripts/run_flights.py` scenarios exit 0 and write the five output files.
- Same scenario + seed twice → identical `flight_summary.json` and boarding fingerprint
  `a81483249b5fdd1abc063a5a02228e1243d1ec5c4ef8a61c2d37b4fc60ee1bc4` for
  `flight_normal`.
- `flight_normal`, `flight_gate_constrained`, `flight_overbooked` and `flight_unmatched`
  share flow fingerprint `daba5dc51a06137d861376f1256699d6c239610045c0ad1b907594472d7d00b8`
  because they share demand and processing infrastructure; gates/schedule are the
  controlled differences.
- Gate allocation is deterministic and conflict-free (tests and scenario summaries).

### Commit

Milestone 5 implementation commit: `45211bc (19 files changed). The working tree was clean after the commit.`.

### Known limitations

- The schedule is synthetic; the validated staged flight file is intentionally unused.
- Preferred departure is not used for matching; all flights require a gate.
- Gate allocation is greedy, not optimal; no gate changes, towing or terminal constraints.
- Boarding has no service time, cabin assignment, no-shows or cancellations.
- Load factors are low because synthetic seat supply greatly exceeds demand.
- Late boarding is high because the demand window extends to the end of the flight
  schedule; this is a scenario property, not a real-world rate.
- No fares, fleet assignment, rebooking, optimisation or frontend.

---

## State before Milestone 6 (recorded before implementation)

- `git status` clean at `c5e1e0a` (M5 implementation `45211bc`).
- Inspected the M3 infrastructure facade (`AirportInfrastructure`, immutable state,
  validated actions), the M4 `run_flow` result (passenger timestamps, summaries) and the
  M5 `run_flights` result (gate allocations, boarding outcomes) before writing any adapter.
- The frontend had no existing code; React + TypeScript + PixiJS were chosen per the
  agreed architecture. No second simulation implementation was written.
- `fastapi`, `uvicorn` and `httpx` were available in `.venv`; they are declared in
  `requirements.txt` and are not smuggled in from global packages.

## Milestone 6 outcome — complete

### Delivered

- `api/sessions.py` — `GameSession` (one immutable engine infrastructure plus playback
  state, per-session `RLock`) and `GameSessionManager` (in-memory registry, playable
  scenario whitelist, WebSocket subscriber queues). Snapshots, facility rows, baseline
  snapshot, bottleneck rule and playback counts are derived from engine results; the API
  contains no simulation formulas.
- `api/app.py` — FastAPI app: health, scenario list, create game, snapshot, construct,
  upgrade, dry-run preview, simulation controls (`start`/`pause`/`resume`/`advance`/
  `reset`) and `/ws/games/{game_id}`. Pydantic validates every body; invalid transitions
  and engine refusals return 400/404 without mutating state. Compute runs in a threadpool.
- `frontend/` — Vite + React + TypeScript UI with a PixiJS schematic terminal scene,
  facility inspector/builder fallback (not dependent on pixel clicks), budget preview,
  playback controls, bottleneck card, flow metrics, flight/gate/boarding tables and a
  compared-with-start table. It renders snapshots only and polls/sockets the backend.
- `docs/API.md`, `docs/GAME.md`, README/architecture updates, `scripts/smoke_game.py`,
  `tests/api/test_game_api.py`, `tests/api/test_session_units.py`.

### Session and playback policy

- Single-player in-memory sessions; no auth, persistence, multiplayer or database. Sessions
  are lost on process restart and are not shared across workers.
- `start` computes one deterministic engine window for the current infrastructure and
  begins playback at minute 0. `pause`/`resume`/`advance` move a playback clock across
  recorded timestamps; `advance` is clamped to the scenario horizon. Any construction or
  upgrade clears the recorded run so results always match current infrastructure.
- `reset` restores the scenario's initial facilities/budget and clears run state.
- WebSocket clients receive a complete snapshot immediately on connect, so reconnects do
  not depend on transient events; polling `GET /snapshot` is the fallback.
- Bottleneck hint priority is documented in `docs/GAME.md` and computed only from measured
  metrics (gates, seats, waiting-area blocking, highest mean check-in/security wait,
  unresolved processing).

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **301 passed in 87.89s** (285 M1–M5 tests +
  16 M6 API/session tests).
- `cd frontend && npm run build` (`tsc --noEmit && vite build`) → exit 0, 782 modules,
  production bundle written to `frontend/dist` (gitignored).
- Live API on port 8123, then
  `.venv/Scripts/python.exe scripts/smoke_game.py --base-url http://127.0.0.1:8123` →
  `SMOKE PASSED`: created `flight_normal` with INR 30,000,000 budget and 8 check-in
  counters; previewed and built a security lane (INR 1,500,000 capex, budget INR
  28,500,000, 2→3 lanes); started the run (13 flights, 13 gated, 318 boarded, 205 late,
  2 not processed, bottleneck check-in); advanced to minute 120; reset restored budget,
  facilities and clock.
- The browser UI was **not** driven automatically. Only the build, typecheck, API tests and
  the HTTP smoke test were executed.

### Known limitations

- Playback is one pre-computed deterministic window, not a continuously stepping live
  simulation; construction affects the next run only.
- No save games, authentication, multiplayer or deployment.
- The PixiJS scene is a schematic terminal footprint; passenger dots are real stage counts,
  not individual avatars.
- Browser reconnect behaviour is implemented and documented but was not exercised in an
  automated browser.
- No optimisation recommendations or plan acceptance (Milestone 7).

---

## State before Milestone 7 (recorded before implementation)

- `git status` clean at `bb2ad3e` (M6). M3 infrastructure state is immutable and exposes
  validated construct/upgrade actions, budgets and per-unit capacity; M4 `run_flow` and
  M5 `run_flights` accept an injected infrastructure state and return per-passenger
  timestamps plus summaries.
- `flight_bottleneck` starts with 2 counters, 1 lane, 5 gates and 2 waiting areas and has
  measured waiting, so it is a meaningful optimisation base. `flight_gate_constrained`
  has scarce gates and is used to exercise the no-gate term.
- No solver dependency exists in the project. The search is implemented in pure Python
  over engine-evaluated plans; no scipy/pulp dependency was added.

## Milestone 7 outcome — complete

### Delivered

- `optimisation/plans.py` — immutable `Plan` of construction/upgrade counts and
  `realise_plan`, which replays the plan through the real M3 transactions. Canonical
  order: construct by type, then upgrade the lowest-numbered eligible units. Engine
  refusal (limit, prerequisite, budget, capacity ceiling) produces an explicit infeasible
  result and never changes the caller's state.
- `optimisation/evaluation.py` — documented objective, metric extraction and
  `evaluate_plan`, which runs the real M4/M5 engine for every validation seed. No
  surrogate or analytic waiting formula is used.
- `optimisation/solver.py` — beam search over single engine-validated actions, the
  no-investment and deterministic greedy-bottleneck baselines, budget override and
  solver metadata. Finalists are re-evaluated on separate validation seeds.
- `optimisation/reporting.py` and `scripts/optimise_airport.py` — auditable text and JSON
  output with plan actions, final inventory, capex, feasibility, objective components,
  passenger metrics, baselines, seeds, runtime and solver status.
- `docs/OPTIMISATION.md`; README, architecture and structure tests updated.

### Formulation

Decision variables are construction counts and upgrade counts per facility type.
Constraints are the M3 capital budget, facility limits, prerequisites and upgrade
ceilings. The objective is a documented sum of waiting-time cost (INR 25 per
passenger-minute), horizon operating cost, a 2% capital charge, unresolved-passenger
penalty (INR 1,000) and no-gate penalty (INR 5,000), averaged over validation seeds.
Every weight is a synthetic assumption.

### Actual results (search seed 202; validation 202–204)

`flight_bottleneck`:

| Policy | Objective (INR) | Capex (INR) | Mean wait | p95 | Unresolved | Boarded | No gate |
|---|---:|---:|---:|---:|---:|---:|---:|
| No investment | 353,449 | 0 | 4.76 | 38.57 | 120 | 271 | 0 |
| Greedy bottleneck | 271,880 | 4,250,000 | 0.02 | 0.25 | 2 | 310 | 0 |
| Optimiser | 173,462 | 1,100,000 | 0.16 | 1.29 | 1 | 310 | 0 |

Recommended plan: construct 2 check-in counters; upgrade 2 counters and 1 security lane.
Final inventory 4 counters (one partly upgraded), 1 lane, 5 gates, 2 waiting areas;
91 plan evaluations in 28.0 s.

`flight_gate_constrained` (default weights):

| Policy | Objective (INR) | Capex (INR) | Boarded | No gate |
|---|---:|---:|---:|---:|
| No investment | 767,573 | 0 | 243 | 127 |
| Greedy bottleneck | 572,880 | 18,500,000 | 310 | 0 |
| Optimiser | 457,573 | 8,000,000 | 289 | 29 |

Recommended plan: one additional gate (91 evaluations, 45.0 s). The optimiser accepts
some denied boarding because the gate's capital charge and operating cost exceed the
remaining no-gate penalty under the stated synthetic weights; this is reported, not
hidden.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **321 passed in 50.39s** (301 M1–M6 tests +
  20 M7 plan/evaluation/solver tests).
- Optimiser tests cover engine-validated construction/upgrade realisation, budget and
  facility-limit refusal, upgrade ceilings, deterministic repeat runs, baseline validity,
  no mutation of active state, infeasible zero budget, objective recomputation from
  reported components, and equality with exhaustive enumeration on a one-action
  instance.
- `scripts/optimise_airport.py` ran on both scenarios and wrote a JSON result to
  `data/processed/optimisation_runs/` (gitignored); the JSON was reloaded and its plan,
  objective, capex, seeds and baseline objectives were checked.

### Known limitations

- Beam search is a heuristic; no global optimality is claimed. Exhaustive verification is
  limited to small instances.
- Demand uncertainty in M7 is seed variation at fixed demand intensity; M8 varies demand
  levels and uses repeated seeds.
- The objective ignores revenue and fares; all weights are synthetic.
- The optimiser is CLI-only. No recommendation is shown or auto-built in the game UI.

## Milestone 7 closeout — verified, complete

### What was checked

- Re-read `optimisation/plans.py`, `evaluation.py`, `solver.py`, `reporting.py`, the CLI and
  the 20 M7 tests against the committed `2c63889` tree.
- Full suite: **321 passed** in 55.89 s.
- Re-ran `scripts/optimise_airport.py` on `flight_bottleneck` and
  `flight_gate_constrained`. Every documented figure reproduced exactly: objective
  173,461.72 / 457,572.95 INR, capex 1,100,000 / 8,000,000 INR, both baselines, and the
  accepted 29 no-gate passengers in the gate-constrained case.
- Loaded both saved JSON results. Recomputed each seed's objective from its five reported
  components (max error < 1e-6), recomputed capex from the engine action receipts
  (equal), checked `starting_budget − capex == available_budget_after`, and replayed each
  plan through `realise_plan` from the JSON alone. Replay was feasible and matched the
  saved final infrastructure dict and capex.
- Confirmed metric provenance: every per-seed row carries an M4 `flow_fingerprint` and an
  M5 `boarding_fingerprint`, so no figure is a surrogate or a hardcoded constant.
- Confirmed the optimisation package contains no capacity, cost or queueing formula of its
  own; feasibility and capex come from M3 transactions and performance from M4/M5 runs.

### Assumptions and limitations recorded

- Search seed 202 is also the first validation seed, and the recommendation is selected
  on the validation seeds. Per-seed spread is reported, but this is not an out-of-sample
  estimate. M8 introduces disjoint planning/evaluation seeds.
- Reported `p95_wait_minutes` is the maximum per-stage p95, not a pooled p95.
- Horizon operating cost applies the final inventory's hourly cost to the whole window.
- The greedy baseline reads its bottleneck from the first search seed only.
- All weights, capacities and costs remain synthetic; no revenue or calibration.

### Commit

M7 verification commit `27a635b` (documentation and one clarifying comment only). The
working tree was clean at the M7 commit; the separately started M8 work was stashed and
kept out of this commit.

---

## State before Milestone 8

- `git status` clean at `af7a8a7`. M7 engine committed at `2c63889` and verified at
  `27a635b`; all 321 M1–M7 tests passed.
- A partial M8 start existed uncommitted (solver entry point accepting an in-memory
  scenario plus four `experiments/` modules). It had no configs, CLI, plots, tests or
  documentation, and it reused the evaluation seeds for optimiser plan selection. It was
  kept out of the M7 commits, reviewed and completed rather than rewritten.
- Inspected the M7 solver, objectives, scenario loader, flow service-time config and the
  M2 demand-intensity semantics before extending anything.

## Milestone 8 outcome — complete

### Delivered

- `experiments/config.py` — validated, hashed experiment grids with demand, budget,
  service-variability, policy and seed dimensions; strict JSON schema; **planning seeds
  are required and must be disjoint from evaluation seeds**.
- `experiments/variants.py` — scenario variants that override only the declared factors
  and re-validate the scenario.
- `experiments/runner.py` — append-only, resumable raw recording with a config-hash guard,
  per-cell cached plans/states, failure records instead of hidden exceptions, and
  out-of-sample evaluation (planning seeds 201–203; evaluation seeds 101–105).
- `experiments/aggregate.py` — grouped mean/SD/95% Student-t CI, latest-record-wins,
  invalid/missing/failed accounting, and **paired per-seed policy differences** with
  intervals. Writes `summary.json` and `summary.csv`.
- `experiments/plots.py` — seven publication-style figures built only from saved results:
  waiting time, operating cost, throughput, completion rate, objective vs demand,
  capex vs performance, and per-seed objective distributions.
- `scripts/run_experiments.py` — run / `--aggregate-only` / `--plots-only` / `--force`
  CLI; exits non-zero for incomplete or failed experiments.
- Configs `data/experiments/main_grid.json` and `data/experiments/service_variability.json`.
- `docs/EXPERIMENTS.md`; README and architecture updated; `tests/experiments/` (22 tests)
  plus an in-memory/path solver equivalence test.
- Saved artifacts under `research/experiments/results/`: manifests, raw JSONL, summaries,
  CSV and PNGs for both experiments.

### Results actually produced

Main grid (3 demand levels × 2 budgets × 3 policies × 5 seeds = 90/90 successful runs):

| Demand | Budget | Policy | Objective (INR) | Capex (INR) | Mean wait | Boarded |
|---|---|---:|---:|---:|---:|---:|
| low | both | No investment | 144,292 ± 3,647 | 0 | 0.35 | 138.0 |
| low | both | Greedy | 149,432 ± 1,076 | 250,000 | 0.09 | 139.0 |
| low | both | Optimiser | 144,292 ± 3,647 | 0 | 0.35 | 138.0 |
| base | both | No investment | 387,642 ± 36,441 | 0 | 5.54 | 276.0 |
| base | both | Greedy | 178,503 ± 14,451 | 500,000 | 0.63 | 325.0 |
| base | both | Optimiser | 174,024 ± 3,172 | 1,100,000 | 0.19 | 328.8 |
| peak | tight | No investment | 624,443 ± 44,488 | 0 | 8.14 | 354.4 |
| peak | tight | Greedy | 314,654 ± 46,872 | 2,250,000 | 1.16 | 455.6 |
| peak | tight | Optimiser | 280,556 ± 49,856 | 1,350,000 | 0.98 | 459.0 |
| peak | standard | Greedy | 517,250 ± 1,682 | 16,000,000 | 0.04 | 470.8 |
| peak | standard | Optimiser | 280,556 ± 49,856 | 1,350,000 | 0.98 | 459.0 |

Service variability (30/30 successful): optimiser 174,024 ± 3,172 (baseline CV) and
176,133 ± 2,850 (high CV); greedy 178,503 ± 14,451 and 208,521 ± 2,312; no investment
387,642 ± 36,441 and 379,956 ± 30,252.

Paired per-seed differences (baseline minus optimiser):

- Low demand, greedy: +5,140 INR [2,441, 7,839] — greedy investment is worse.
- Base demand, greedy: +4,479 INR [−7,632, 16,590] — **no demonstrated difference**.
- Peak tight, greedy: +34,099 INR [28,234, 39,963].
- Peak standard, greedy: +236,694 INR [186,623, 286,766].
- High service variability, greedy: +32,387 INR [30,807, 33,968].
- No investment is worse in every cell except low demand, where the optimiser also
  chooses the empty plan.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **344 passed** in 57.90 s (321 previous + 22
  experiment tests + 1 solver equivalence test).
- `scripts/run_experiments.py --config data/experiments/main_grid.json` → 90/90 runs,
  0 failed, 0 missing; 7 figures + index written.
- `scripts/run_experiments.py --config data/experiments/service_variability.json` →
  30/30 runs, 0 failed.
- `--aggregate-only` rebuilt both summaries from raw records and still reported 90/90 and
  30/30; `--plots-only` regenerated all figures from saved output.
- Figure files were opened and visually checked; capex tick labels and demand markers were
  corrected after the first render.
- Every figure/number in `docs/EXPERIMENTS.md` is read from `derived/summary.json`.

### Commit

Milestone 8 implementation commit `b35bef0` (45 files, 8,669 insertions). The working tree
was clean after the commit.

### Known limitations

- All data is synthetic; one scenario, one airport, one 8-hour horizon, five evaluation
  seeds. No claim of statistical significance is made.
- Optimiser performance is out-of-sample with respect to seed realisation, but each cell's
  plan is optimised at that cell's demand intensity.
- Beam search remains a heuristic; construction is instantaneous; no revenue or fares.
- Experiments run sequentially; plan search dominates wall-clock time.
- The service-variability experiment varies only check-in/security CV at base demand.

---

## State before Milestone 9

- `git status` clean at `80d20f7`; M8 implementation `b35bef0` with 348 tests passing at the
  start of M9 work and committed experiment artifacts under
  `research/experiments/results/`.
- No paper or LaTeX source existed. No LaTeX engine is installed in the environment.
- Inspected the M8 summaries, raw records, figures and documentation before writing any
  manuscript text.

## Milestone 9 outcome — complete

### Delivered

- `paper/main.tex` — Overleaf-compatible manuscript: title and abstract, plain-language
  problem statement, research questions and contributions, related work with a verified
  reference list, simulation model, mathematical optimisation formulation, search method
  and baselines, experimental design, results, discussion, threats to validity,
  conclusion and data/code statement.
- `paper/generated/` — main results table (18 cells), paired-comparison table, service
  table, facility-parameter table, 96 numeric/text macros and a provenance header.
- `paper/figures/` — seven byte copies of the committed M8 figures.
- `scripts/render_paper_assets.py` — reproducible generator that reads the saved
  summaries, configs, catalogue, scenario and raw seed values; refuses incomplete
  experiments; records git commit, Python version, platform and config hashes.
- `paper/README.md` — Overleaf instructions and the source mapping for every table and
  figure.
- `tests/experiments/test_paper_assets.py` — 4 tests tying macros, row counts, inputs,
  figures and hashes back to the saved summaries.
- `docs/AUDIT.md` — full repository audit (tests, reproducibility, provenance,
  architecture, dependencies, security, Git, paper validation, blockers).
- `requirements.txt` — `pydantic` declared explicitly (the API imports it directly).
- README documentation index and repository tree updated.

### Paper content and honesty constraints

- Every result in the manuscript is a macro with no retyped result number. The only
  hand-written figures are method constants and design facts (for example the 0.5-minute
  greedy threshold).
- Results are described as synthetic simulation outputs throughout; no novelty or
  real-airport claim is made.
- No p-values are computed and no significance claim is made. The base-demand
  optimiser-versus-greedy comparison is reported explicitly as indistinguishable
  (paired interval includes zero).
- References were checked online where there was any   doubt: Odoni and de Neufville (1992),
  Transportation Research Part A 26(1):27–35, and ACRP Report 25 (2010) were verified;
  the remaining references are standard queueing, simulation, optimisation and design
  texts.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **348 passed**, 1 benign Starlette/httpx
  deprecation warning, 95.43 s.
- `cd frontend && npm run build` → exit 0, production bundle written to `frontend/dist`.
- `python -m pip check` → no broken requirements.
- Re-ran the service-variability experiment from scratch into a temporary directory:
  30/30 runs, identical run keys, and identical status, plan, seed and metric values;
  derived summary identical apart from the raw-source path. Temporary output removed.
- `python scripts/render_paper_assets.py` → six generated tex files and seven figure
  copies; rerun is idempotent.
- Paper static checks: all `\input` targets and seven figures exist, braces balance, every
  capitalised macro used is defined except math symbols.
- Documentation link scan across README, docs and progress: no broken relative links.
- Secret scan of tracked files: `.env` ignored and untracked; only the placeholder URL in
  `.env.example`/README matches a connection-string pattern; no keys or private keys.
- `docs/AUDIT.md` records the CORS-localhost deployment blocker, absent persistence/auth,
  and the uncompiled-paper limitation.

### Commit

Milestone 9 implementation commit `6b08a52` (21 files, 1,698 insertions). The working
tree was clean after the commit.

### Known limitations

- **The paper has not been compiled**: no LaTeX engine is available locally. Layout,
  overfull boxes and float placement are unverified until it is built on Overleaf.
- Synthetic data, one airport, one 8-hour horizon, five evaluation seeds; heuristic
  search; no revenue or calibration. See the paper's threats-to-validity section.
- CORS remains localhost-only; no persistence, authentication, migration or deployment
  configuration exists yet.
- The old Streamlit service has not been identified or changed.

---

## Deployment readiness — prepared, not deployed

### Inspected before changing anything

- Frontend: Vite/React/TypeScript/PixiJS, `npm run build` writes `frontend/dist`, dev server
  proxies `/api` and `/ws` to port 8000, `VITE_API_BASE`/`VITE_WS_BASE` are build-time
  variables with a same-origin fallback.
- Backend: FastAPI, `GET /api/health`, optional static mount of `frontend/dist`, WebSocket
  `/ws/games/{id}` plus polling fallback. All session state is process memory; nothing is
  written to disk and no database is used.
- No `render.yaml` or other Render configuration existed. CORS was hardcoded to localhost.

### Changes

- `api/app.py` — `CORS_ORIGINS` environment variable (comma separated, bare hosts
  normalised to `https://`, local defaults when unset/blank).
- `frontend/src/api.ts` — `VITE_API_BASE` accepts a full origin or bare host; the
  WebSocket URL is derived from it when `VITE_WS_BASE` is absent.
- `render.yaml` — free Python web service (`ganges-airport-api`, health check
  `/api/health`, `uvicorn api.app:app --host 0.0.0.0 --port $PORT`) and free static site
  (`ganges-airport-web`, root `frontend`, `npm ci && npm run build`, publish `./dist`,
  SPA rewrite). No database, disk or paid plan.
- `frontend/.env.example`, `.env.example` — documented non-secret configuration.
- `tests/api/test_cors.py` — 4 CORS configuration tests.
- `docs/DEPLOYMENT.md` — readiness report, exact env vars, free-tier behaviour, deploy
  steps and post-deploy checklist.
- README documentation index updated.

### Local verification actually run

- `cd frontend && npm run build` → exit 0.
- Live uvicorn on a free port with `CORS_ORIGINS=https://ganges-airport-web.example`:
  health 200 `{"status":"ok"}`; allowed-origin preflight 200 with the matching
  `access-control-allow-origin`; disallowed origin 400; `/` served the built frontend
  (200).
- `scripts/smoke_game.py` against that server → `SMOKE PASSED` (create game, preview and
  build a facility, start, advance, reset).
- `.venv/Scripts/python.exe -m pytest -q` → **352 passed** after the CORS fallback fix,
  1 benign warning.
- `render.yaml` is written to the documented Blueprint schema but was not machine-parsed
  (PyYAML is not installed) and no Render service was created.

### Deployment status

**Not deployed.** No public URL exists, no Render service was created or modified, and no
claim about Render build/runtime is made. `docs/DEPLOYMENT.md` gives the manual steps that
require the repository owner's Render account: create the Blueprint, set `CORS_ORIGINS`
and `VITE_API_BASE` to the generated origins, rebuild the static site, then run the
post-deploy checklist.

### Limitations

- Free services sleep; sessions are lost on sleep or redeploy and are not shared across
  instances.
- No persistence or authentication yet, so saved airports and experiment histories are
  not available.
- The old Streamlit service is untouched and still needs identification before any
  retirement recommendation can be verified.

Deployment configuration commit: `9874d14` (CORS/API-base changes, `render.yaml`,
`docs/DEPLOYMENT.md`). The working tree was clean after that commit.

---

## Story scenario `/ideal` — complete

### Delivered

- `data/scenarios/ideal_morning.json` — "05:30 - The First Wave": a fictional Ganges
  International Airport morning shift with eight Ganges Airways departures (06:40–08:25 to
  BLR, ATQ, NAG, TIR, LHR, CDG, FRA, BCN), INR 25,000,000 capital, three check-in counters,
  one security lane, five gates and two waiting areas, demand intensity 1.6 and seed 731.
  Validated by the existing scenario loader.
- `frontend/src/IdealScenario.tsx` — briefing page with the opening story, passenger
  context, role, shift facts, live departure board read from the API, story beats,
  objectives and launch action.
- `frontend/src/App.tsx` — `/ideal` path handling: shows the briefing first, launches the
  real `ideal_morning` game on demand, and offers a **Mission brief** button in the game
  header. The normal `/` route still auto-starts `flight_normal`.
- `api/sessions.py` — `ideal_morning` added to the playable whitelist; the scenario list
  now exposes the real flight schedule, initial facilities and starting capital.
- `api/app.py` — explicit `GET /ideal` SPA entry so direct navigation and refresh work
  when FastAPI serves the built frontend.
- `frontend/src/types.ts`, `frontend/src/styles.css` — schedule types and briefing styling.
- `tests/api/test_ideal_scenario.py` — 4 tests covering the exposed schedule, committed
  initial state, runnability and the `/ideal` route. `tests/api/test_game_api.py` updated
  for the sixth scenario.
- `docs/IDEAL_SCENARIO.md`; README index updated.

### Story and player flow

05:30 handover, a morning wave, a long-haul push and a last departure frame the shift. The
player reads the board, takes the operations desk, builds or upgrades facilities, starts
the simulation, advances the clock, watches the measured bottleneck and boardings, and can
reset to try another plan. Story beats are explicitly labelled narrative flavour; demand,
queues, gates and boarding come from the existing engine.

### Verification actually run

- `cd frontend && npm run build` → exit 0.
- `.venv/Scripts/python.exe -m pytest -q` → **356 passed**, 1 benign warning.
- Headless Chrome (CDP) against local uvicorn: briefing rendered; **Take the operations
  desk** clicked; scenario selector became `ideal_morning`; **Start simulation** clicked;
  page showed `Running` with a live WebSocket; path stayed `/ideal`.
- Separate reload check: before and after `Page.reload`, `/ideal` rendered the briefing and
  the launch button at the same path.
- Headless screenshot reviewed: hero, handover facts, departure board and story beats
  render correctly.
- Existing API/game tests pass, including all previous scenarios.

### Commit

`/ideal` commit `3b94a53` (13 files). The working tree was clean after the commit.

### Limitations

- Story beats are fixed narrative text; there are no scripted operational events.
- One seed and one schedule; success is judged by the player from live metrics.
- Not deployed; the Render services still require the owner's account and environment
  values.

---

## Render deployment attempt and Streamlit retirement — blocked on account access

### Access check actually performed

- `git remote -v` → `github.com/Coder-Starcom/Ganges_AOC_Simulator.git`.
- `command -v render` → not installed.
- `RENDER_API_KEY` and `RENDER_TOKEN` → both absent.
- No Render service URL, service name or Streamlit URL is present in the tracked repository.

No deployment was attempted and no Render service was created, modified or suspended. No
public URL or deployment result is claimed.

### Deployment assets ready

- `render.yaml`: free Python web service `ganges-airport-api` and free static site
  `ganges-airport-web`, with health check, SPA rewrite for `/ideal`, and explicit env vars.
- Backend serves `GET /ideal` locally and CORS is environment-driven.
- Frontend reads `VITE_API_BASE` at build time and derives the WebSocket base.
- Local verification: production build, 356 tests, health/CORS/static checks, full
  `/ideal` launch in headless Chrome, and a game smoke test.

### Old Streamlit service

The service could not be identified because Render is not accessible from this
environment. It was **not** deleted or disabled, and `legacy/aoc/` is untouched. Exact
identification and suspension/deletion steps are in `docs/DEPLOYMENT.md` section 9. The
legacy airline P&L/IROPS/route dashboards are not reproduced by the new game, so permanent
deletion should wait for a product decision.

### Secret rotation reminder

The Neon connection string was exposed in an earlier session. Rotate the Neon password in
the Neon console before attaching the database to Render, then update the ignored local
`.env` and the Render environment variable. Do not commit or paste the new value. No
Neon migration, write or connection was performed in this task.

### Next actions requiring the owner

1. Rotate the exposed Neon password.
2. Create the Blueprint in the Render dashboard and set `CORS_ORIGINS` and `VITE_API_BASE`.
3. Rebuild the static site, run the section 6 checklist, and record the real URLs.
4. Identify the old Streamlit service, suspend it, verify the new app, then delete it.

---

## Aviation and simulator documentation suite — complete

### Delivered

- `docs/README.md` — learning path, document map, source-of-truth rules and the
  real-world / theory / project / fictional distinction.
- `docs/AVIATION_INDUSTRY.md` — actors, networks and route planning, load factor, airport
  revenue and cost drivers, codes, time zones, and what the project borrows or omits.
- `docs/AIRPORT_OPERATIONS.md` — landside/airside, terminal assets, gate versus stand,
  turnaround, the departing-passenger journey, queues, blocking and disruption.
- `docs/OPERATIONS_CONTROL.md` — shift monitoring, decisions, moving bottlenecks, and what
  a simulator can and cannot teach an operations team.
- `docs/OPERATIONS_RESEARCH.md` — DES and playback, Poisson demand, service capacity,
  Little's law, gates/boarding, the optimiser objective, experiments and reproducibility.
- `docs/IDEAL_SCENARIO.md` — rewritten “The First Wave” guide: every input, the route and
  flight design, facility/capital configuration, baseline behaviour, narrative versus
  mechanics, known inconsistencies and a source map.
- `docs/SYSTEM_GUIDE.md` — component diagram, `/ideal` request flow, scenario data,
  simulation pipeline, clock, metric and bottleneck definitions, local run and
  troubleshooting.
- `docs/RESEARCH_AND_LIMITATIONS.md` — experiment findings, the four project layers,
  missing real-world constraints and why results are not decision advice.
- `docs/GLOSSARY.md` and `docs/REFERENCES.md`.
- Reconciled stale claims in `README.md`, `docs/API.md` and `docs/GAME.md` (six playable
  scenarios, extended `/api/scenarios` fields, `/ideal` route, current milestone status).

No engine, scenario, API contract, UI, test, deployment or research result was changed.

### Sources used

- Foundational: Belobaba, Odoni and Barnhart (eds.), *The Global Airline Industry* (Wiley,
  2009), official Wiley page; ACRP Report 25 (2010); Little (1961).
- Current authoritative: ICAO Doc 9562 (2020), ICAO Doc 9082 (2024), ICAO safety-management
  SARPs, ICAO Doc 7910; ACI *Airport Economics 2023*; IATA air-traffic metrics (2024) and
  airport slots/WASG (2023); FAA AC 150/5300-13B (2022, Change 1 2024).
- Each entry in `docs/REFERENCES.md` states what it supports and its limits. The 2009 book
  is not used for current prices, regulations or statistics.

### Verification actually performed

- `.venv/Scripts/python.exe -m pytest -q` → **356 passed**, 1 benign Starlette/httpx
  warning.
- Local documentation link audit across 27 Markdown files: **173 links checked, 0 missing
  file targets, 0 missing heading anchors**.
- External URL check: all cited URLs returned HTTP 200 except the Wiley Online Library
  page and the DOI, which return 403 to automated clients. A Doc 7910 store URL returned
  404 and was replaced with ICAO's designators page (HTTP 200). Wiley/DOI details were
  confirmed through the publisher search listing, and the 403 limitation is recorded in
  the references.
- Scenario numbers in the guide were read from the committed JSON and code. A read-only
  baseline run of `ideal_morning` reproduced 948 admitted, 161 boarded, 90
  no-scheduled-flight, 449 late-boarding, 248 unresolved, 700/700 waiting-area occupancy
  and 11.80/0.30-minute mean check-in/security waits.
- Mermaid diagrams were checked against the component/data flow by inspection; no Mermaid
  renderer is installed, so they were not rendered to images.

### Remaining documentation gaps (recorded, not invented)

- No project note explains why ATH and VIE remain as demand routes without scheduled
  flights. The baseline shows 90 affected passengers.
- The scenario uses `DEL` / “Indira Gandhi International Airport” while the narrative is
  fictional Ganges International Airport.
- The briefing says check-in closes 40 minutes before departure; the engine has no check-in
  closure (boarding opens at −40 and closes at −10).
- The 280-passenger and 5-minute objective thresholds have no recorded derivation.
- Exact real-world construction, staffing and operating costs could not be established;
  the guides explain cost drivers and methods instead.

The documentation-only commit contains no application, scenario, test or deployment
changes.

## 2026-12-05 — Direction change: 3D digital twin and research dashboard

The Airport Tycoon direction is stopped. No tycoon repository, currency, building
upgrade loop or player progression will be added. The existing Ganges AOC engine,
experiments, optimisation code, API and deployment configuration are the product.

### Verified baseline before this phase

- `.venv/Scripts/python.exe -m pytest -q` → **356 passed**, 1 benign warning (last full
  suite before any new code).
- `cd frontend && npm run build` → exit 0, 465.19 kB main JS (146.41 kB gzip).
- Read-only `ideal_morning` reproduction: 948 admitted, 161 boarded, 70 unallocated-seat
  outcomes, 700/700 waiting-area occupancy, 248 unresolved at the horizon.
- `git status` was clean at HEAD `a05c804`. Only `visualisation/` is currently untracked.

### Milestone status

**M1 — audit and implementation plan: complete.** Engine exposes passenger state
timestamps (arrival, check-in/security queue entry, service start/complete, waiting-area
entry, blocking duration, boarding time) and gate allocations, but **no coordinates**.
API exposes game sessions only. Experiments artefacts are committed under
`research/experiments/results/`; optimisation is a synchronous solver with no progress
callbacks. Frontend is a three-column game dashboard with aggregate PixiJS panels.

**M2 — backend visualisation layer: in progress.** Added:

- `visualisation/layout.py` — deterministic schematic layout generated only from the
  engine inventory (counters, lanes, waiting areas, gates). No runway, baggage or
  immigration geometry because those are not modelled.
- `visualisation/tracks.py` — passenger tracks from real timestamps; queue slots from
  real FIFO rank; service at the engine-assigned channel; boarding at the allocated gate;
  aircraft only while a gate allocation exists.
- `visualisation/series.py` — bucketed queue/service/occupancy/utilisation series,
  exact queue peaks and derived event highlights.
- `visualisation/twin.py` — assembled twin payload and KPI summary.

Verified: `ideal_morning` produces 948 agent tracks, 8 aircraft, 241 series points,
0 non-monotonic tracks, and 1.46 MB JSON in 0.62 s. Unit tests for this layer are not yet
written.

**M3–M9: not started.** Research API, integration tests, shell/design system, Three.js
scene, replay clock, research workspaces, frontend tests and screenshots remain.

### Resuming at

M2 tests, then the additive `research` API (M3) and backend integration verification
(M4). Frontend work follows only after the API contracts pass.

### Correction after verification — 2026-12-05

The earlier note that M2 tests and M3 were "not started" is superseded by the actual
repository state:

- **M2 complete and tested.** `tests/visualisation/test_twin.py` → **9 passed**
  (deterministic layout, inventory-only facilities, monotonic tracks, queue-rank
  timing, assigned-channel service positions, gate-door boarding, engine-consistent
  series, allocation-only aircraft, explicit not-modelled assumptions).
- **M3 complete and tested.** `api/research.py` + `research/dashboard.py` add
  scenarios, runs, persisted twin payloads, exports, experiment artefacts and
  background optimisation jobs. `tests/api/test_research_api.py` → **9 passed**
  including run/twin consistency (948 agents), CSV/JSON exports, committed
  experiments (90/90 runs, 18 groups), optimisation lifecycle + materialisation,
  and an unchanged legacy `/api/health` + `/api/scenarios` check.
- **M4 verified.** Real engine → twin payload → API: 948 admitted, 161 boarded,
  1.24 MB twin, 8 aircraft; optimisation (beam depth 0 control) completed in 5.9 s,
  persisted, and materialised into a replayable run.

**Resuming at M5** (design system and application shell), then M6–M9. The frontend
still contains the old game dashboard. `three@0.170` is installed; the test runner
install was interrupted by the earlier disk exhaustion and is being retried with
4 GB free.

## Phase log (resumed)

| Phase | TODO IDs | Status | Verification | Commit |
|---|---|---|---|---|
| P-01 twin layer | TWIN-01..05 | Complete | `pytest tests/visualisation` → 9 passed; full suite → 374 passed | `ae599f4` |
| P-02 research API | API-01..04, INT-01 | Complete | targeted API+twin → 18 passed; full suite → 374 passed | `e9b67cb` |
| P-03 frontend shell + client | UI-01, UI-02 | Complete | `npm run typecheck`, `npm run build` | `5e89080` |
| P-04 digital twin + workspaces | TWIN-UI-01..04, RES-01..06 | Complete | `npm test` → 17 passed; production build; 7 headless captures | `5e89080` |
| P-05 tests/screenshots/docs | TEST-01..03, DOC-01..02 | Complete | full backend 374 passed; frontend 17 passed; 7 screenshots regenerated | `eae450b` |
| P-06 results comparison guard | RES-07 | Complete | typecheck + build; screenshot review | `f3b073f` |
| P-07 log sync (final commit hashes) | DOC-02 | Complete | `git log` / `git status` verification | `2a03e07` |
| P-08 deployment API fix | API-05 | Complete | 22 frontend tests; split-origin browser check; 13 API tests | `aceff89` |
| P-09 workstation documentation | DOC-03 | Complete | typecheck; local link check | `7bc1fda` |
| P-10 game cleanup | CLEAN-01 | Complete | 354 backend, 22 frontend, typecheck and build | `5d98731` |
| P-11 final verification/log sync | CLEAN-02 | Complete | full suites rerun on cleanup commit; route probes | this commit |

### Completed phase: P-03/P-04 — frontend design system, shell, 3D twin and workspaces

Files created in this phase: `frontend/src/types.ts`, `api.ts`, `lib/format.ts`,
`lib/twin.ts`, `lib/router.ts`, `state/Workspace.tsx`, `components/AppShell.tsx`,
`components/TwinViewport.tsx`, `components/SceneWorkspace.tsx`, `components/ui.tsx`,
`components/Charts.tsx`, `pages/*.tsx`.

Acceptance criteria:

- `npx tsc --noEmit` and `npm run build` pass.
- The shell exposes all seven workspaces and a replay clock; live pause does not exist.
- The 3D view renders only inventory-backed facilities and gate-allocated aircraft.
- Aggregation preserves exact counts.
- Frontend tests cover interpolation, aggregation, formatting and shell empty states.

All acceptance criteria are met. `App.tsx`, `main.tsx`, the design system and tests
were completed; the obsolete game components were removed. Verification and commit
results are recorded in the final section below.

### Resume P-03/P-04 verification and commits — 2026-12-06

Current state: backend phases are implemented and previously verified; the frontend
redesign is implemented and typechecks/builds, with 17 unit/UI tests passing. Two
obsolete game UI components (`AirportScene.tsx`, `IdealScenario.tsx`) were removed
because the new shell replaces them; the legacy game API remains untouched.

Next actions in this resume:

1. Re-run backend twin/API tests after the final layout changes.
2. Run frontend typecheck, tests and production build.
3. Commit P-01 (twin layer), P-02 (research API), P-03/P-04 (frontend redesign)
   separately.
4. Regenerate the baseline twin, capture all seven screenshots, update README/API docs
   and the phase table, then commit P-05.

## Final verification and commits — 2026-12-06

### Commits

| Phase | Commit | Contents |
|---|---|---|
| P-01 twin layer | `ae599f4` | `visualisation/` (layout, tracks, series, twin), `tests/visualisation/` |
| P-02 research API | `e9b67cb` | `api/research.py`, `research/dashboard.py`, `api/app.py`, API tests, ignored run storage |
| P-03/P-04 frontend | `5e89080` | Shell, design system, 3D twin, seven workspaces, typed client, frontend tests, removal of obsolete game components |
| P-05 docs/screenshots | `eae450b` | README, research API reference, seven captures, CDP capture script, final log |
| P-06 comparison guard | `f3b073f` | Same-scenario default and cross-scenario warning in Results |

`git show --stat` was inspected before each commit; only the intended phase files
were staged. No existing commit was amended, no history rewritten and nothing was
pushed or deployed.

### Verification actually run

- `.venv/Scripts/python.exe -m pytest -q` → **374 passed**, 1 Starlette deprecation
  warning, 142.38 s. This is the full backend suite, including twin, API,
  optimisation and experiment integration.
- `cd frontend && npm test` → **17 passed** (3 files).
- `cd frontend && npm run typecheck` → passed.
- `cd frontend && npm run build` → passed; Three.js remains a separate lazy chunk.
- Real run on the committed code: `run_ideal_morning_s731_d5556b7d5d`, 948 admitted,
  161 boarded, 8 flights, 5 gates, 3 check-in counters.
- Real depth-4 optimisation (`flight_bottleneck`, seed 202, budget ₹2.0 Cr, beam 2):
  completed in 40.7 s, recommended 2× construct + 1× upgrade check-in counter,
  mean objective ₹1,74,068, capital ₹5.8 L, **50.75% improvement vs no investment**,
  59 plan evaluations, global optimality not claimed.
- Seven screenshots captured from the built UI against the running API; the 3D
  canvas is present in the overview and operations images.

### Screenshots (`docs/screenshots/`)

| File | Bytes |
|---|---|
| `overview.png` | 433,287 |
| `operations.png` | 456,952 |
| `scenarios.png` | 198,706 |
| `experiments.png` | 188,233 |
| `optimisation.png` | 191,104 |
| `results.png` | 143,946 |
| `documentation.png` | 171,150 |

`scripts/capture_screenshots.py` drives one headless Chrome over CDP because the
one-shot `--screenshot` process does not exit on WebGL pages. It waits for the
route marker and rendered canvas, then writes the PNG. `CHROME_PATH` and
`DASHBOARD_URL` override the defaults.

### Corrections made during final review

- Results previously compared a 948-passenger morning run with a 525-passenger
  bottleneck run as if like-for-like. Default selection now prefers runs from the
  same scenario, and a visible warning appears whenever scenario ids or window
  lengths differ. Committed separately in `f3b073f`.
- Added a second `ideal_morning` run (seed 732) so the default Results comparison
  is valid without hiding the cross-scenario warning.
- Aircraft overlapped at adjacent gates; gate pitch is now 26 m and the aircraft
  model is scaled to fit. The floating airport sign sprite was removed.
- The screenshot harness initially captured the lazy chunk loading state; it now
  requires `.twin-viewport canvas` before capture.

### Documented limitations (not blockers)

- Engine is batch-only: there is no live mode and no live pause. The UI is
  **Historical replay** and says so; no fake live status exists.
- The 3D terminal is schematic and inventory-derived. Passenger positions are
  interpolated between recorded timestamps; runway, baggage and immigration are
  not modelled or rendered.
- Data, schedule, capacities and costs remain synthetic assumptions.
- Optimisation is beam search, not a global-optimality proof.
- Research runs and jobs persist under `data/processed/` (gitignored), not in a
  database; the workstation is single-worker and unauthenticated.
- The retained legacy dashboard/game routes are untouched but are not the research
  workstation.

### Next phase

No unfinished implementation phase remains. P-05 commits the screenshots,
README/API documentation and capture script; P-06 commits the Results comparison
guard; P-07 records the final hashes. Optional future work, not started: durable
database-backed run storage, authentication, and a server-side screenshot job.

## API failure hotfix — 2026-12-06

### Reproduction against the deployed services

Actual requests (not inferred):

| Request | Result |
|---|---|
| `https://ganges-airport-web.onrender.com/api/health` | `200`, `Content-Type: text/html`, body starts `<!doctype html>` |
| `https://ganges-airport-web.onrender.com/` | `200`, SPA `index.html` |
| `https://ganges-airport-api.onrender.com/api/health` | `200`, `application/json`, `{"status":"ok"}` |
| `https://ganges-airport-api.onrender.com/` | `404`, `application/json`, `{"detail":"Not Found"}` (expected; no root route) |
| Deployed `/assets/index-BIKoPMI2.js` | contains `/api/research/scenarios`, no API origin string |
| CORS preflight from the web origin | `200`, `access-control-allow-origin: https://ganges-airport-web.onrender.com` |

The Render static site rewrites `/*` to `/index.html`, so every relative `/api/...`
request returns `200 text/html`. The client then attempted `response.json()` on
HTML, producing `Unexpected token '<', "<!doctype "...`. The health request was
also HTML, which is why the header showed **API offline** even though Render's
health check on the API service logged `200 OK`.

### Root cause

`frontend/src/api.ts` used relative paths exclusively. The Render blueprint,
`.env.example` and `docs/DEPLOYMENT.md` all specify a build-time `VITE_API_BASE`,
but the frontend rewrite never read it. This was a client-side regression, not a
missing backend endpoint and not the API root 404.

### Fix

- `frontend/src/api.ts` reads `VITE_API_BASE`, normalises a full origin or bare
  host (adds `https://`, strips trailing slashes) and prefixes every API request
  and export link.
- Empty value keeps same-origin behaviour for `uvicorn` serving `frontend/dist`.
- Non-JSON responses now raise an actionable `ApiError` naming the URL, content
  type and `VITE_API_BASE`, instead of a raw JSON syntax error.
- `frontend/src/lib/__tests__/api.test.ts` adds 5 regression tests: base
  normalisation, configured origin, export links, same-origin fallback, and the
  HTML-response diagnostic.

### Verification

- `cd frontend && npm test` → **22 passed** (4 files; 5 new API tests).
- `npm run typecheck` → passed.
- Production build with `VITE_API_BASE=http://127.0.0.1:8000` embeds the origin.
- Split-origin reproduction (Vite preview on `:5173` with SPA fallback, API on
  `:8000`): a headless browser loaded scenarios, optimisation and overview.
  Network records showed `200 application/json` for `/api/health`, scenarios,
  runs, experiments, `/optimisations`, scenario detail, and the twin payload;
  zero load failures and no "Something went wrong"/"API offline" text.
- `.venv/Scripts/python.exe -m pytest tests/api -q` → see commit report below.
- Backend code is unchanged by this fix.

### Remaining limitation

The deployed static site still serves the old bundle. The fix takes effect only
after the static site is rebuilt/redeployed with `VITE_API_BASE` set to
`https://ganges-airport-api.onrender.com`. No production setting was changed and
no deployment was performed, so the live dashboard is **not** verified as fixed.

## Research dashboard documentation — 2026-12-06

Added a dedicated long-form guide, `docs/RESEARCH_WORKSTATION.md`, covering:

- research purpose, intended workflow and component boundaries;
- engine → twin → research service → API → frontend data flow;
- every workspace and its controls;
- scenario/run configuration fields and constraints;
- optimisation parameters, objective, baselines and interpretation;
- metric definitions, replay rules and twin provenance;
- persistence across restarts/redeploys;
- local setup, environment variables, tests and Render deployment;
- assumptions, limitations and troubleshooting.

Also:

- Rewrote `docs/DEPLOYMENT.md` for the current two-service Render topology,
  including the SPA rewrite, required `VITE_API_BASE`, expected API-root 404 and
  verification commands.
- Linked the new guide from `README.md`.
- Completed the in-app API table (`catalog`, experiment detail, optimisation list).
- Documented that the deployed dashboard still needs a static rebuild to receive
  the API fix; no production change was made.

## Game cleanup — 2026-12-06

### Removed (game-only)

- `api/sessions.py` — in-memory game session manager.
- Game routes and models in `api/app.py` (`/api/games*`, `/api/scenarios`,
  `/ws/games/*`, `/ideal`) plus their imports and handlers. `/api/health`, CORS,
  gzip, the research router and static frontend mounting remain.
- `docs/GAME.md`, `docs/IDEAL_SCENARIO.md`, `docs/SYSTEM_GUIDE.md`,
  `docs/PERSISTENCE.md`, `docs/AUTH.md` — retired game interface, story route,
  game-flow guide and unimplemented game proposals.
- `scripts/smoke_game.py`.
- `tests/api/test_game_api.py`, `tests/api/test_ideal_scenario.py`,
  `tests/api/test_session_units.py`.

### Updated

- `tests/api/test_research_api.py` now asserts the game routes are absent while
  health and all research routes still work.
- `docs/API.md` rewritten as the research API reference.
- README, architecture, deployment, aviation/glossary/reference docs and the
  in-app documentation no longer describe a playable game or retain dead links.
- Frontend package renamed to `ganges-aoc-workstation`; page title and Render
  comment updated.
- `docs/README.md` rebuilt around the research workstation and current guides.

### Deliberately retained

- `simulation/`, `optimisation/`, `experiments/`, `visualisation/`, scenarios,
  facilities catalogue, research API, tests and committed experiment artefacts.
- `render.yaml` and deployment configuration.
- `legacy/aoc/` and Streamlit `app.py`: the separate airline booking/economics
  dashboard, not the airport game; still documented as a legacy application.
- `docs/AUDIT.md` and `docs/MIGRATION_MAP.md` as historical records; their old
  game references are not runtime links.

### Verification

- `.venv/Scripts/python.exe -m pytest tests/api -q` → **13 passed**.
- Full backend suite after cleanup → **354 passed** (20 tests removed with the
  retired game adapter).
- `npm test` → **22 passed**; `npm run typecheck` and `npm run build` passed.
- Local docs link check found no broken local links (three false positives were
  URLs split across lines).
- Cleanup does not touch engine behaviour, scenarios, optimisation, experiment
  artefacts, research endpoints or deployment files beyond comments.

## Final verification on cleanup commit — 2026-12-06

Verified against `5d98731` (working tree at the time of the run):

- `.venv/Scripts/python.exe -m pytest -q` → **354 passed**, 1 Starlette
  deprecation warning, 157.38 s. This is the full backend suite.
- `cd frontend && npm test` → **22 passed** in 4 files, including the five
  `api.test.ts` regressions for `VITE_API_BASE` normalisation, configured API
  requests, same-origin fallback, export URLs and HTML-response diagnostics.
- `npm run typecheck` → passed (`tsc --noEmit`).
- `npm run build` → passed; only the existing chunk-size advisory.

Direct route probe with `fastapi.testclient` on the cleaned app:

| Request | Result |
|---|---|
| `GET /api/health` | `200` |
| `GET /api/research/scenarios` | `200` |
| `GET /api/research/runs` | `200` |
| `GET /api/scenarios` | `404` (retired) |
| `GET /api/games/x` | `404` (retired) |
| `POST /api/games` | `405` (no game route; static mount rejects the method) |
| `GET /` | `200 text/html` (built frontend) |

### Deployment status (not redeployed)

- Live pre-fix evidence remains: `https://ganges-airport-web.onrender.com/api/health`
  returns `200 text/html`, and the live bundle contains relative `/api` paths.
- Live API is healthy: `https://ganges-airport-api.onrender.com/api/health` returns
  `200 application/json`.
- No deploy, push or production setting change was made. The deployed dashboard
  is **not verified fixed**; the static site must be rebuilt with
  `VITE_API_BASE=https://ganges-airport-api.onrender.com` after approval.

### Commit map

| Phase | Commit |
|---|---|
| API origin fix and regression tests | `aceff89` |
| Research workstation documentation | `7bc1fda` |
| Game surface and legacy docs cleanup | `5d98731` |
| Final verification/log sync | this commit |
