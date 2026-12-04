# Infrastructure Optimisation (Milestone 7)

The optimiser recommends how to spend a limited capital budget on airport facilities so
that passenger waiting and horizon operating costs are reduced. It uses the real M3
facility catalogue and construction/upgrade rules and evaluates every candidate with the
M4 flow engine and M5 flight/boarding engine. It is not a rule-based recommendation
panel.

All costs, capacities, demand seeds and valuation weights in this document are
**synthetic modelling assumptions**. None of them is an official cost function or an
observation from a real airport.

## 1. Optimisation problem

### Decision variables

For each facility type `f` in {check-in counter, security lane, gate, waiting area}:

- `x_f` — number of additional units of type `f` to construct (non-negative integer).
- `y_f` — number of upgrade actions to apply to distinct units of type `f`
  (non-negative integer).

A plan is `(x, y)`. It is realised through the M3 engine in a canonical order:

1. Construct `x_f` units of each type, in catalogue order.
2. Apply `y_f` upgrades, each to the lowest-numbered eligible unit of that type.

Upgrading the lowest eligible unit is sufficient because all units of a type start with
the same catalogue capacity. Every returned action is still a real engine action with a
real facility ID, cost and capacity change.

### Starting point

The current infrastructure state and its available budget. `flight_bottleneck` starts
with 2 check-in counters, 1 security lane, 5 gates and 2 waiting areas and an INR
30,000,000 budget.

### Constraints

- **Capital budget**: total capital expenditure of the plan must not exceed the
  available budget. The engine refuses any action that would cross it.
- **Facility limits**: catalogue `max_units` per type (counters 60, lanes 16, gates 30,
  waiting areas 6).
- **Prerequisites**: a waiting area requires at least one security lane.
- **Upgrade ceilings**: counters 45→90 passengers/hour in +15 steps; security
  180→300 in +60 steps; waiting areas 350→800 in +150 steps. Gates cannot be upgraded.
- **Construction semantics**: construction is instantaneous in M3, so a plan is
  immediately operational. No construction-time staging is modelled.

A plan that the engine refuses is infeasible and is never scored.

### Demand scenarios

A plan is scored on several independent demand realisations produced by re-running the
same scenario with different seeds. The scenario's demand intensity, route rates,
category mix and schedule are held fixed; only the random realisation changes. The
default validation seeds are the scenario seed and the next two seeds.

This represents demand risk for one scenario family. It is not a calibrated forecast;
Milestone 8 varies demand intensity explicitly.

### Objective

For one simulation run:

```text
J = waiting_time_cost
  + operating_cost_over_horizon
  + capital_charge
  + unresolved_passenger_penalty
  + no_gate_passenger_penalty
```

| Term | Definition |
|---|---|
| `waiting_time_cost` | `total_waiting_minutes × 25 INR/passenger-minute` |
| `total_waiting_minutes` | Σ over check-in, security and blocked-upstream stages of `mean wait × passengers with a recorded wait` |
| `operating_cost_over_horizon` | `operating_cost_per_hour × 8 hours` from the final facility inventory (a flat horizon estimate, not time-weighted accrual) |
| `capital_charge` | `capex × 0.02` |
| `unresolved_passenger_penalty` | `unresolved_at_horizon × 1,000 INR` |
| `no_gate_passenger_penalty` | `passengers_with_no_gate × 5,000 INR` |

The reported plan objective is the mean of `J` over the validation seeds. Service time is
excluded from waiting time. The capital budget is a hard constraint; the capital charge
is a small synthetic short-run charge that stops the optimiser from buying capacity whose
waiting benefit is negligible. It is not an interest rate.

Reported `p95_wait_minutes` is the **maximum of the per-stage p95 values** (check-in,
security, blocked upstream), not the p95 of a pooled wait distribution. It is a
conservative stage-level summary; it is not used in the objective.

**Why this formulation?** It directly serves the research question: waiting time and
operating cost are monetary terms, capital is limited by the stated budget, and
unresolved/no-gate passengers are penalised because they are a service failure not
fully captured by measured queue waits. It avoids claiming revenue or profit
maximisation, which the engine cannot support.

## 2. Algorithm

**Beam search over engine-validated actions**, not a hardcoded rule:

1. Evaluate the empty plan on the search seed(s).
2. Expand every beam state by one construction of each facility type and one upgrade of
   each upgradeable type.
3. Realise each candidate through M3 (so limits, prerequisites and budget are enforced)
   and evaluate it with M4/M5.
4. Keep the best `beam_width` plans for the next depth; record the best plan found.
5. Stop at `max_depth` (default 6) or when no feasible expansion exists.
6. Re-evaluate the finalists on all validation seeds and recommend the lowest mean
   objective. Ties prefer lower capex, then the lexicographic plan.

Defaults: `beam_width=2`, `max_depth=6`, one search seed, three validation seeds. A run
takes about 30–60 seconds on the provided scenarios. The method is a heuristic and does
not claim global optimality; the test suite compares it with exhaustive enumeration on a
one-action instance.

