# Migration Map

## Component decisions

Classification: **Reuse** (direct), **Modify**, **Replace**, **Retire**.

| Old location / component | New location | Decision | Reason |
|---|---|---|---|
| `data/global_graph_nodes_clean.csv` | `data/raw/` | Reuse | Validated airport nodes; raw file preserved byte-identically. |
| `data/airports_config.json` | `data/raw/` | Reuse | Reference partition of 150 airports; matches node identifiers. |
| `data/staged_airports.csv` | `data/raw/` | Reuse | Source for fees/turnaround defaults; validated against nodes. |
| `data/staged_routes.csv` | `data/raw/` | Reuse | Validated directed edges with Haversine-consistent distances. |
| `data/staged_flights.csv` | `data/raw/` | Reuse with caveat | Retained as synthetic reference schedule for later flight milestones. |
| `data/schema.sql` | `database/schema.sql` | Reuse | Schema unchanged; moved into the database layer. |
| `engines/pathfinder.py` | `legacy/aoc/engines/pathfinder.py` | Modify | Preserved DOC/fare formulas and route search; package import and lazy DB URI resolution fixed. |
| `engines/topology.py` | `legacy/aoc/engines/topology.py` | Modify | Preserved union-find connectivity analysis; package import and lazy DB resolution fixed. |
| `engines/stress_test_bookings.py` | `legacy/aoc/engines/stress_test_bookings.py` | Modify | Preserved atomic booking transaction; import path and lazy connection-pool init fixed. User's uncommitted logging changes preserved. |
| `engines/demand_simulator.py` | `legacy/aoc/engines/demand_simulator.py` | Modify | Renamed role: retained only as a **booking-load stress tool**, not as the passenger demand model. Correct package imports. |
| `views/*.py` | `legacy/aoc/views/` | Reuse | Four dashboard tabs preserved; only import path changed. User's uncommitted IROPS changes preserved. |
| `setup/clean_init_db.py` | `legacy/aoc/setup/` | Modify | Schema path now resolves to `database/schema.sql` from any working directory. |
| `setup/add_routes.py` | `legacy/aoc/setup/` | Modify | Reads immutable `data/raw/`; writes regenerated staging to `data/processed/` instead of overwriting raw files. |
| `setup/seed_users.py` | `legacy/aoc/setup/` | Modify | Uses shared `.env` loader; no credential handling change. |
| `app.py` | `app.py` | Modify | Updated identity and imports; same four-tab dashboard and DB fallback behaviour. |
| `research/initial_eda.ipynb` | `research/experiments/` | Reuse | Moved unchanged into the experiments workspace. |
| `research/inspect_db.py`, `read_db.py` | `research/db_inspection/` | Reuse | Moved unchanged. |
| `Cost.md` | `Cost.md` | Reuse with caveat | Documented unit-economics formulas retained. They are a legacy reference, not yet reconciled with a validated airport-investment model. |
| `README.md` | `README.md` | Replace | Rewritten for Ganges Airport and the nine-milestone roadmap. |
| `requirements.txt` | `requirements.txt` | Modify | Added pytest for the required automated tests; existing runtime dependencies retained. |
| `__pycache__/` | — | Retire | Generated artefacts removed; ignored by Git. |

## Milestone 2 review of `legacy/`

`legacy/aoc/` was inspected again before deciding whether to remove it. It was **retained**:

- `app.py` still imports the four Streamlit view modules, so deleting the package would
  break the working application entrypoint.
- The PostgreSQL booking stress engine remains a useful, tested implementation of atomic
  inventory decrement, concurrency control and retry/backoff logic. It solves a different
  problem from the new demand generator and is not duplicated by it.
- The pathfinding/topology modules retain validated pricing and network-analysis logic
  that later database-backed features may reuse.
- The database setup scripts and `database/schema.sql` are still the only executable
  description of the legacy schema.

The new `simulation/` package has **no imports from `legacy/`**, and an integration test
verifies that `simulation.runner` loads neither Streamlit nor PostgreSQL libraries. The
legacy layer therefore does not compromise the new architecture. It should only be
removed in a future milestone if the dashboard is deliberately retired and the booking
stress functionality is either replaced or no longer required.

## Functionality retained

- Airport network, coordinates and route distances (validated).
- Aircraft specifications in `database/schema.sql` and `legacy/aoc/setup/add_routes.py`.
- Existing flight records as a synthetic reference schedule.
- PostgreSQL booking infrastructure, atomic decrement, retry/backoff and pool logic.
- Existing financial/pricing formulas in `legacy/aoc/engines/pathfinder.py`.
- The Streamlit dashboard and all four tabs.
- Database setup scripts and schema (not executed against any database during migration).

## Functionality deliberately not carried forward

- Top-level `engines/`, `views/` and `setup/` packages: **retired as locations**, contents
  preserved under `legacy/aoc/`. This prevents accidental coupling of the new simulation
  to legacy code.
- `demand_simulator.py`'s role as "demand simulation": **replaced** by
  `simulation/passengers/`. The old file is retained explicitly as a booking-stress tool.
- CSS/UI claims that the old dashboard is a production AOC: **not carried into the new
  identity**. The dashboard is labelled as retained legacy functionality.

## Not changed

- No database was migrated, truncated or reset.
- No records were deleted.
- No `.env` or credentials were read into or committed to the repository.
- No deployment or production service was touched.
