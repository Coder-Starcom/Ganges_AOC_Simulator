# Research Experiments (Milestone 8)

This document describes the experimental framework, the design of the two shipped
experiments, the measured results and their limitations. Every number below is read
from `research/experiments/results/<experiment_id>/derived/summary.json`, which is built
from the saved raw run records. Nothing is typed in by hand.

**All data in this milestone is synthetic.** The demand process, service times, facility
capacities, costs and valuation weights are modelling assumptions. The results describe
the behaviour of this simulator; they are not measurements of a real airport.

## 1. Research questions

1. Does optimised infrastructure reduce waiting time, cost and service failure relative to
   no investment?
2. Does it outperform a deterministic greedy bottleneck rule at equal information?
3. How do the answers change with passenger-demand level, capital budget and service-time
   variability?
4. How much does the result vary across independent demand realisations?

## 2. Experimental design

| Element | Main grid | Service variability |
|---|---|---|
| Base scenario | `data/scenarios/flight_bottleneck.json` | same |
| Demand intensity | 0.8 (low), 1.8 (base), 2.6 (peak) | 1.8 |
| Capital budget | INR 5,000,000 and 20,000,000 | INR 20,000,000 |
| Service variability (CV) | check-in 0.35, security 0.30 | 0.35/0.30 and 0.65/0.55 |
| Policies | no investment, greedy bottleneck, optimiser | same |
| Planning seeds | 201, 202, 203 | same |
| Evaluation seeds | 101, 102, 103, 104, 105 | same |
| Cells × policies × seeds | 6 × 3 × 5 = 90 runs | 2 × 3 × 5 = 30 runs |

Everything except the named factor is held fixed: routes, category mix, schedule,
facility catalogue, arrival offsets and objective weights. The scenario is re-validated
after each override.

### Disjoint planning and evaluation seeds

The optimiser and the greedy rule generate **and select** plans using planning seeds
201–203 only. The evaluation seeds 101–105 are never shown to either policy; the chosen
plan is then evaluated once per evaluation seed. The config validator rejects any overlap
between the two sets. This removes the in-sample bias identified in the Milestone 7
closeout, where the scenario seed was both a search and a validation seed.

Policy runs within a cell share the same demand realisation for a given seed, so
comparisons are **paired by seed**.

### Policies

- **No investment** — the empty plan; current facilities and budget.
- **Greedy bottleneck** — the deterministic rule from `optimisation/solver.py`, planning
  on the same seeds.
- **Optimiser** — beam search (`beam_width=2`, `max_depth=6`) over engine-validated
  construction and upgrade actions, selecting the lowest mean objective on the planning
  seeds.

### Metrics

Per run: objective, waiting-time cost, operating cost over the horizon, capital charge,
unresolved and no-gate penalties, total/mean/p95 waiting minutes, admitted, completed,
completion rate, boarded, no-seat, no-gate, capital expenditure, operating cost per hour,
budget remaining and gate utilisation. Definitions are in
[`OPTIMISATION.md`](OPTIMISATION.md); waiting/flow metrics come from the M4 engine and
boarding metrics from the M5 engine.

### Statistical summary

For each cell and policy the aggregation reports the mean, sample standard deviation and
a two-sided 95% Student-t confidence interval of the mean across the five evaluation
seeds (`n=5`, `t=2.776`). For each policy pair it also reports the **paired** per-seed
objective difference, its mean, standard deviation and 95% interval, and whether that
interval excludes zero.

With five seeds these intervals are a description of variability in this sample. They are
not corrected for multiple comparisons, and a single interval excluding zero is not a
strong significance claim. No p-values are reported and no claim of statistical
significance is made.

## 3. Reproducibility

```bash
# Run everything (simulations, aggregation, figures)
python scripts/run_experiments.py --config data/experiments/main_grid.json
python scripts/run_experiments.py --config data/experiments/service_variability.json

# Rebuild summary and figures from saved raw records (no simulation)
python scripts/run_experiments.py --config data/experiments/main_grid.json --aggregate-only

# Rebuild only figures
python scripts/run_experiments.py --config data/experiments/main_grid.json --plots-only

# Discard saved records and rerun from scratch
python scripts/run_experiments.py --config data/experiments/main_grid.json --force
```

An interrupted run resumes: successful run keys are skipped, append-only raw records are
flushed per run, and the config hash is checked before aggregation. A raw record from a
different config hash is refused rather than silently mixed.

### Artifacts

```
research/experiments/results/<experiment_id>/
├── run_manifest.json      # config, config hash, environment, git commit, schema version
├── raw/runs.jsonl         # one JSON record per policy × cell × seed
├── derived/summary.json   # grouped statistics and paired comparisons
├── derived/summary.csv    # flat table of group means/SD/CI for plotting and papers
└── plots/*.png            # figures, plus plots/index.csv provenance list
```

