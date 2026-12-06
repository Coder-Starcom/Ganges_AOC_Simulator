# Airport Infrastructure and Construction Economy (Milestone 3)

This document defines the single-airport infrastructure model and the capital/operating
economy. It is the reference for what a facility's capacity means and how the numbers in
`data/config/facility_catalog.json` were chosen.

## Scope

Milestone 3 models **one** airport's facilities, their processing capacity, and the
economic consequence of building or expanding them. It deliberately does **not** model
passenger queues, service times, gates in operation, flights, boarding, ticket revenue or
a visual map. Passenger processing is Milestone 4.

The playable airport in the shipped scenario is `DEL` (Indira Gandhi International
Airport) because that identifier and name come from the validated network data
(`data/processed/network_airports.csv`). The **facility layout, capacities and costs are
synthetic**; they do not describe the real airport.

## Airport representation

| Concept | Where it lives | Meaning |
|---|---|---|
| Identity | `AirportIdentity` | `code` + `name`; static, grounded in the validated network. |
| Starting inventory | `InfrastructureConfig.initial_facilities` | Facility types and unit counts that exist at scenario start. |
| Buildable facilities | `FacilityCatalog` | Per-unit capacity, costs, limits and upgrade rules. |
| Current infrastructure | `InfrastructureState.facilities` | Immutable tuple of `Facility` units. |
| Economic parameters | `InfrastructureConfig` + `FacilityCatalog` | Starting budget, operating period, per-unit capex/opex. |

Facility units are individual objects with a stable ID such as `CHK-01`, `SEC-02`,
`GATE-03` or `WAIT-01`. IDs are generated sequentially per type and never reused.

## Facility types and capacity units

Capacity is **not** one interchangeable number. The catalogue declares one of three
capacity kinds, and Milestone 4 must only consume a facility type in the role its kind
supports.

| Facility type | Capacity kind | Unit | Per unit | Construction cost / unit | Operating cost / hour / unit | Max units | Upgrade |
|---|---|---|---|---|---|---|---|
| `check_in_counter` | throughput | passengers per hour | 45 | INR 250,000 | INR 400 | 60 | +15 capacity, max 90, INR 75,000 |
| `security_lane` | throughput | passengers per hour | 180 | INR 1,500,000 | INR 1,200 | 16 | +60 capacity, max 300, INR 450,000 |
| `gate` | concurrent | aircraft stands | 1 | INR 8,000,000 | INR 2,500 | 30 | not supported |
| `waiting_area` | storage | persons | 350 | INR 12,000,000 | INR 1,500 | 6 | +150 capacity, max 800, INR 3,000,000 |

Interpretation:

- A check-in counter provides **45 passenger-processings per hour**; three counters
  provide 135 per hour. This is a service-rate capacity, not a queue length.
- A security lane provides **180 passenger-processings per hour**.
- A gate provides **one simultaneous aircraft stand**. It is concurrent capacity, not a
  passenger throughput.
- A waiting area holds **350 persons at one time**. It is finite storage, not a service
  rate. Milestone 4 must treat a full waiting area as upstream blocking rather than an
  unlimited queue.

All values are synthetic assumptions chosen so that the constrained scenario is
plausibly tight for the demand it receives. They are not calibrated to airport
observations.

The waiting area declares `security_lane` as a prerequisite: a post-security waiting
area cannot be built before at least one security lane exists. This is a documented modelling
rule, not an architectural constraint.

`FacilityStatus.UNDER_CONSTRUCTION` exists in the model, but Milestone 3 builds every
facility instantly, so construction never produces that status yet.

## Construction and upgrades

Two validated operations exist:

- **Construct** — `construct(manager, facility_type, units)`. Checks the facility limit,
  the prerequisite and the available budget, then adds `units` facilities at base
  capacity, charges `construction_cost_per_unit * units`, and returns the new state.
- **Upgrade** — `upgrade(manager, facility_id)`. Checks that the type supports upgrades,
  that the new capacity would not exceed `max_capacity_per_unit`, and that the budget is
  sufficient, then adds `upgrade_capacity_step` capacity and charges `upgrade_cost`.

A failed action raises `InfrastructureError` and leaves the existing
`InfrastructureState` object untouched. The state is immutable and every successful
action returns a new state, so there is no partially-applied construction. The manager
`AirportInfrastructure` only replaces its stored state after a successful action.

Validation order is deterministic: shape/limit/prerequisite checks run before the budget
check, and the budget check runs before any new facility is created.

Construction is **instantaneous** in this milestone. This is a deliberate simplification:
no construction duration, no partial capacity and no queued construction projects are
modelled. The deterministic clock exists and can be used later without changing the
public API.

## Economy

`Economy` tracks:

| Field | Meaning |
|---|---|
| `starting_capital` | Cash available at scenario start (INR). |
| `capital_spent` | Sum of accepted construction and upgrade costs. |
| `operating_cost_accrued` | Sum of operating costs charged for explicit periods. |
| `operating_minutes` | Total simulation minutes charged so far. |
| `available_budget` | `starting_capital - capital_spent - operating_cost_accrued`. |

Rules:

- Capital expenditure is charged exactly once, at the moment an action succeeds.
- Operating cost is **not** charged automatically. `accrue_operating_costs(minutes)` or
  `manager.accrue_operating_costs(minutes)` charges
  `operating_cost_per_hour * minutes / 60`, where `operating_cost_per_hour` is the sum of
  the per-hour cost of all operational facilities.
