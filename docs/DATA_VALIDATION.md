# Data Validation

## How to reproduce

```bash
python scripts/validate_data.py
```

The command reads only `data/raw/`, writes `data/processed/*` and exits non-zero if any
error-level finding is present. The report is deterministic: it contains no timestamps
or random values, so repeated runs over unchanged inputs produce identical files.

## Result summary (current raw data)

| Dataset | Rows | Errors | Warnings |
|---|---:|---:|---:|
| Airports (`global_graph_nodes_clean.csv`, `staged_airports.csv`, `airports_config.json`) | 150 | 0 | 0 |
| Routes (`staged_routes.csv`) | 3,276 directed edges | 0 | 0 |
| Flights (`staged_flights.csv`) | 13,815 | 0 | 1 |
| Schema (`database/schema.sql`) | 7 tables | 0 | 1 |

### Checks performed

Airports:

- required columns present, no nulls, unique `airport_code`;
- latitude in [-90, 90] and longitude in [-180, 180];
- `staged_airports.csv` and `global_graph_nodes_clean.csv` have identical identifiers and
  coordinates;
- `airports_config.json` exactly partitions the 150 nodes (50 Indian, 100 international).

Routes:

- no nulls, duplicates, self-loops or non-positive distances;
- every endpoint exists in the airport registry;
- every stored distance matches its Haversine great-circle distance;
- reciprocal-edge and directedness analysis.

Flights:

- no nulls; no exact duplicate rows; timestamps parse as UTC;
- arrival strictly after departure;
- endpoints exist and origin ≠ destination;
- seat capacity positive, availability non-negative and not above capacity;
- every origin/destination pair exists in the route table;
- implied speed (route distance / block hours) screened for outliers;
- provenance classification from structural evidence (below).

Schema:

- all seven expected tables present;
- foreign-key count recorded;
- destructive teardown detected and flagged.

Relationships between staged data and the SQL schema:

- staged airports map to `airports` (fees/turnaround are defaults);
- staged routes map to `routes` (distance is the same quantity);
- staged flights are a separate reference schedule and are **not** foreign-keyed to the
  live `flight_instances` table. The legacy seeding script generates its own flight
  instances; there is no guaranteed one-to-one relationship.

## Flight provenance — important

There is no source feed, airline code, timestamp-of-extraction or generation script in
the repository. The file therefore cannot be asserted to be a real airline schedule.
Structural evidence classifies it as a **synthetic schedule**:

1. all 13,815 flights use the same 180-seat aircraft and start with 180 seats available;
2. every departure falls in the 06:00 UTC hour;
3. the schedule covers seven calendar days with no seasonal or weekly variation;
4. implied cruise speed clusters tightly around 800 km/h, matching `duration = distance / 800`;
5. aircraft labels do not match the four aircraft in the SQL fleet seed.

This classification is a limitation, not a claim about where the data came from. The
new passenger generator does not consume these flight rows and does not present synthetic
demand as observed passenger behaviour.

## Known limitations

- `staged_airports.csv`, `staged_routes.csv` and `staged_flights.csv` are headerless.
  The processed copies add headers; the raw files are preserved unchanged.
- `database/schema.sql` begins with `DROP TABLE` statements. It is a controlled rebuild
  script, not a migration. Do not run it against a live database without a backup.
- The network is a randomly thinned synthetic graph. It is not a published airport route
  map, and the fee/turnaround values are uniform defaults.
- Validation does not connect to PostgreSQL and therefore cannot verify live row counts,
  constraints or booking integrity. The legacy booking engine and schema are preserved,
  not migrated.
- No real passenger demand, willingness-to-pay or schedule data exists in this
  repository. All scenario rates are explicit synthetic assumptions.
