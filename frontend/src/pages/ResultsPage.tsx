import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { LineChart } from "../components/Charts";
import { Badge, EmptyState, ErrorState, Loading, Panel, SectionTitle } from "../components/ui";
import { dateTime, inr, minutes, nf, pct } from "../lib/format";
import { seriesAt } from "../lib/twin";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";
import type { RunSummary, TwinPayload } from "../types";

const COLORS = ["#38bdf8", "#34d399", "#fbbf24"];

const COMPARISON_METRICS: { label: string; read: (run: RunSummary) => string }[] = [
  { label: "Passengers admitted", read: (run) => nf(run.kpis.admitted) },
  { label: "Boarded", read: (run) => nf(run.kpis.boarded) },
  { label: "Completed processing", read: (run) => nf(run.kpis.completed_processing) },
  { label: "Unresolved at horizon", read: (run) => nf(run.kpis.unresolved) },
  { label: "Completion rate", read: (run) => pct(run.kpis.completion_rate) },
  { label: "Pooled mean wait", read: (run) => minutes(run.kpis.pooled_mean_wait) },
  { label: "Check-in mean wait", read: (run) => minutes(run.kpis.mean_check_in_wait) },
  { label: "Security mean wait", read: (run) => minutes(run.kpis.mean_security_wait) },
  { label: "Max check-in queue", read: (run) => nf(run.kpis.max_check_in_queue) },
  { label: "Max security queue", read: (run) => nf(run.kpis.max_security_queue) },
  {
    label: "Waiting area peak",
    read: (run) =>
      `${nf(run.kpis.waiting_area_max_occupancy)} / ${nf(run.kpis.waiting_area_capacity)}`,
  },
  { label: "Blocking events", read: (run) => nf(run.kpis.blocking_events) },
  {
    label: "Flights operated",
    read: (run) => `${nf(run.kpis.flights_operated)} / ${nf(run.kpis.flights_scheduled)}`,
  },
  { label: "Unallocated flights", read: (run) => nf(run.kpis.flights_unallocated) },
  { label: "Gate utilisation", read: (run) => pct(run.kpis.gate_utilisation) },
  { label: "Operating cost / hour", read: (run) => inr(run.kpis.operating_cost_per_hour) },
];

function valuesAtGrid(twin: TwinPayload, key: string, grid: number[]) {
  return grid.map((minute) => seriesAt(twin, key, minute));
}

