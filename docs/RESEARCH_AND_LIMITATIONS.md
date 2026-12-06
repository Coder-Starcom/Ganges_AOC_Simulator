# Research and limitations

The repository contains a research workstation, a simulation model, an optimisation
layer, an experiment framework and a paper. They share code but answer different
questions. Keeping them separate prevents a dashboard result from being mistaken for
evidence about a real airport.

## 1. Four things that are not the same

| Layer | What it is | What it is not |
|---|---|---|
| **Research workstation** | A React/Three.js interface for creating runs, replaying them, comparing results and inspecting optimisation plans. | A validated operational tool or live control room. |
| **Simulation model** | A deterministic, seeded discrete-event model of demand, queues, gates and boarding. | A forecast of any airport. |
| **Optimisation/research** | A beam-search planner and seeded experiments over synthetic conditions. | Proof that a real investment is worthwhile. |
| **`ideal_morning` scenario** | A fictional morning built on the simulation inputs. | A calibrated case study or real airline schedule. |

The workstation and data flow are documented in the
[research workstation guide](RESEARCH_WORKSTATION.md).

## 2. What was researched

The project asks a narrow question:

> How do infrastructure plans change passenger waiting, service failures and cost under
> varying synthetic demand, budget and service variability — and how does a search-based
> plan compare with a simple greedy rule?

The model is deliberately small enough to explain and reproduce:

- one airport, one route network and one eight-hour horizon per run;
- synthetic Poisson demand with category, time-of-day and day-of-week effects;
- FIFO check-in and security queues with finite channels and lognormal service times;
- finite post-security storage with upstream blocking;
- deterministic gate allocation and finite-seat boarding;
- a synthetic monetary objective (waiting, operating cost, capital charge, service-failure
  penalties).

