# Architecture

## Design goals

1. The simulation is deterministic and independent of wall-clock time, Streamlit and
   PostgreSQL.
2. Data is immutable at the source; validation produces separate processed artefacts.
3. The retained airline dashboard keeps working, but its booking engine is isolated.
4. Modules are added only when a milestone needs them. There is no microservice layer.

## Layers

```text
┌──────────────────────────────────────────────────────────────┐
│ presentation: app.py + legacy/aoc/views (Streamlit, legacy)   │
├──────────────────────────────────────────────────────────────┤
│ orchestration: scripts/run_scenario.py                        │
├──────────────────────────────────────────────────────────────┤
│ simulation: simulation/ (pure Python + numpy, no DB/UI)       │
│   core/            clock, event queue, RNG streams            │
│   airport/         validated network graph                    │
│   passengers/      typed passenger models, demand generation  │
│   infrastructure/  facilities, construction, economy          │
│   operations/      arrivals, queues, service, flow metrics     │
│   flights/         schedule, gate allocation, boarding         │
├──────────────────────────────────────────────────────────────┤
│ data: data/raw (immutable) → validation → data/processed      │
├──────────────────────────────────────────────────────────────┤
│ persistence: database/ (schema, config) + legacy/aoc/setup    │
└──────────────────────────────────────────────────────────────┘
```

Dependency rule: arrows point downward only. `simulation/` imports nothing from
`legacy/`, `database/`, `scripts/` or `app.py`. The database/config module is never
imported by simulation modules.

## Simulation modules

### `simulation/core/clock.py`

`SimulationClock` owns simulation time and lifecycle. It is created from a
`SimulationConfig` (start time, total duration, time step) and supports
`advance`, `pause`, `resume`, `reset`, `is_complete`, and explicit
serialisation (`to_dict` / `from_dict`). It never calls `datetime.now()`.

`iter_steps()` yields `(step_index, step_start, step_end)` windows in ascending order so
generators process time deterministically. A step must divide the duration exactly.

### `simulation/core/events.py`

`EventQueue` is a deterministic priority queue ordered by `(time, priority,
insertion_sequence)`. It provides a stable ordering when two events share a timestamp
and priority, which is the foundation for reproducible event-driven extensions
(queues, gates, boarding) in later milestones.

### `simulation/core/rng.py`

`RandomStreams` derives independent `numpy.random.Generator` streams from one seed using
`SeedSequence.spawn`. No module uses global `random` state. The scenario seed plus config
therefore fully controls every draw.

### `simulation/airport/network.py`

`AirportNetwork` is loaded from validated processed files
(`data/processed/network_airports.csv`, `network_routes.csv`). It provides airport lookup,
route lookup and a bounded connection search (`find_connection`) used to give connecting
passengers a feasible candidate itinerary. It has no database dependency.

### `simulation/passengers/models.py`

Typed, validated dataclasses:

- `PassengerCategory` — Leisure, Business, Early booker, Late booker, Connecting.
- `PassengerStatus` — `DEMAND_REQUESTED`, `ITINERARY_AVAILABLE`, `UNSERVED`.
- `GenerationMetadata` — scenario, seed, sequence, tick, demand rate.
- `ItineraryLeg` / `CandidateItinerary` — basic demand-request itinerary representation.
- `Passenger` — the complete passenger entity with explicit `__post_init__` validation.

Validation rejects empty/unknown airport codes, identical origin and destination,
non-positive willingness to pay, naive datetimes, and bookings after departure.

### `simulation/passengers/categories.py`

Each category has a behavioural `CategoryProfile`: willingness-to-pay distribution,
price sensitivity, schedule flexibility, baggage probability, connection requirement,
booking lead-time buckets and preferred departure hours. These are parameters, not
labels; they change the generated values and the candidate itinerary.

### `simulation/passengers/generator.py`

`PassengerDemandGenerator` advances with the clock and performs a tick-based Poisson
arrival process per active route and category:

```text
N(t) ~ Poisson(lambda_route * category_share * intensity
               * time_of_day_multiplier(t) * day_of_week_multiplier(t) * delta_t_days)
```

The time-of-day and day-of-week shapes are normalised to mean 1.0 before use, so they
change the timing of demand without changing expected daily demand. For each arrival the
generator samples the category's lead time (time remaining before departure, weighted by
scenario multipliers), preferred departure hour, willingness to pay, baggage and a
candidate itinerary where one exists. Requests are then sorted by
`(booking_time, route, category, sequence)` and assigned stable passenger IDs, so the
same seed and config produce byte-identical records.

A demand request is **not** a booking. Milestone 2 stops at the request/status stage;
revenue management, check-in, security, queues and boarding belong to later milestones.

### `simulation/infrastructure/`

The Milestone 3 airport model. It is independent of Streamlit, the database and the
passenger generator.

- `facilities.py` — `FacilityType`, `CapacityKind` (`throughput`, `storage`,
  `concurrent`), `FacilityTypeSpec` and the validated `FacilityCatalog` loaded from
  `data/config/facility_catalog.json`.