**Seed overlap caveat.** By default the search seed (the scenario seed) is also the first
validation seed, and the final plan is chosen on the validation seeds. Plan selection is
therefore partly in-sample for that seed. The effect is visible in the reported objective
spread, but it means M7's seed variation should be read as sensitivity to demand
realisation, not as an out-of-sample estimate. M8 adds disjoint planning/evaluation
seeds and reports variability explicitly.

### Baselines

- **No investment** — the empty plan.
- **Greedy bottleneck** — repeatedly add one unit of the measured bottleneck, in this
  order: unallocated flights → gate; waiting-area blocking → waiting area; highest mean
  check-in/security wait ≥ 0.5 min → that facility; unresolved processing → check-in
  counter. If construction is infeasible, try an upgrade of the same type. The rule is
  deterministic and does not compare alternative actions.

## 3. CLI

```bash
python scripts/optimise_airport.py --scenario data/scenarios/flight_bottleneck.json
python scripts/optimise_airport.py \
  --scenario data/scenarios/flight_gate_constrained.json \
  --budget 30000000 --seeds 202,203,204 \
  --json data/processed/optimisation_gate.json
```

Options control beam width, depth, search/validation seeds, the valuation weights and
the output path. `--json -` prints the complete machine-readable result. The result
contains the initial inventory, recommended actions, final inventory, capex, budget
feasibility, objective components, passenger metrics, both baselines, seeds, solver
status and runtime. The game state is never modified.

## 4. Verification performed for M7 closeout

All commands below were run on the committed M7 tree with the project `.venv`.

| Check | Result |
|---|---|
| `python -m pytest -q` | **321 passed** in 55.89 s (301 M1–M6 + 20 M7) |
| `scripts/optimise_airport.py` on `flight_bottleneck` | plan, capex, objective and both baselines reproduce the table in §5 exactly |
| `scripts/optimise_airport.py` on `flight_gate_constrained` | same, including the accepted 29 no-gate passengers |
| Objective recomputed from saved JSON components | matches the reported objective to `1e-6` for every seed and both scenarios |
| Capex recomputed from saved action receipts | 1,100,000 and 8,000,000 INR, equal to the reported capex |
| Budget identity | `starting_budget − capex == available_budget_after` in both runs |
| Independent plan replay from JSON | feasible, identical final infrastructure dict and capex |
| Provenance of metrics | every metric row carries M4 `flow_fingerprint` and M5 `boarding_fingerprint` |
| Determinism | covered by `test_same_inputs_produce_the_same_plan` and `test_same_plan_and_seed_are_deterministic` |
| Optimality check | exhaustive one-action comparison passes in the test suite |

No engine formula is duplicated in `optimisation/`: capacity, cost and feasibility come
from M3, and all waiting/boarding figures come from real M4/M5 runs.

## 5. Observed results (seed 202 search; 202–204 validation)

`flight_bottleneck`:

| Policy | Objective (INR) | Capex (INR) | Mean wait (min) | p95 (min) | Unresolved | Boarded | No gate |
|---|---:|---:|---:|---:|---:|---:|---:|
| No investment | 353,449 | 0 | 4.76 | 38.57 | 120 | 271 | 0 |
| Greedy bottleneck | 271,880 | 4,250,000 | 0.02 | 0.25 | 2 | 310 | 0 |
| Optimiser | 173,462 | 1,100,000 | 0.16 | 1.29 | 1 | 310 | 0 |

The optimiser's plan: construct 2 check-in counters and upgrade 2 counters and 1 security
lane. It reaches the same boarding level as the greedy baseline with INR 3,150,000 less
capital and a lower objective.

`flight_gate_constrained` (with the default no-gate penalty):

| Policy | Objective (INR) | Capex (INR) | Boarded | No gate |
|---|---:|---:|---:|---:|
| No investment | 767,573 | 0 | 243 | 127 |
| Greedy bottleneck | 572,880 | 18,500,000 | 310 | 0 |
| Optimiser | 457,573 | 8,000,000 | 289 | 29 |

Here the optimiser buys one gate and accepts some denied boarding because three gates'
capital charge and operating cost outweigh the remaining no-gate penalty under the
stated assumptions. This is a property of the synthetic weights, not a recommendation
for a real airport.

## 6. Limitations

- Heuristic search, no global-optimality guarantee; tiny instances are checked
  exhaustively in tests.
- Demand uncertainty is sampled seeds at fixed demand intensity in M7; M8 adds demand
  levels, repeated seeds and disjoint planning/evaluation seeds.
- Search and validation seeds overlap, and the recommendation is selected on the
  validation seeds; per-seed objective spread is reported but is not an out-of-sample
  generalisation estimate.
- The greedy baseline detects its bottleneck from the first search seed only; with the
  default single search seed this is exact, but it is not an average over seeds.
- `p95_wait_minutes` is the maximum per-stage p95, not a pooled p95.
- Horizon operating cost assumes the final inventory operates for the whole window;
  staffed-facility time-weighting is not modelled.
- One airport, one currency, no revenue/fares/profit.
- Construction is instantaneous; no disruption, staffing, shifts or maintenance.
- Capital charge and all penalties are transparent modelling assumptions.
- The API/frontend do not expose the recommendation yet. Nothing is auto-built; a player
  must construct actions explicitly.
- No revenue, fare, staffing or real-world calibration; results are properties of the
  synthetic model and must not be read as airport policy advice.
