import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { ComparisonBars } from "../components/Charts";
import { Badge, ErrorState, KeyValue, Loading, Panel, SectionTitle } from "../components/ui";
import { dateTime, inr, minutes, nf, pct, secondsLabel, titleCase } from "../lib/format";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";
import type { OptimisationJob } from "../types";

function policyLabel(policy: string): string {
  return (
    {
      no_investment: "No investment",
      greedy_bottleneck: "Greedy bottleneck",
      optimiser: "Optimiser",
    }[policy] ?? titleCase(policy)
  );
}

function statusTone(status: string): "ok" | "warn" | "critical" | "neutral" {
  if (status === "completed") return "ok";
  if (status === "failed") return "critical";
  if (status === "running" || status === "queued") return "warn";
  return "neutral";
}

export default function OptimisationPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const { scenarios, refreshRuns, selectRun, booting } = useWorkspace();
  const [jobs, setJobs] = useState<OptimisationJob[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [materialising, setMaterialising] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [scenarioId, setScenarioId] = useState("flight_bottleneck");
  const [budget, setBudget] = useState("20000000");
  const [seed, setSeed] = useState("101");
  const [beam, setBeam] = useState("2");
  const [depth, setDepth] = useState("4");
  const [evalSeeds, setEvalSeeds] = useState("101, 102, 103");

  const loadJobs = async () => {
    try {
      const next = await api.optimisationJobs();
      setJobs(next);
      setSelectedId((current) => current ?? next[0]?.id ?? null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load jobs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
  }, []);

  const selected = useMemo(
    () => jobs.find((job) => job.id === selectedId) ?? null,
    [jobs, selectedId],
  );

  useEffect(() => {
    if (!selected || selected.status === "completed" || selected.status === "failed") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const next = await api.optimisationJob(selected.id);
        setJobs((current) =>
          current.map((row) => (row.id === next.id ? next : row)),
        );
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Polling failed");
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [selected]);

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const seeds = evalSeeds
        .split(",")
        .map((value) => Number(value.trim()))
        .filter((value) => Number.isFinite(value));
      const job = await api.createOptimisation({
        scenario_id: scenarioId,
        seed: Number(seed),
        budget_override: Number(budget),
        beam_width: Number(beam),
        max_depth: Number(depth),
        evaluation_seeds: seeds.length ? seeds : undefined,
      });
      setJobs((current) => [job, ...current]);
      setSelectedId(job.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start optimisation");
    } finally {
      setSubmitting(false);
    }
  };

  const materialise = async () => {
    if (!selected) return;
    setMaterialising(true);
    setError(null);
    try {
      const run = await api.materialise(selected.id);
      await refreshRuns();
      selectRun(run.id);
      setNotice(`Created replayable run ${run.id}. Opening the digital twin.`);
      navigate("operations");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not materialise plan");
    } finally {
      setMaterialising(false);
    }
  };

  if (booting) return <Loading label="Loading optimisation workspace" />;

  const result = selected?.result ?? null;

  return (
    <div className="page">
      <SectionTitle
        eyebrow="Decision support"
        title="Operational optimisation"
        description="Beam search over engine-validated construction and upgrade actions. Recommendations are compared with no-investment and greedy baselines on validation seeds."
      />

      {error ? <ErrorState message={error} /> : null}
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className="split-layout">
        <Panel title="Optimisation jobs" subtitle={`${jobs.length} persisted jobs`} dense>
          {loading ? <Loading label="Loading jobs" /> : null}
          {!loading && !jobs.length ? (
            <p className="note">No optimisation jobs yet. Configure one below.</p>
          ) : null}
          <div className="scenario-list">
            {jobs.map((job) => (
              <button
                key={job.id}
                type="button"
                className={`scenario-card ${selectedId === job.id ? "is-active" : ""}`}
                onClick={() => setSelectedId(job.id)}
              >
                <div className="scenario-card-head">
                  <strong className="mono">{job.id.slice(0, 16)}</strong>
                  <Badge tone={statusTone(job.status)}>{job.status}</Badge>
                </div>
                <span className="mono">
                  {job.params.scenario_id} · seed {job.params.seed}
                </span>
                <div className="scenario-meta">
                  <span>{dateTime(job.created_at)}</span>
                  <span>{secondsLabel(job.elapsed_seconds)}</span>
                  {job.result ? (
                    <span>{inr(job.result.recommended.objective)} objective</span>
                  ) : null}
                </div>
              </button>
            ))}
          </div>
        </Panel>

        <div className="stack">
          {selected ? (
            <>
              <Panel
                title="Job status"
                subtitle="The solver does not stream intermediate progress"
                actions={<Badge tone={statusTone(selected.status)}>{selected.status}</Badge>}
              >
                <KeyValue
                  rows={[
                    { label: "Scenario", value: selected.params.scenario_id, mono: true },
                    {
                      label: "Search seeds",
                      value: selected.params.search_seeds.join(", "),
                      mono: true,
                    },
                    {
                      label: "Validation seeds",
                      value: selected.params.evaluation_seeds.join(", "),
                      mono: true,
                    },
                    {
                      label: "Budget override",
                      value: inr(selected.params.budget_override),
                    },
                    {
                      label: "Beam / depth",
                      value: `${selected.params.beam_width} / ${selected.params.max_depth}`,
                      mono: true,
                    },
                    {
                      label: "Elapsed",
                      value: secondsLabel(selected.elapsed_seconds),
                    },
                  ]}
                />
                {selected.status === "queued" || selected.status === "running" ? (
                  <>
                    <div className="indeterminate" aria-label="Optimisation running" />
                    <p className="note">
                      {selected.stage}. Elapsed {selected.elapsed_seconds.toFixed(1)} s.
                      The interface shows no percentage because the solver reports none.
                    </p>
                  </>
                ) : null}
                {selected.status === "failed" ? (
                  <ErrorState message={selected.error ?? "Optimisation failed"} />
                ) : null}
              </Panel>

              {result ? (
                <>
                  <Panel
                    title="Recommended plan"
                    subtitle="A recommendation, not an applied action"
                    actions={<Badge tone="accent">not applied</Badge>}
                  >
                    <div className="objective-hero">
                      <span>Mean objective over validation seeds</span>
                      <strong>{nf(result.recommended.objective)}</strong>
                      <small>{inr(result.recommended.objective)}</small>
                    </div>
                    {result.plan_actions.length ? (
                      <ul className="action-list">
                        {result.plan_actions.map((action) => (
                          <li key={`${action.action}-${action.facility_type}`}>
                            <Badge tone={action.action === "construct" ? "accent" : "warn"}>
                              {action.action}
                            </Badge>
                            <strong>
                              {action.units}× {titleCase(action.facility_type)}
                            </strong>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="note">
                        The solver recommends no construction or upgrade action for this
                        configuration.
                      </p>
                    )}
                    <KeyValue
                      rows={[
                        {
                          label: "Capital expenditure",
                          value: inr(result.recommended.realised.capex),
                        },
                        {
                          label: "Within budget",
                          value: result.recommended.realised.within_budget ? "Yes" : "No",
                        },
                        {
                          label: "Budget after",
                          value: inr(result.recommended.realised.available_budget_after),
                        },
                        {
                          label: "Runtime",
                          value: secondsLabel(result.solver.runtime_seconds),
                        },
                        {
                          label: "Plan evaluations",
                          value: nf(result.solver.evaluated_plans),
                        },
                        {
                          label: "Global optimality claimed",
                          value: result.constraints.global_optimality_claimed
                            ? "Yes"
                            : "No",
                        },
                      ]}
                    />
                    <div className="form-actions">
                      <button
                        type="button"
                        className="button primary"
                        onClick={materialise}
                        disabled={materialising}
                      >
                        {materialising
                          ? "Running plan through engine…"
                          : "Evaluate this plan as a run"}
                      </button>
                      <span className="note">
                        This applies the plan only to a new replayable run. It does not
                        mutate any existing run or live state.
                      </span>
                    </div>
                  </Panel>

                  <Panel
                    title="Policy comparison"
                    subtitle="All policies evaluated with the same validation seeds"
                  >
                    <ComparisonBars
                      higherIsBetter={false}
                      rows={result.comparison.map((row) => ({
                        label: policyLabel(row.id),
                        value: row.objective,
                        color:
                          row.id === "optimiser"
                            ? "#34d399"
                            : row.id === "greedy_bottleneck"
                              ? "#fbbf24"
                              : "#64748b",
                        detail: `${inr(row.capital_expenditure)} capex · ${minutes(row.mean_wait_minutes)} mean wait`,
                      }))}
                      unit="INR"
                    />
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Policy</th>
                            <th className="num">Objective</th>
                            <th className="num">Capex</th>
                            <th className="num">Mean wait</th>
                            <th className="num">p95 wait</th>
                            <th className="num">Boarded</th>
                            <th className="num">Unresolved</th>
                            <th className="num">No gate</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.comparison.map((row) => (
                            <tr key={row.id}>
                              <td>{policyLabel(row.id)}</td>
                              <td className="num">{nf(row.objective)}</td>
                              <td className="num">{inr(row.capital_expenditure)}</td>
                              <td className="num">{minutes(row.mean_wait_minutes)}</td>
                              <td className="num">{minutes(row.p95_wait_minutes)}</td>
                              <td className="num">{nf(row.boarded)}</td>
                              <td className="num">{nf(row.unresolved_at_horizon)}</td>
                              <td className="num">{nf(row.no_gate_passengers)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="note">
                      Difference vs no investment:{" "}
                      {nf(result.improvement.vs_no_investment_objective)} (
                      {pct((result.improvement.vs_no_investment_percent ?? 0) / 100)}).{" "}
                      {result.improvement.note}
                    </p>
                  </Panel>

                  <Panel title="Objective and constraints" subtitle="Synthetic valuation assumptions">
                    <div className="objective-breakdown">
                      {[
                        ["Waiting time", result.recommended.mean_metrics.waiting_time_cost],
                        ["Operating cost", result.recommended.mean_metrics.operating_cost_over_horizon],
                        ["Capital charge", result.recommended.mean_metrics.capital_charge],
                        [
                          "Unresolved penalty",
                          result.recommended.mean_metrics.unresolved_passenger_penalty,
                        ],
                        ["No-gate penalty", result.recommended.mean_metrics.no_gate_passenger_penalty],
                      ].map(([label, value]) => (
                        <div key={String(label)}>
                          <span>{label}</span>
                          <strong className="mono">
                            {inr(typeof value === "number" ? value : null)}
                          </strong>
                        </div>
                      ))}
                    </div>
                    <div className="assumption-grid">
                      <div>
                        <h3>Constraints</h3>
                        <ul>
                          <li>Capital expenditure must not exceed the starting budget.</li>
                          <li>Facility limits and prerequisites are enforced by the engine.</li>
                          <li>Gate upgrades are not supported by the model.</li>
                        </ul>
                      </div>
                      <div>
                        <h3>Known limits</h3>
                        <ul className="muted-list">
                          {result.limitations.map((row) => (
                            <li key={row}>{row}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </Panel>
                </>
              ) : null}
            </>
          ) : (
            <Panel title="Configure an optimisation">
              <p className="note">
                Choose a scenario and budget, then submit. Jobs run in a single
                background worker so other API requests remain responsive.
              </p>
            </Panel>
          )}

          <Panel title="New optimisation" subtitle="All parameters are passed to the existing solver">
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
                <span>Budget override (INR)</span>
                <input type="number" value={budget} onChange={(event) => setBudget(event.target.value)} />
              </label>
              <label className="field">
                <span>Seed</span>
                <input type="number" value={seed} onChange={(event) => setSeed(event.target.value)} />
              </label>
              <label className="field">
                <span>Validation seeds</span>
                <input value={evalSeeds} onChange={(event) => setEvalSeeds(event.target.value)} />
                <small>Comma separated; at most five.</small>
              </label>
              <label className="field">
                <span>Beam width</span>
                <input type="number" min={1} max={3} value={beam} onChange={(event) => setBeam(event.target.value)} />
              </label>
              <label className="field">
                <span>Max depth</span>
                <input type="number" min={0} max={8} value={depth} onChange={(event) => setDepth(event.target.value)} />
              </label>
            </div>
            <div className="form-actions">
              <button type="button" className="button primary" onClick={submit} disabled={submitting}>
                {submitting ? "Submitting…" : "Start optimisation"}
              </button>
              <span className="note">
                Larger depth and beam width increase runtime substantially. The solver
                is heuristic.
              </span>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
