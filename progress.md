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
| 3 | Airport infrastructure and construction economy | Not started |
| 4 | Passenger flow, queues and facility processing | Not started |
| 5 | Flight operations, gates and boarding | Not started |
| 6 | Interactive airport-builder game | Not started |
| 7 | Infrastructure optimisation engine | Not started |
| 8 | Research experiments and benchmarking | Not started |
| 9 | Research paper, documentation and final audit | Not started |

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

### Remaining work before Milestone 3

- Review and accept the synthetic demand assumptions and scenario rates.
- Decide whether M3 should introduce a persisted airport/facility model before any
  passenger-flow or economics work.
- Keep `legacy/` isolated unless a future database-backed feature needs it.
