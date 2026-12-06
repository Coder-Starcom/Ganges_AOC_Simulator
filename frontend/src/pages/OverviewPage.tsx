import { api } from "../api";
import { LineChart, Sparkline } from "../components/Charts";
import SceneWorkspace from "../components/SceneWorkspace";
import { Badge, EmptyState, Loading, Metric, Panel, SectionTitle } from "../components/ui";
import { clock, facilityLabel, inr, minutes, nf, outcomeTone, pct, titleCase } from "../lib/format";
import { outcomeRows, seriesAt } from "../lib/twin";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";
import type { TwinPayload } from "../types";

function seriesValues(twin: TwinPayload, key: string): (number | null)[] {
  return twin.series.series[key] ?? [];
}

function scaled(twin: TwinPayload, key: string): (number | null)[] {
  return seriesValues(twin, key).map((value) =>
    value === null ? null : Math.round(value * 1000) / 10,
  );
}

export default function OverviewPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const {
    booting,
    bootError,
    runs,
    selectedRun,
    selectRun,
    twin,
    minute,
    setMinute,
    experiments,
  } = useWorkspace();

  if (booting) return <Loading label="Connecting to the research API" />;
  if (bootError && !runs.length) {
    return (
      <div className="page">
        <SectionTitle title="Operations overview" />
        <EmptyState
          title="The research API is not available"
          body={bootError}
          action={
            <button type="button" className="button primary" onClick={() => window.location.reload()}>
              Retry connection
            </button>
          }
        />
      </div>
    );
  }
  if (!runs.length || !twin) {
    return (
      <div className="page">
        <SectionTitle
          eyebrow="Research workstation"
          title="Operations overview"
          description="Start from a real engine run. The dashboard never substitutes demonstration values."
        />
        <EmptyState
          title="No completed runs yet"
          body="Run a scenario to produce a replayable twin, operational KPIs and exportable series."
          action={
            <button type="button" className="button primary" onClick={() => navigate("scenarios")}>
              Open scenarios
            </button>
          }
        />
      </div>
    );
  }

  const lastExperiment = experiments.find((row) => row.status === "completed");
  const inAirport = seriesAt(twin, "in_airport", minute) ?? 0;
  const boardedNow = seriesAt(twin, "boarded_cumulative", minute) ?? 0;
  const arrivedNow = seriesAt(twin, "arrived_cumulative", minute) ?? 0;
  const areaNow = seriesAt(twin, "waiting_area", minute) ?? 0;
  const checkInQueue = seriesAt(twin, "check_in_queue", minute) ?? 0;
  const securityQueue = seriesAt(twin, "security_queue", minute) ?? 0;
  const blocked = seriesAt(twin, "blocked", minute) ?? 0;
  const queueProfile = twin.series.series.check_in_queue ?? [];
  const queuePeak = Math.max(
    0,
    ...queueProfile.filter((value): value is number => value !== null),
  );
  const queuePeakIndex = Math.max(0, queueProfile.indexOf(queuePeak));

  return (
    <div className="page">
      <SectionTitle
        eyebrow="Research workstation"
        title="Operations overview"
        description={`Historical replay of ${twin.meta.scenario_name}. All values are recomputed from the selected engine run at the replay timestamp.`}
        actions={
          <div className="title-actions">
            <label className="compact-field">
              <span>Run</span>
              <select
                value={selectedRun?.id ?? ""}
                onChange={(event) => selectRun(event.target.value)}
              >
                {runs.map((run) => (
                  <option key={run.id} value={run.id}>
                    {run.label} · seed {run.seed}
                  </option>
                ))}
              </select>
            </label>
            <a
              className="button subtle"
              href={api.runExportUrl(twin.run.id, "csv")}
              download
            >
              Export series
            </a>
          </div>
        }
      />

      <div className="kpi-grid">
        <Metric
          label="In airport"
          value={nf(inAirport)}
          unit="passengers"
          hint={`${nf(arrivedNow)} arrived · ${nf(boardedNow)} boarded`}
          tone="accent"
        />
        <Metric
          label="Boarded"
          value={nf(boardedNow)}
          unit={`of ${nf(twin.kpis.admitted)} admitted`}
          hint={`${pct(twin.kpis.boarded_share_of_admitted)} of admitted passengers`}
          tone="ok"
        />
        <Metric
          label="Check-in queue"
          value={nf(checkInQueue)}
          unit="waiting"
          hint={`Peak ${nf(twin.kpis.max_check_in_queue)} · ${nf(twin.kpis.mean_check_in_queue, 1)} mean`}
          tone={checkInQueue > 40 ? "critical" : checkInQueue > 20 ? "warn" : "neutral"}
        />
        <Metric
          label="Security queue"
          value={nf(securityQueue)}
          unit="waiting"
          hint={`Peak ${nf(twin.kpis.max_security_queue)} across all lanes`}
          tone={securityQueue > 40 ? "critical" : securityQueue > 20 ? "warn" : "neutral"}
        />
        <Metric
          label="Waiting area"
          value={nf(areaNow)}
          unit={`/ ${nf(twin.kpis.waiting_area_capacity)}`}
          hint={`${nf(blocked)} blocked upstream at this time`}
          tone={areaNow >= twin.kpis.waiting_area_capacity ? "critical" : "warn"}
        />
        <Metric
          label="Mean terminal wait"
          value={minutes(twin.kpis.pooled_mean_wait)}
          hint={`Check-in ${minutes(twin.kpis.mean_check_in_wait)} · security ${minutes(twin.kpis.mean_security_wait)}`}
        />
        <Metric
          label="Flights operated"
          value={`${nf(twin.kpis.flights_operated)} / ${nf(twin.kpis.flights_scheduled)}`}
          hint={`${nf(twin.kpis.flights_unallocated)} unallocated · ${pct(twin.kpis.gate_utilisation)} gate use`}
          tone={twin.kpis.flights_unallocated > 0 ? "warn" : "ok"}
        />
        <Metric
          label="Operating cost"
          value={inr(twin.kpis.operating_cost_per_hour)}
          unit="/ hour"
          hint={`Synthetic assumption · ${twin.kpis.currency}`}
        />
      </div>

      <SceneWorkspace compact />

      <div className="analysis-grid">
        <Panel
          title="Arrivals and boardings"
          subtitle="Cumulative passengers from recorded timestamps"
        >
          <LineChart
            times={twin.series.times}
            cursor={minute}
            onSeek={setMinute}
            labelForTime={(value) => clock(twin.meta.start_time, value)}
            series={[
              {
                label: "Arrived",
                color: "#38bdf8",
                values: seriesValues(twin, "arrived_cumulative"),
              },
              {
                label: "Boarded",
                color: "#34d399",
                values: seriesValues(twin, "boarded_cumulative"),
              },
            ]}
            unit="passengers"
            area
          />
        </Panel>
        <Panel
          title="Passengers in the terminal"
          subtitle="In airport, processing and post-security occupancy"
        >
          <LineChart
            times={twin.series.times}
            cursor={minute}
            onSeek={setMinute}
            labelForTime={(value) => clock(twin.meta.start_time, value)}
            series={[
              { label: "In airport", color: "#38bdf8", values: seriesValues(twin, "in_airport") },
              { label: "Processing", color: "#fbbf24", values: seriesValues(twin, "processing") },
              { label: "Waiting area", color: "#34d399", values: seriesValues(twin, "waiting_area") },
              { label: "Blocked", color: "#f87171", values: seriesValues(twin, "blocked"), dashed: true },
            ]}
            unit="passengers"
          />
        </Panel>
      </div>

      <div className="analysis-grid">
        <Panel
          title="Queues over time"
          subtitle="One FIFO queue per facility type; sampled every minute"
        >
          <LineChart
            times={twin.series.times}
            cursor={minute}
            onSeek={setMinute}
            labelForTime={(value) => clock(twin.meta.start_time, value)}
            series={[
              {
                label: "Check-in queue",
                color: "#fbbf24",
                values: seriesValues(twin, "check_in_queue"),
              },
              {
                label: "Security queue",
                color: "#f87171",
                values: seriesValues(twin, "security_queue"),
              },
            ]}
            unit="passengers waiting"
          />
        </Panel>
        <Panel
          title="Facility utilisation"
          subtitle="Recorded service intervals divided by available channels"
        >
          <LineChart
            times={twin.series.times}
            cursor={minute}
            onSeek={setMinute}
            labelForTime={(value) => clock(twin.meta.start_time, value)}
            series={[
              {
                label: "Check-in",
                color: "#38bdf8",
                values: scaled(twin, "check_in_utilisation"),
              },
              {
                label: "Security",
                color: "#a78bfa",
                values: scaled(twin, "security_utilisation"),
              },
            ]}
            unit="percent"
          />
        </Panel>
      </div>

      <div className="analysis-grid">
        <Panel
          title="Passenger outcomes"
          subtitle="Classified by the boarding model at the end of the window"
        >
          <div className="outcome-list">
            {outcomeRows(twin.kpis, 8).map(([name, value]) => (
              <div key={name} className="outcome-row">
                <Badge tone={outcomeTone(name)}>{nf(value)}</Badge>
                <span>{titleCase(name)}</span>
                <div className="outcome-track">
                  <i
                    style={{
                      width: `${Math.max(1, (value / Math.max(1, twin.kpis.admitted)) * 100)}%`,
                    }}
                  />
                </div>
                <strong className="mono">{pct(value / twin.kpis.admitted)}</strong>
              </div>
            ))}
          </div>
          <p className="note">
            Outcomes are engine categories, not inferred UI states. “Late boarding”
            means the passenger reached the gate after the boarding window closed.
          </p>
        </Panel>
        <Panel
          title="What this run can and cannot show"
          subtitle="Presentation limits are part of the research result"
        >
          <div className="assumption-grid">
            <div>
              <h3>Derived for the twin</h3>
              <ul>
                {twin.assumptions.spatial.map((row) => (
                  <li key={row}>{row}</li>
                ))}
              </ul>
            </div>
            <div>
              <h3>Not modelled</h3>
              <ul className="muted-list">
                {twin.assumptions.not_modelled.map((row) => (
                  <li key={row}>{row}</li>
                ))}
              </ul>
            </div>
          </div>
          <div className="run-facts">
            <Sparkline values={seriesValues(twin, "in_airport")} />
            <div>
              <span className="mono">
                {lastExperiment
                  ? `Committed experiment: ${lastExperiment.experiment_id} (${lastExperiment.recorded_runs} runs)`
                  : "No committed experiment found"}
              </span>
              <span className="mono">
                Queue peak time:{" "}
                {clock(
                  twin.meta.start_time,
                  twin.series.times[queuePeakIndex] ?? 0,
                )}
              </span>
            </div>
          </div>
        </Panel>
      </div>

      <Panel
        title="Facility inventory"
        subtitle="Only facilities present in the engine state are drawn and listed"
        dense
      >
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Facility</th>
                <th>Type</th>
                <th className="num">Capacity</th>
                <th className="num">Served</th>
                <th className="num">Utilisation</th>
                <th className="num">Cost / hour</th>
              </tr>
            </thead>
            <tbody>
              {twin.layout.facilities.map((facility) => {
                const metric = twin.facility_metrics.find(
                  (row) => row.facility_id === facility.facility_id,
                );
                return (
                  <tr key={facility.facility_id}>
                    <td className="mono">{facility.facility_id}</td>
                    <td>{facilityLabel(facility.facility_type)}</td>
                    <td className="num">
                      {nf(facility.capacity)} {facility.capacity_unit.replace(/_/g, " ")}
                    </td>
                    <td className="num">{metric ? nf(metric.served) : "—"}</td>
                    <td className="num">
                      {metric?.utilisation !== null && metric?.utilisation !== undefined
                        ? pct(metric.utilisation)
                        : "—"}
                    </td>
                    <td className="num">{inr(facility.operating_cost_per_hour)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