- Capital expenditure and operating cost are stored in separate fields, so a report
  cannot mistake one for the other.
- Construction is refused when `capex > available_budget` (with a 1e-9 tolerance). No
  negative-balance construction is possible.
- Operating costs may drive `available_budget` below zero if charged beyond the remaining
  cash; that is recorded honestly rather than hidden. Construction is blocked while the
  budget is insufficient.
- The `operating_cost_period_hours` in the scenario only controls the *estimate* printed
  by the demo; it does not silently accrue cost.
- No revenue, fare, ticket or profit model exists in this milestone.

### Worked example (from the shipped scenario)

Starting facilities: 3 check-in counters, 1 security lane, 5 gates, 1 waiting area.

```text
operating cost/hour = 3*400 + 1*1200 + 5*2500 + 1*1500 = INR 16,400
24h estimate        = 16,400 * 24 = INR 393,600
```

Constructing two check-in counters:

```text
capex          = 2 * 250,000 = INR 500,000
new capacity   = 5 * 45 = 225 passengers/hour
new opex/hour  = INR 17,200
24h estimate   = INR 412,800
budget left    = 25,000,000 - 500,000 = INR 24,500,000
```

These numbers are produced by the implementation, not written into it.

## Configuration files

- `data/config/facility_catalog.json` — per-unit capacity, capex, opex, limits, upgrade
  rules, currency and prerequisite for every facility type. Validated on load; unknown or
  missing keys are errors.
- `data/scenarios/normal_demand.json` — now also carries an optional `infrastructure`
  block with airport identity, `starting_capital_inr`, `operating_cost_period_hours` and
  `initial_facilities`.

Adding infrastructure to `normal_demand.json` did **not** change any demand field. The
scenario still produces 1,269 requests and the passenger fingerprint
`5cf65dae40c84fcd6df65e2101a5e3e33cfc551633e0fddb4dbbeec8ab974d6b`, identical to
Milestone 2. `low_demand.json` and `peak_demand.json` remain demand-only.

## Interface

| Caller | Interface | Guarantee |
|---|---|---|
| scenario loader | `Scenario.infrastructure` | `InfrastructureConfig` or `None`. |
| demo/tests | `AirportInfrastructure.from_scenario(scenario, catalog, network)` | initial state; airport must exist in the network when supplied. |
| demo/tests | `manager.construct(type, units)` / `manager.upgrade(id)` | `ActionReceipt`, or `InfrastructureError` with state unchanged. |
| M4 | `manager.state.capacity(type)` / `capacity_by_type()` | operational capacity in the type's declared unit. |
| M4 | `manager.state.operating_cost_per_hour` | sum over operational facilities. |
| persistence | `manager.to_dict()` / `AirportInfrastructure.from_dict(data, catalog)` | deterministic JSON state round-trip. |

State JSON contains `airport`, `economy`, `facilities` (ordered by facility type then ID),
`capacity_by_type` and `operating_cost_per_hour`. Derived fields are recomputed on load.

## Demonstration

```bash
python scripts/demo_infrastructure.py
python scripts/demo_infrastructure.py --construct security_lane:1 --upgrade CHK-01
python scripts/demo_infrastructure.py --json
```

Actual output of the default run:

```text
== Initial infrastructure ==
Airport: DEL - Indira Gandhi International Airport
Facilities:
  check_in_counter    3 unit(s)   capacity=135 passengers_per_hour
  security_lane       1 unit(s)   capacity=180 passengers_per_hour
  gate                5 unit(s)   capacity=5 aircraft_stands
  waiting_area        1 unit(s)   capacity=350 persons
Operational capacity:
  check_in_counter=135 passengers_per_hour, security_lane=180 passengers_per_hour, gate=5 aircraft_stands, waiting_area=350 persons
Economy:
  starting budget:  INR 25,000,000
  capital spent:    INR 0
  operating cost:   INR 0 (accrued over 0 min)
  available budget: INR 25,000,000
  operating rate:   INR 16,400 per hour
  estimate for 24h: INR 393,600

== Accepted action(s) ==
Construct 2 x Check-in counter
  affected facilities: CHK-04, CHK-05
  capital cost:        INR 500,000
  available budget:    INR 24,500,000
  operating rate:      INR 17,200 per hour

== Updated infrastructure ==
...
  check_in_counter    5 unit(s)   capacity=225 passengers_per_hour
...
  estimate for 24h: INR 412,800
```

## Assumptions and limitations

- All capacities and costs are synthetic model parameters, not real airport data.
- Only one airport is modelled; the rest of the validated network is untouched.
- Construction is instantaneous; no construction duration or partial capacity.
- Gates have no operational role yet (Milestone 5 owns gate operations).
- Operating cost is charged only when explicitly accrued; there is no automatic
  per-tick cost integration in Milestone 3.
- No passenger queues, service times, waiting-area blocking or throughput loss yet
  (Milestone 4).
- No revenue, fares, ticket pricing or profit maximisation.
- No visual placement editor, tile map or Streamlit integration; the engine is
  frontend-independent.
- Costs are floats in INR and will be rounded for display; comparisons use exact float
  arithmetic from the catalogue.