Real airline planning involves network optimisation, fleet and crew scheduling, revenue
management, maintenance and regulatory constraints
([Belobaba, Odoni and Barnhart, 2009](https://onlinelibrary.wiley.com/doi/book/10.1002/9780470744734)).
Those layers are absent. The model is an operations-research teaching model, not an airline
or airport planning system.

## 3. Experiments actually run

The shipped experiment framework is described in [`EXPERIMENTS.md`](EXPERIMENTS.md). Its
main features:

- **Main grid:** demand intensity 0.8, 1.8, 2.6; budgets ₹5M and ₹20M; three policies
  (no investment, greedy, optimiser); planning seeds 201–203; evaluation seeds 101–105.
  That is 90 runs (6 cells × 3 policies × 5 seeds).
- **Service-variability grid:** baseline versus high CV at base demand and ₹20M, same
  planning/evaluation split: 30 runs.
- **Disjoint seeds:** plans are selected on 201–203 and evaluated on 101–105. The validator
  rejects overlap. Policy comparisons are paired by evaluation seed.
- **Reproducibility:** scenario and seed determine the draws; raw records include a config
  hash, plan, seeds, metrics and flow/boarding fingerprints.

All results describe this simulator. They are not measurements of a real airport.

### What the results show

The numbers below are from the committed summaries; see
[`EXPERIMENTS.md`](EXPERIMENTS.md#4-results) for the full tables.

- At **low demand (0.8×)**, no investment is already sufficient. The optimiser returns the
  empty plan; the greedy rule's single counter slightly worsens the objective because the
  capital charge and operating cost exceed the small waiting benefit.
- At **base demand (1.8×)**, both the optimiser and greedy rule improve sharply over no
  investment. The paired difference between them is *not* distinguishable at five seeds:
  the 95% interval includes zero. Reporting a winner would overclaim.
- At **peak demand with a tight ₹5M budget**, the optimiser beats greedy on paired seeds by
  about ₹34k, using less capacity and accepting slightly more waiting to avoid operating
  cost.
- At **peak demand with ₹20M**, greedy spends ₹16M on ten counters and a waiting area and
  boards more passengers, but its objective is much worse (₹517k vs ₹281k) because the
  synthetic capital and operating costs dominate.
- **Higher service variability** barely moves the optimiser but worsens the greedy plan's
  objective; the optimiser buys cheaper counter upgrades rather than more units.

These are cost-effectiveness results under the stated synthetic weights. They do not show
that the optimiser is universally better, nor that a real airport should copy its plan.

## 4. What the model does not include

### Economic and commercial

- No airline revenue, fares, yield, ancillary revenue or profit.
- No airport charges, retail, parking, property or concession revenue.
- No financing, depreciation, taxes, subsidies or economic regulation.
- Capital is a one-time synthetic budget; hourly operating cost is reported but not accrued
  during the run.
- No competition, passenger choice between airports, or route stimulation.

### Operational

- No aircraft types, fleet assignment, crew duty, maintenance or rotations.
- No pushback, taxi, runway capacity, takeoff queue, arrival flow or airspace.
- No aircraft turnaround tasks, ground handling, fuelling, catering or baggage system.
- No immigration, customs, transfer desks, minimum connecting times or border health.
- No staff rostering, shifts, breaks, absenteeism, labour rules or training.
- No construction time, disruption during construction or facility outages.
- No weather, incidents, security threats, strikes or recovery actions.
- No slots or bilateral traffic rights.
- No accessibility, retail, wayfinding or non-waiting service quality.

### Safety and regulation

- No safety management system, hazard log, risk assessment or incident response.
- No certification, security-threat model, regulatory compliance or audit.
- No emergency evacuation, fire, medical or crowd-safety constraints.

The workstation can show a queue and a missed boarding. It cannot show whether a terminal
is safe, compliant or adequately staffed.

## 5. Why the results are not decision advice

A result is only as good as its assumptions. Here, demand rates, service-time distributions,
capacities, costs, penalties and the route/schedule are all synthetic. There is no
calibration against a real airport, no validation against observed passenger flows, and no
out-of-sample test against future real data.

The optimiser is also a heuristic (beam search), not a global solver. It has no optimality
guarantee; the tests check it against exhaustive enumeration only on tiny instances.
Changing the objective weights can change the preferred plan, especially when waiting and
service-failure penalties trade against capital and operating cost.

Therefore the simulator must not be used to decide:

- how many security lanes or counters a real terminal should have;
- how to roster or budget real staff;
- whether to build a real gate or waiting area;
- whether a real route or schedule is profitable;
- whether an airport is safe, compliant or operationally ready.

It can be used to learn why these trade-offs exist and to practise reasoning about them.

## 6. Reproducibility and evidence

The committed evidence includes:

- the full test suite, including API, engine, optimiser, experiments and paper-asset tests;
- scenario and data-validation tests;
- experiment raw records, derived summaries and provenance hashes;
- flow and boarding fingerprints on metric records;
- `progress.md`, which records commands, counts and commit hashes;
- [`AUDIT.md`](AUDIT.md), which lists what was and was not verified.

Known verification gaps are recorded rather than hidden:

- the paper has not been compiled in this environment (no LaTeX engine was installed when
  the audit was written);
- no real-world calibration or external validation exists;
- the deployed site and the old Streamlit service are outside this documentation task;
- only five evaluation seeds are used per cell, so intervals are descriptive.

## 7. If this model were extended

A serious extension would need, at minimum:

1. real, documented airport data and calibration targets;
2. validation against observed arrival, service and boarding distributions;
3. aircraft rotations, turnaround and stand/gate coupling;
4. security and border processes with realistic staffing;
5. revenue and cost accounting with stated scope;
6. uncertainty and sensitivity analysis beyond five seeds;
7. safety and regulatory constraints reviewed by domain experts;
8. independent review before any operational use.

Until then, the correct description is: **a reproducible, synthetic decision laboratory
for airport passenger flow and infrastructure trade-offs** — not a model of a real airport.

Back to: [How the simulator works](RESEARCH_WORKSTATION.md) · [Documentation index](README.md)
