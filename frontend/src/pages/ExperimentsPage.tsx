import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { ComparisonBars } from "../components/Charts";
import { Badge, ErrorState, Loading, Panel, SectionTitle } from "../components/ui";
import { inr, minutes, nf, titleCase } from "../lib/format";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";
import type { Experiment, ExperimentGroup, OptimisationJob } from "../types";

const POLICIES = ["no_investment", "greedy_bottleneck", "optimiser"] as const;

function policyLabel(policy: string): string {
  return (
    {
      no_investment: "No investment",
      greedy_bottleneck: "Greedy bottleneck",
      optimiser: "Optimiser",
    }[policy] ?? titleCase(policy)
  );
}

function stat(group: ExperimentGroup, key: string): number | null {
  return group.metrics[key]?.mean ?? null;
}

export default function ExperimentsPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const { experiments, scenarios, booting } = useWorkspace();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [demand, setDemand] = useState("all");
  const [budget, setBudget] = useState("all");
  const [policy, setPolicy] = useState("all");
  const [scenarioId, setScenarioId] = useState("");
  const [budgetOverride, setBudgetOverride] = useState("20000000");
  const [seed, setSeed] = useState("101");
  const [beam, setBeam] = useState("2");
  const [depth, setDepth] = useState("4");
  const [job, setJob] = useState<OptimisationJob | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!selectedId && experiments.length) setSelectedId(experiments[0].experiment_id);
  }, [experiments, selectedId]);

  useEffect(() => {
    const playable = scenarios.filter((row) => row.playable);
    if (!scenarioId && playable.length) setScenarioId(playable[0].scenario_id);
  }, [scenarios, scenarioId]);

  const selected: Experiment | null = useMemo(
    () => experiments.find((row) => row.experiment_id === selectedId) ?? null,
    [experiments, selectedId],
  );

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.optimisationJob(job.id);
        setJob(next);
      } catch (reason) {
        setJobError(reason instanceof Error ? reason.message : "Polling failed");
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [job]);

  const filteredGroups = useMemo(() => {
    if (!selected) return [];
    return selected.groups.filter(
      (group) =>
        (demand === "all" || group.demand_condition.id === demand) &&
        (budget === "all" || group.budget_condition.id === budget) &&
        (policy === "all" || group.policy === policy),
    );
  }, [selected, demand, budget, policy]);

  const startComparison = async () => {
    setSubmitting(true);
    setJobError(null);
    try {
      const created = await api.createOptimisation({
        scenario_id: scenarioId,
        seed: Number(seed),
        budget_override: Number(budgetOverride),
        beam_width: Number(beam),
        max_depth: Number(depth),
        evaluation_seeds: [Number(seed), Number(seed) + 1, Number(seed) + 2],
      });
      setJob(created);
    } catch (reason) {
      setJobError(reason instanceof Error ? reason.message : "Could not start comparison");
    } finally {
      setSubmitting(false);
    }
  };

  if (booting) return <Loading label="Loading experiments" />;
  if (!experiments.length) {
    return (
      <div className="page">
        <SectionTitle title="Research experiments" />
        <div className="empty-state">
          <strong>No experiment configurations found</strong>
          <p>
            Add a configuration under <code>data/experiments/</code> and run it with
            the existing experiment CLI. The dashboard only displays committed
            results.
          </p>
        </div>
      </div>
    );
  }

  const comparisonRows = selected?.comparisons.filter(
    (row) =>
      (demand === "all" || row.demand_condition_id === demand) &&
      (budget === "all" || row.budget_condition_id === budget),
  );

  return (
    <div className="page">
      <SectionTitle
        eyebrow="Research"
        title="Experiments"
        description="Committed experiment artefacts, exactly as produced by the experiment runner. No result is recomputed or invented in the browser."
      />

      <div className="split-layout">
        <Panel title="Experiment designs" subtitle={`${experiments.length} configurations`} dense>
          <div className="scenario-list">
            {experiments.map((experiment) => (
              <button
                key={experiment.experiment_id}
                type="button"
                className={`scenario-card ${
                  selectedId === experiment.experiment_id ? "is-active" : ""
                }`}
                onClick={() => setSelectedId(experiment.experiment_id)}
              >
                <div className="scenario-card-head">
                  <strong className="mono">{experiment.experiment_id}</strong>
                  <Badge
                    tone={
                      experiment.status === "completed"
                        ? "ok"
                        : experiment.status === "partial"
                          ? "warn"
                          : "neutral"
                    }
                  >
                    {experiment.status.replace("_", " ")}
                  </Badge>
                </div>
                <p>{experiment.description}</p>
                <div className="scenario-meta">
                  <span>
                    {nf(experiment.recorded_runs)} / {nf(experiment.expected_runs)} runs
                  </span>
                  <span>{experiment.groups.length} cells</span>
                  {experiment.environment?.python ? (
                    <span>Python {experiment.environment.python}</span>
                  ) : null}
                </div>
              </button>
            ))}
          </div>
          <div className="panel-footnote">
            <span className="mono">config hash</span>
            <code>{selected?.config_hash?.slice(0, 24) ?? "—"}</code>
          </div>
        </Panel>

        <div className="stack">
          {selected ? (
            <>
              <Panel
                title={selected.experiment_id}
                subtitle={selected.description}
                actions={
                  <div className="title-actions">
                    <a
                      className="button subtle small"
                      href={api.experimentExportUrl(selected.experiment_id, "csv")}
                      download
                    >
                      CSV
                    </a>
                    <a
                      className="button subtle small"
                      href={api.experimentExportUrl(selected.experiment_id, "json")}
                      download
                    >
                      JSON
                    </a>
                  </div>
                }
              >
                <div className="config-summary">
                  <div>
                    <span>Execution</span>
                    <strong>{selected.status}</strong>
                  </div>
                  <div>
                    <span>Recorded runs</span>
                    <strong>
                      {nf(selected.recorded_runs)} / {nf(selected.expected_runs)}
                    </strong>
                  </div>
                  <div>
                    <span>Failed</span>
                    <strong>{nf(selected.failed_runs)}</strong>
                  </div>
                  <div>
                    <span>Comparisons</span>
                    <strong>{selected.comparisons.length}</strong>
                  </div>
                </div>
                {selected.environment ? (
                  <p className="note mono">
                    Recorded with Python {selected.environment.python} · NumPy{" "}
                    {selected.environment.numpy} · commit{" "}
                    {selected.environment.code_version?.slice(0, 10)}
                  </p>
                ) : null}
                <div className="filter-row">
                  <label className="compact-field">
                    <span>Demand</span>
                    <select value={demand} onChange={(event) => setDemand(event.target.value)}>
                      <option value="all">All</option>
                      {[...new Set(selected.groups.map((g) => g.demand_condition.id))].map(
                        (id) => (
                          <option key={id} value={id}>
                            {id}
                          </option>
                        ),
                      )}
                    </select>
                  </label>
                  <label className="compact-field">
                    <span>Budget</span>
                    <select value={budget} onChange={(event) => setBudget(event.target.value)}>
                      <option value="all">All</option>
                      {[...new Set(selected.groups.map((g) => g.budget_condition.id))].map(
                        (id) => (
                          <option key={id} value={id}>
                            {id}
                          </option>
                        ),
                      )}
                    </select>
                  </label>
                  <label className="compact-field">
                    <span>Policy</span>
                    <select value={policy} onChange={(event) => setPolicy(event.target.value)}>
                      <option value="all">All</option>
                      {POLICIES.map((name) => (
                        <option key={name} value={name}>
                          {policyLabel(name)}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="table-wrap tall">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Policy</th>
                        <th>Demand</th>
                        <th>Budget</th>
                        <th className="num">Objective</th>
                        <th className="num">Mean wait</th>
                        <th className="num">p95 wait</th>
                        <th className="num">Boarded</th>
                        <th className="num">Unresolved</th>
                        <th className="num">Capex</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredGroups.map((group) => (
                        <tr
                          key={`${group.policy}-${group.demand_condition.id}-${group.budget_condition.id}-${group.service_condition.id}`}
                        >
                          <td>
                            <Badge
                              tone={
                                group.policy === "optimiser"
                                  ? "accent"
                                  : group.policy === "greedy_bottleneck"
                                    ? "warn"
                                    : "neutral"
                              }
                            >
                              {policyLabel(group.policy)}
                            </Badge>
                          </td>
                          <td>{group.demand_condition.label ?? group.demand_condition.id}</td>
                          <td className="mono">{group.budget_condition.id}</td>
                          <td className="num">{nf(stat(group, "objective"))}</td>
                          <td className="num">{minutes(stat(group, "mean_wait_minutes"))}</td>
                          <td className="num">{minutes(stat(group, "p95_wait_minutes"))}</td>
                          <td className="num">{nf(stat(group, "boarded"))}</td>
                          <td className="num">{nf(stat(group, "unresolved_at_horizon"))}</td>
                          <td className="num">{inr(stat(group, "capital_expenditure"))}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>

              <Panel
                title="Paired comparisons"
                subtitle="Difference is first minus second across the recorded seeds; 95% CI"
                dense
              >
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Comparison</th>
                        <th>Condition</th>
                        <th className="num">Mean difference</th>
                        <th className="num">95% CI</th>
                        <th className="num">n</th>
                        <th>Conclusion</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(comparisonRows ?? []).map((row, index) => (
                        <tr key={`${row.first}-${row.second}-${row.demand_condition_id}-${row.budget_condition_id}-${index}`}>
                          <td>
                            {policyLabel(row.first)} − {policyLabel(row.second)}
                          </td>
                          <td className="mono">
                            {row.demand_condition_id} / {row.budget_condition_id}
                          </td>
                          <td className="num">{nf(row.mean_difference)}</td>
                          <td className="num mono">
                            [{nf(row.ci95_low)}, {nf(row.ci95_high)}]
                          </td>
                          <td className="num">{row.n}</td>
                          <td>
                            <Badge tone={row.excludes_zero ? "ok" : "neutral"}>
                              {row.excludes_zero
                                ? "CI excludes zero"
                                : "CI includes zero"}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="note">
                  A CI excluding zero supports a difference on these seeds; it is
                  not a claim about unobserved demand or real airports.
                </p>
              </Panel>
            </>
          ) : null}
        </div>
      </div>

      <Panel
        title="Run a policy comparison"
        subtitle="Uses the existing beam-search optimiser and baselines; this is a new job, not a committed artefact"
      >
        <div className="form-grid">
          <label className="field">
            <span>Scenario</span>
            <select value={scenarioId} onChange={(event) => setScenarioId(event.target.value)}>
              {scenarios
                .filter((row) => row.playable)
                .map((row) => (
                  <option key={row.scenario_id} value={row.scenario_id}>
                    {row.name}
                  </option>
                ))}
            </select>
          </label>
          <label className="field">
            <span>Seed</span>
            <input type="number" value={seed} onChange={(event) => setSeed(event.target.value)} />
          </label>
          <label className="field">
            <span>Budget (INR)</span>
            <input
              type="number"
              value={budgetOverride}
              onChange={(event) => setBudgetOverride(event.target.value)}
            />
          </label>
          <label className="field">
            <span>Beam width</span>
            <input
              type="number"
              min={1}
              max={3}
              value={beam}
              onChange={(event) => setBeam(event.target.value)}
            />
          </label>
          <label className="field">
            <span>Max depth</span>
            <input
              type="number"
              min={0}
              max={8}
              value={depth}
              onChange={(event) => setDepth(event.target.value)}
            />
          </label>
        </div>
        <div className="form-actions">
          <button
            type="button"
            className="button primary"
            onClick={startComparison}
            disabled={submitting || (job !== null && (job.status === "queued" || job.status === "running"))}
          >
            {submitting ? "Submitting…" : "Run comparison"}
          </button>
          <span className="note">
            The solver reports no intermediate progress; the bar is intentionally
            indeterminate.
          </span>
        </div>
        {jobError ? <ErrorState message={jobError} /> : null}
        {job ? (
          <div className="job-card">
            <div className="job-head">
              <div>
                <strong className="mono">{job.id}</strong>
                <span>{job.stage}</span>
              </div>
              <Badge
                tone={
                  job.status === "completed"
                    ? "ok"
                    : job.status === "failed"
                      ? "critical"
                      : "warn"
                }
              >
                {job.status}
              </Badge>
            </div>
            {job.status === "queued" || job.status === "running" ? (
              <>
                <div className="indeterminate" aria-label="Optimisation running" />
                <p className="note">
                  Elapsed {job.elapsed_seconds.toFixed(1)} s. This interface does not
                  invent a percentage when the solver does not report one.
                </p>
              </>
            ) : null}
            {job.status === "failed" ? <ErrorState message={job.error ?? "Job failed"} /> : null}
            {job.status === "completed" && job.result ? (
              <>
                <ComparisonBars
                  rows={job.result.comparison.map((row) => ({
                    label: policyLabel(row.id),
                    value: row.objective,
                    color:
                      row.id === "optimiser"
                        ? "#34d399"
                        : row.id === "greedy_bottleneck"
                          ? "#fbbf24"
                          : "#64748b",
                    detail: `${inr(row.capital_expenditure)} capex`,
                  }))}
                  unit="INR objective"
                />
                <div className="form-actions">
                  <button
                    type="button"
                    className="button subtle"
                    onClick={() => navigate("optimisation")}
                  >
                    Open in optimisation workspace
                  </button>
                  <span className="note">
                    Objective {nf(job.result.recommended.objective)} ·{" "}
                    {job.result.solver.evaluated_plans} plan evaluations ·{" "}
                    {job.result.solver.runtime_seconds.toFixed(1)} s. Global
                    optimality is not claimed.
                  </span>
                </div>
              </>
            ) : null}
          </div>
        ) : null}
      </Panel>
    </div>
  );
}
