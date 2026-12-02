# Legacy AOC layer

This package keeps the original Ganges International airline operations dashboard and its
PostgreSQL booking engine after the repository restructuring.

Why it is separate:

- The **booking stress engine** tests concurrent transaction safety (`SELECT`/atomic
  `UPDATE`, row locks, retries). It is not a passenger-demand model.
- The **pathfinder/topology engines** are airline-network analyses with direct database
  access. The new airport simulator must remain independent of both the database and the
  frontend.

What changed in the move:

- package imports (`legacy.aoc...`) instead of sibling-file imports;
- `.env` loading is centralised in `database/config.py`;
- `DATABASE_URL` is resolved lazily, so importing a module does not require a database;
- setup scripts resolve the repository root and `database/schema.sql` explicitly;
- `add_routes.py` no longer overwrites the immutable files in `data/raw/`.

Retained behaviour: the Streamlit tabs, booking transaction logic, pricing formulas,
network analysis and database schema are not rewritten by Milestone 1.

Run the dashboard from the repository root:

```bash
streamlit run app.py
```