- `config.py` — `AirportIdentity`, `FacilitySeed` and `InfrastructureConfig`, the
  scenario-level airport identity, starting budget, operating period and initial units.
- `economy.py` — immutable `Economy` with separate `capital_spent` and
  `operating_cost_accrued` fields and an explicit `available_budget`.
- `state.py` — immutable `Facility` and `InfrastructureState`, validated
  `ConstructionAction`, pure `construct_facility` / `upgrade_facility` /
  `apply_action`, and deterministic JSON serialisation.
- `manager.py` — `AirportInfrastructure`, a thin facade that stores the current state and
  only replaces it after a successful action.
- `reporting.py` — deterministic inventory/economy text builders used by the CLI.

Capacity is type-specific: check-in counters and security lanes are passengers per hour,
waiting areas are persons held, gates are simultaneous aircraft. Flow code must not treat
these as interchangeable. Construction is instantaneous in this milestone; an invalid
action raises and leaves the previous immutable state unchanged.

### `simulation/operations/`

The Milestone 4 passenger-flow layer. It consumes the M2 passenger population and the
M3 infrastructure state; it never constructs facilities or changes the budget.

- `flow_config.py` — validated `FlowConfig`: arrival adapter settings, per-facility
  service-time variability, stage requirements. Service **means** are derived from M3
  capacity (`60 / capacity_per_hour`), so the facility catalogue stays authoritative.
- `arrivals.py` — `build_airport_arrivals`: explicit synthetic adapter from demand
  requests to terminal arrivals (origin filter, configurable offset, horizon handling).
- `random.py` — independent flow RNG streams derived from a separate seed domain.
- `flow.py` — `AirportFlowSimulator`, an event-driven FIFO queueing engine with one
  channel per operational facility unit, explicit `ProcessingState` transitions, a finite
  post-security area and `BLOCKED_UPSTREAM` handling.
- `metrics.py` — deterministic summary definitions (waiting time, utilisation, queue
  length, completion counts, blocking, costs).
- `runner.py` — `run_flow` / `write_flow_run` orchestration and structured outputs.

### `simulation/flights/`

The Milestone 5 scheduled-flight layer. It consumes the M3 gate inventory and the M4
post-security population; it never creates gates or changes facility state.

- `schedule.py` — `Flight`, `FlightStatus` and `FlightOperationsConfig`: explicit
  synthetic schedule, derived boarding start/close, and strict validation (unique IDs,
  capacity, coherent windows, schedule inside the simulation window).
- `gates.py` — deterministic greedy gate allocation over operational M3 gates, occupancy
  intervals, independent conflict detection and gate utilisation.
- `boarding.py` — destination/window matching, FIFO boarding order, seat limits and the
  distinct outcomes (`boarded`, `no_scheduled_flight`, `no_gate`, `late_boarding`,
  `no_seat`, `not_processed`).
- `runner.py` — `run_flights`, summary construction and structured outputs.

The staged flight file remains unused because it is synthetic and does not align with the
simulation window; the scenario schedule is the documented source.

### `simulation/scenario.py`

`Scenario` is a validated JSON configuration: simulation start/duration/step, seed,
intensity, active routes with synthetic daily demand rates, category proportions,
willingness-to-pay scale, time-of-day multipliers, day-of-week multipliers, lead-time
multipliers, an optional `infrastructure` block, an optional `flow` block and an optional
`flights` block.
`Scenario.load` raises `ScenarioValidationError` with all problems listed. Demand-only
scenarios remain valid; the existing low/normal/peak demand fields were not changed when
infrastructure was added to `normal_demand.json`. Serialisation omits absent optional
blocks, so M2 demand-only output stays identical.

### `simulation/runner.py`

`run_scenario(scenario, seed_override=None)` generates passengers, computes summaries and
returns a `ScenarioRun` object. `write_run` persists `passengers.csv`, `summary.json` and
grouped demand CSVs. The runner contains no printing and no wall-clock logic, so it is
safe to call from tests or later experiments.

### `optimisation/`

The Milestone 7 budget-constrained allocation layer. It is independent of the API and
frontend and imports the engine in one direction only.

- `plans.py` — immutable `Plan` (construction and upgrade counts by facility type) and
  `realise_plan`, which replays the plan through the real M3 construction/upgrade
  transactions. Infeasible plans return an explicit error and leave the caller's state
  untouched.
- `evaluation.py` — `ObjectiveConfig`, metric extraction and `evaluate_plan`, which runs
  the real M4/M5 runners for every validation seed and computes waiting, operating,
  capital-charge, unresolved and no-gate terms.
- `solver.py` — `run_optimiser`, the beam search over engine-validated actions, the
  deterministic greedy-bottleneck baseline and the no-investment baseline.
- `reporting.py` — text and JSON result builders used by the CLI.

No formula replaces a simulation result: every reported objective comes from an engine
run, and the raw per-seed metrics are included in the JSON output.