Each raw record contains the run key, experiment and config hash, condition ids, policy,
seed, plan, plan-generation metadata, `evaluation_seconds`, and the complete metric row
with the M4 `flow_fingerprint` and M5 `boarding_fingerprint`.

The shipped results were produced at git `af7a8a7a` with Python 3.12 and NumPy 2.5.5.
Total recorded evaluation time was 25.9 s for the 90 main-grid runs and 10.2 s for the
30 service-variability runs; plan search time is additional and recorded in each
`plan_generation.solver.runtime_seconds`.

## 4. Results

Means are shown with the 95% confidence half-width across five evaluation seeds.

### 4.1 Main grid

| Demand | Budget (INR) | Policy | Objective (INR) | Capex (INR) | Mean wait (min) | Boarded | Plan |
|---|---|---:|---:|---:|---:|---:|---|
| low | 5M | No investment | 144,292 ± 3,647 | 0 | 0.35 | 138.0 | — |
| low | 5M | Greedy | 149,432 ± 1,076 | 250,000 | 0.09 | 139.0 | +1 counter |
| low | 5M | Optimiser | 144,292 ± 3,647 | 0 | 0.35 | 138.0 | none |
| low | 20M | No investment | 144,292 ± 3,647 | 0 | 0.35 | 138.0 | — |
| low | 20M | Greedy | 149,432 ± 1,076 | 250,000 | 0.09 | 139.0 | +1 counter |
| low | 20M | Optimiser | 144,292 ± 3,647 | 0 | 0.35 | 138.0 | none |
| base | 5M | No investment | 387,642 ± 36,441 | 0 | 5.54 | 276.0 | — |
| base | 5M | Greedy | 178,503 ± 14,451 | 500,000 | 0.63 | 325.0 | +2 counters |
| base | 5M | Optimiser | 174,024 ± 3,172 | 1,100,000 | 0.19 | 328.8 | +2 counters, 2 counter upgrades, 1 lane upgrade |
| base | 20M | No investment | 387,642 ± 36,441 | 0 | 5.54 | 276.0 | — |
| base | 20M | Greedy | 178,503 ± 14,451 | 500,000 | 0.63 | 325.0 | +2 counters |
| base | 20M | Optimiser | 174,024 ± 3,172 | 1,100,000 | 0.19 | 328.8 | as above |
| peak | 5M | No investment | 624,443 ± 44,488 | 0 | 8.14 | 354.4 | — |
| peak | 5M | Greedy | 314,654 ± 46,872 | 2,250,000 | 1.16 | 455.6 | +3 counters, +1 lane |
| peak | 5M | Optimiser | 280,556 ± 49,856 | 1,350,000 | 0.98 | 459.0 | +3 counters, 2 counter upgrades, 1 lane upgrade |
| peak | 20M | No investment | 624,443 ± 44,488 | 0 | 8.14 | 354.4 | — |
| peak | 20M | Greedy | 517,250 ± 1,682 | 16,000,000 | 0.04 | 470.8 | +10 counters, +1 lane, +1 waiting area |
| peak | 20M | Optimiser | 280,556 ± 49,856 | 1,350,000 | 0.98 | 459.0 | +3 counters, 2 counter upgrades, 1 lane upgrade |

Budget does not bind for the optimiser at base demand or in either low-demand cell, so
those budget panels are identical. At peak demand the extra 20M budget changes the greedy
plan substantially but not the optimiser's choice.

### 4.2 Paired differences versus the optimiser

Positive values mean the baseline's objective is worse than the optimiser's.

| Demand | Budget | Baseline | Mean paired difference | 95% CI | CI excludes zero |
|---|---|---|---:|---|---|
| low | both | No investment | 0 | [0, 0] | no (identical plan) |
| low | both | Greedy | 5,140 | [2,441, 7,839] | yes |
| base | both | No investment | 213,618 | [179,057, 248,178] | yes |
| base | both | Greedy | 4,479 | [−7,632, 16,590] | no |
| peak | tight | No investment | 343,887 | [314,039, 373,736] | yes |
| peak | tight | Greedy | 34,099 | [28,234, 39,963] | yes |
| peak | standard | No investment | 343,887 | [314,039, 373,736] | yes |
| peak | standard | Greedy | 236,694 | [186,623, 286,766] | yes |

### 4.3 Service variability (base demand, 20M budget)