export default function ResultsPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const { runs, selectedRunId, booting, experiments } = useWorkspace();
  const [selected, setSelected] = useState<string[]>([]);
  const [twins, setTwins] = useState<Record<string, TwinPayload>>({});
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (selected.length || !runs.length) return;
    const primary =
      runs.find((row) => row.id === selectedRunId) ?? runs[0];
    const companion = runs.find(
      (row) => row.id !== primary.id && row.scenario_id === primary.scenario_id,
    );
    setSelected(
      [primary.id, companion?.id].filter((value): value is string => Boolean(value)),
    );
  }, [runs, selectedRunId, selected.length]);

  useEffect(() => {
    const missing = selected.filter((id) => !twins[id]);
    if (!missing.length) return;
    let cancelled = false;
    setLoading(true);
    Promise.all(missing.map((id) => api.twin(id).then((payload) => [id, payload] as const)))
      .then((rows) => {
        if (cancelled) return;
        setTwins((current) => {
          const next = { ...current };
          rows.forEach(([id, payload]) => {
            next[id] = payload;
          });
          return next;
        });
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "Could not load run payloads");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected, twins]);

  const chosen = useMemo(
    () => runs.filter((run) => selected.includes(run.id)),
    [runs, selected],
  );
  const scenarioIds = useMemo(
    () => new Set(chosen.map((run) => run.scenario_id)),
    [chosen],
  );
  const durations = useMemo(
    () => new Set(chosen.map((run) => run.config.duration_minutes)),
    [chosen],
  );
  const crossScenario = scenarioIds.size > 1 || durations.size > 1;
  const grid = useMemo(() => {
    const first = chosen.map((run) => twins[run.id]).find(Boolean);
    return first?.series.times ?? [];
  }, [chosen, twins]);

  const toggle = (id: string) => {
    setError(null);
    setSelected((current) => {
      if (current.includes(id)) return current.filter((row) => row !== id);
      if (current.length >= 3) return current;
      return [...current, id];
    });
  };

  if (booting) return <Loading label="Loading results" />;
  if (!runs.length) {
    return (
      <div className="page">
        <SectionTitle title="Results and comparisons" />
        <EmptyState
          title="No results yet"
          body="Completed runs appear here with their exact engine metrics and exportable series."
          action={
            <button type="button" className="button primary" onClick={() => navigate("scenarios")}>
              Run a scenario
            </button>
          }
        />
      </div>
    );
  }

  return (
    <div className="page">
      <SectionTitle
        eyebrow="Analysis"
        title="Results and comparisons"
        description="Compare up to three completed runs. Metrics are read from each run's stored summary; series are read from its stored twin payload."
      />

      {error ? <ErrorState message={error} /> : null}

      {crossScenario ? (
        <div className="warning-banner" role="status">
          <strong>Cross-scenario comparison</strong>
          <span>
            The selected runs do not share the same scenario or window length
            ({[...scenarioIds].join(", ")}). Differences below mix scenario design
            with policy effects and are not like-for-like comparisons. Select runs
            from the same scenario for a valid comparison.
          </span>
        </div>
      ) : null}

      <Panel
        title="Select runs"
        subtitle={`${selected.length} of 3 selected`}
        actions={
          selected.length ? (
            <button type="button" className="button ghost small" onClick={() => setSelected([])}>
              Clear selection
            </button>
          ) : null
        }
        dense
      >
        <div className="run-picker">
          {runs.map((run) => (
            <label
              key={run.id}
              className={`run-option ${selected.includes(run.id) ? "is-selected" : ""}`}
            >
              <input
                type="checkbox"
                checked={selected.includes(run.id)}
                onChange={() => toggle(run.id)}
                disabled={!selected.includes(run.id) && selected.length >= 3}
              />
              <span>
                <strong>{run.label}</strong>
                <small className="mono">
                  {run.scenario_id} · seed {run.seed} · {dateTime(run.created_at)}
                </small>
              </span>
              <Badge tone={run.config.materialised_from_job ? "accent" : "neutral"}>
                {run.config.materialised_from_job ? "from optimiser" : "engine run"}
              </Badge>
            </label>
          ))}
        </div>
      </Panel>

      {loading ? <Loading label="Loading selected run payloads" /> : null}

      {chosen.length ? (
        <>
          <Panel title="Headline metrics" subtitle="End-of-window values; no cross-run normalisation" dense>
            <div className="table-wrap">
              <table className="data-table comparison-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    {chosen.map((run, index) => (
                      <th key={run.id} className="num">
                        <span className="series-swatch" style={{ background: COLORS[index] }} />
                        {run.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {COMPARISON_METRICS.map((metric) => (
                    <tr key={metric.label}>
                      <td>{metric.label}</td>
                      {chosen.map((run) => (
                        <td key={run.id} className="num mono">
                          {metric.read(run)}
                        </td>
                      ))}
                    </tr>
                  ))}
                  <tr>
                    <td>Exports</td>
                    {chosen.map((run) => (
                      <td key={run.id} className="num">
                        <a className="button ghost small" href={api.runExportUrl(run.id, "csv")} download>
                          CSV
                        </a>{" "}
                        <a className="button ghost small" href={api.runExportUrl(run.id, "json")} download>
                          JSON
                        </a>
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel
            title="Passengers in the airport"
            subtitle="Series aligned on simulation minute; each run has its own demand realisation"
          >
            {grid.length ? (
              <LineChart
                times={grid}
                labelForTime={(value) => `${value.toFixed(0)} min`}
                series={chosen.map((run, index) => ({
                  label: `${run.label} (seed ${run.seed})`,
                  color: COLORS[index],
                  values: twins[run.id]
                    ? valuesAtGrid(twins[run.id], "in_airport", grid)
                    : [],
                }))}
                unit="passengers"
              />
            ) : (
              <Loading label="Preparing comparison series" />
            )}
          </Panel>

          <div className="analysis-grid">
            <Panel title="Run configuration" subtitle="Exact overrides recorded with each run">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Seed</th>
                      <th>Demand</th>
                      <th>Facilities</th>
                      <th className="num">Budget</th>
                    </tr>
                  </thead>
                  <tbody>
                    {chosen.map((run) => (
                      <tr key={run.id}>
                        <td className="mono">{run.label}</td>
                        <td className="mono">{run.seed}</td>
                        <td className="mono">{run.config.demand_intensity.toFixed(2)}×</td>
                        <td>
                          {Object.entries(run.config.facility_units)
                            .map(([key, value]) => `${value}× ${key.replace(/_/g, " ")}`)
                            .join(" · ")}
                        </td>
                        <td className="num">{inr(run.config.starting_capital_inr)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
            <Panel title="Committed experiments" subtitle="Independent of the runs selected above">
              <ul className="experiment-summary">
                {experiments.map((experiment) => (
                  <li key={experiment.experiment_id}>
                    <div>
                      <strong className="mono">{experiment.experiment_id}</strong>
                      <small>{experiment.description}</small>
                    </div>
                    <Badge
                      tone={
                        experiment.status === "completed"
                          ? "ok"
                          : experiment.status === "partial"
                            ? "warn"
                            : "neutral"
                      }
                    >
                      {experiment.status} · {nf(experiment.recorded_runs)} runs
                    </Badge>
                  </li>
                ))}
              </ul>
              <p className="note">
                Experiment runtime is not stored in the derived summary. Open
                Experiments for paired comparisons and confidence intervals.
              </p>
            </Panel>
          </div>
        </>
      ) : (
        <EmptyState
          title="Choose at least one run"
          body="Select runs above to compare exact engine metrics and export their series."
        />
      )}
    </div>
  );
}