### `experiments/`

The Milestone 8 research layer. It composes the engine (M2–M5), the optimiser (M7) and
saved results; it does not contain simulation or optimisation formulas.

- `config.py` — validated, hashed experiment grids (demand, budget, service, policies,
  evaluation seeds, planning seeds, optimiser settings, objective weights). Planning
  seeds are required and must be disjoint from evaluation seeds.
- `variants.py` — builds a scenario variant by overriding only the declared factors and
  re-validating the scenario.
- `runner.py` — append-only, resumable raw recording. Plans are generated once per cell
  on planning seeds, then each policy is evaluated on every evaluation seed.
- `aggregate.py` — groups raw records, computes mean/SD/95% t interval, paired per-seed
  policy differences and writes `summary.json` and `summary.csv`.
- `plots.py` — figures built solely from the saved summary and raw records.

The CLI is `scripts/run_experiments.py`; artifacts live under
`research/experiments/results/`. See [`EXPERIMENTS.md`](EXPERIMENTS.md).

### `api/`

A FastAPI adapter over the engine, with no simulation formulas. `research/dashboard.py`
executes scenarios, persists completed runs and their twin payloads, serves committed
experiment artefacts and runs optimisation jobs in one background worker.
`api/research.py` validates requests and exposes `/api/research/*`;
`api/app.py` adds CORS, gzip, `/api/health` and optionally mounts the built frontend.
The retired game-session adapter was removed.

### `visualisation/`

A read-only presentation layer over completed engine runs. It derives deterministic
facility layout, agent tracks, queue positions, series and events from recorded
timestamps. It does not alter engine state and has no simulation logic.

### `frontend/`

React + TypeScript UI built with Vite and Three.js. `App.tsx` routes the seven research
workspaces; `api.ts` is the only HTTP client and prefixes requests with
`VITE_API_BASE`; `Workspace.tsx` owns run selection and the replay clock;
`TwinViewport.tsx` renders only inventory-backed facilities and gate-allocated aircraft.
The frontend never computes simulation results.

## Retained legacy layer

`legacy/aoc/engines/pathfinder.py` and `topology.py` retain the airline graph algorithms.
They now resolve `DATABASE_URL` through `database/config.py` and raise only when a
database function is actually called, so importing them is safe.

`legacy/aoc/engines/stress_test_bookings.py` and `demand_simulator.py` retain the
high-concurrency booking stress tool. This is deliberately separate from the passenger
demand simulator: one tests PostgreSQL transaction safety, the other generates synthetic
demand.

## Interfaces

| Caller | Interface | Guarantee |
|---|---|---|
| CLI/tests | `Scenario.load(path)` | validated scenario or descriptive exception |
| CLI/tests | `run_scenario(scenario, seed)` | deterministic `ScenarioRun` |
| CLI/tests | `AirportInfrastructure.from_scenario(scenario, catalog, network)` | initial state, airport grounded in the network |
| CLI/tests | `AirportInfrastructure.construct/upgrade` | `ActionReceipt`, or error with state unchanged |
| M4 | `InfrastructureState.capacity/capacity_by_type` | operational capacity in each type's declared unit |
| CLI/tests | `run_flow(scenario, network, seed)` | deterministic `FlowRun` with summary and passenger records |
| M5 | `AirportFlowSimulator` results | post-security passengers with timestamps for boarding |
| CLI/tests | `run_flights(scenario, network, seed)` | deterministic `FlightRun` with gate and boarding outcomes |
| API | `dashboard.create_run` | completed run summary plus persisted twin payload |
| API | `dashboard.get_twin` | replay-only layout, tracks, series and exact counts |
| API | `dashboard.jobs.submit/materialise` | background plan search; new run, never mutates history |
| CLI/tests | `plan_from_dict` / `Plan.with_*` | immutable investment intent |
| CLI/tests | `realise_plan(state, catalog, plan)` | engine-verified plan or explicit infeasibility |
| CLI/tests | `evaluate_plan(plan, scenario, state, catalog, seeds)` | mean objective plus per-seed engine metrics |
| CLI | `run_optimiser(scenario_path, config)` | recommendation, baselines, solver status, no state mutation |
| data validation | `run_validation(raw_dir, output_dir)` | deterministic report dict + files |
| legacy dashboard | `legacy.aoc.views.*.render(...)` | unchanged rendering contract |
| legacy DB tools | `database.config.require_database_url()` | one credential-loading point |

## Extension points for later milestones

- `research/experiments/` — controlled experiment runner, baselines and statistics (M8).
- `research/paper/` — generated tables, figures and the LaTeX paper (M9).
- `simulation/flights/` — richer gate rules or boarding service times if a later
  milestone needs them.
- `simulation/infrastructure/` — construction duration and facility condition if a later
  milestone needs them.

The infrastructure model already exposes the operational capacity and operating cost
that a queue engine needs; no new clock or economy is required for Milestone 4.