| Service | Policy | Objective (INR) | Capex (INR) | Mean wait (min) | Boarded | Plan |
|---|---|---:|---:|---:|---:|---|
| baseline | No investment | 387,642 ± 36,441 | 0 | 5.54 | 276.0 | — |
| baseline | Greedy | 178,503 ± 14,451 | 500,000 | 0.63 | 325.0 | +2 counters |
| baseline | Optimiser | 174,024 ± 3,172 | 1,100,000 | 0.19 | 328.8 | +2 counters, 2 counter upgrades, 1 lane upgrade |
| high | No investment | 379,956 ± 30,252 | 0 | 5.31 | 277.4 | — |
| high | Greedy | 208,521 ± 2,312 | 2,250,000 | 0.12 | 327.8 | +3 counters, +1 lane |
| high | Optimiser | 176,133 ± 2,850 | 1,175,000 | 0.22 | 328.4 | +2 counters, 3 counter upgrades, 1 lane upgrade |

Paired differences: baseline-variability optimiser vs greedy 4,479 INR [−7,632, 16,590]
(interval includes zero); high-variability optimiser vs greedy 32,387 INR
[30,807, 33,968] (interval excludes zero).

### 4.4 What the results actually show

- Investment is unnecessary at 0.8× demand: the optimiser correctly returns the empty
  plan and the greedy rule's single counter slightly worsens the objective (paired
  difference +5,140, interval excluding zero) because the capital charge and operating
  cost exceed the small waiting benefit.
- At base demand all three policies differ sharply from no investment, but the optimiser
  and greedy rule are **not distinguishable** at five seeds (paired interval includes
  zero, and the unpaired intervals overlap). Reporting a winner there would overclaim.
- At peak demand with a 5M budget the optimiser is better than greedy by 34,099 INR over
  paired seeds, buying less capacity and accepting slightly higher waiting in exchange
  for much lower operating cost.
- At peak demand with a 20M budget the greedy rule spends 16M on ten counters and one
  waiting area, boards 11.8 more passengers on average, and has a far higher objective
  (517,250 vs 280,556). This is a cost-effectiveness result under the stated synthetic
  weights, not a claim that the optimiser is universally better.
- Higher service variability barely moves the optimiser (174,024 → 176,133) but
  raises the greedy plan's objective (178,503 → 208,521). Under the synthetic weights the
  optimiser buys a cheaper, more robust mix of counter upgrades rather than more units.
- Optimiser objectives vary more across seeds at peak demand (CI half-width ≈ 50k) than at
  base or low demand; the per-seed figure shows individual realisations, including a
  low-cost outlier seed.

## 5. Figures

All figures are in `research/experiments/results/<experiment_id>/plots/`:

| File | Content |
|---|---|
| `waiting_time.png` | Mean waiting time by demand, policy and budget |
| `operating_cost.png` | Horizon operating cost |
| `throughput.png` | Passengers boarded |
| `completion_rate.png` | Share of admitted passengers completing processing |
| `objective_vs_demand.png` | Objective under varying demand |
| `capex_vs_performance.png` | Investment versus objective, labelled by demand |
| `objective_by_seed.png` | Per-seed objective distribution (box + all points) |

Each figure is regenerated from the saved summary; `plots/index.csv` records the source.

## 6. Limitations

- **Synthetic model.** Demand, service times, costs, capacities and weights are invented.
  No result is an empirical finding about a real airport.
- **One scenario, one airport, one 8-hour horizon.** Only demand intensity, budget and
  service CV are varied. Route mix, schedule, fleet and facility catalogue are fixed.
- **Small sample.** Five evaluation seeds. Confidence intervals are t-based descriptions
  of this sample; no multiplicity correction, no formal hypothesis test and no claim of
  statistical significance.
- **Heuristic optimiser.** Beam search gives no global-optimality guarantee. The greedy
  baseline is a rule, not a second optimiser.
- **In-sample planning variants.** Each cell's plan is optimised on that cell's demand
  intensity using planning seeds; the plan is not re-derived per evaluation seed. This is
  the intended decision problem, but the reported optimiser performance is out-of-sample
  only with respect to seed realisation, not to demand level.
- **Instantaneous construction.** Plans take effect immediately; no build time or
  disruption.
- **No revenue.** The objective values waiting and service failures; it cannot support
  profit or welfare claims.
- **Objective sensitivity.** Conclusions about the optimiser-vs-greedy comparison at base
  demand are sensitive to the synthetic cost weights; the paired interval already shows
  no difference at the default weights.
- **No parallel execution.** Runs are sequential; wall-clock time is dominated by plan
  search, not evaluation.

## 7. Extending the experiments

Add a JSON config under `data/experiments/` with the same schema and run the CLI. The
validator enforces non-empty condition lists, at least two evaluation seeds, planning
seeds disjoint from evaluation seeds, unique ids and known objective keys. Adding a
service condition, budget or demand level changes the grid size automatically. New
figures require extending `experiments/plots.py`; the summary and CSV already contain all
cells.
