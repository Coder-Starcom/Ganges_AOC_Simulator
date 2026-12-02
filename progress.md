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
| 1 | Repository audit, data validation and architecture redesign | In progress |
| 2 | Passenger generation and deterministic simulation clock | Not started |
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

## Milestone 2 outcome

_In progress._
