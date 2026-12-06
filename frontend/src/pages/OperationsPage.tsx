import { api } from "../api";
import SceneWorkspace from "../components/SceneWorkspace";
import { Badge, KeyValue, Loading, Panel, SectionTitle } from "../components/ui";
import { clock, facilityLabel, inr, minutes, nf, pct, titleCase } from "../lib/format";
import {
  aircraftStatus,
  facilityRuntime,
  seriesAt,
} from "../lib/twin";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";

export default function OperationsPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const { twin, minute, setMinute, runs, selectedRun, selectRun, booting } =
    useWorkspace();
  if (booting) return <Loading label="Loading airport operations" />;
  if (!twin) {
    return (
      <div className="page">
        <SectionTitle title="Airport digital twin" />
        <div className="empty-state">
          <strong>No run loaded</strong>
          <p>Run a scenario to populate the airport digital twin.</p>
          <button type="button" className="button primary" onClick={() => navigate("scenarios")}>
            Open scenarios
          </button>
        </div>
      </div>
    );
  }

  const facilityRows = twin.layout.facilities.map((facility) => ({
    facility,
    runtime: facilityRuntime(twin, facility.facility_id, minute),
  }));

  return (
    <div className="page page-wide">
      <SectionTitle
        eyebrow="Digital twin"
        title="Airport operations"
        description="A schematic 3D reconstruction driven by recorded passenger states, gate allocations and facility intervals. Inspect any object; the clock, charts and inspector share one timestamp."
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
            <a className="button subtle" href={api.runExportUrl(twin.run.id, "json")} download>
              Export run JSON
            </a>
          </div>
        }
      />

      <SceneWorkspace />

      <div className="analysis-grid">
        <Panel
          title="Gate board"
          subtitle="Allocated aircraft only; taxi and runway movements are not modelled"
          actions={
            <Badge tone={twin.kpis.flights_unallocated ? "warn" : "ok"}>
              {nf(twin.kpis.flights_operated)} operated · {nf(twin.kpis.flights_unallocated)} unallocated
            </Badge>
          }
          dense
        >
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Flight</th>
                  <th>Gate</th>
                  <th>Dest.</th>
                  <th>Status</th>
                  <th className="num">Boarded</th>
                  <th className="num">Load</th>
                  <th>Scheduled</th>
                </tr>
              </thead>
              <tbody>
                {twin.aircraft.map((aircraft) => (
                  <tr key={aircraft.flight_id}>
                    <td className="mono">{aircraft.flight_id}</td>
                    <td className="mono">{aircraft.gate_id}</td>
                    <td className="mono">{aircraft.destination}</td>
                    <td>
                      <Badge
                        tone={
                          aircraftStatus(aircraft, minute) === "Boarding"
                            ? "accent"
                            : aircraftStatus(aircraft, minute) === "Departed (schedule)"
                              ? "neutral"
                              : "ok"
                        }
                      >
                        {aircraftStatus(aircraft, minute)}
                      </Badge>
                    </td>
                    <td className="num">
                      {nf(aircraft.boarded)} / {nf(aircraft.seats)}
                    </td>
                    <td className="num">{pct(aircraft.load_factor)}</td>
                    <td className="mono">{clock(twin.meta.start_time, aircraft.departure)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel
          title="Operational event log"
          subtitle="Derived from recorded queue peaks, capacity blocking and boarding"
          dense
        >
          <ol className="event-log">
            {twin.events.map((event) => (
              <li key={`${event.t}-${event.title}`}>
                <button
                  type="button"
                  className={`event-row event-${event.kind}`}
                  onClick={() => setMinute(event.t)}
                  title="Seek replay to this event"
                >
                  <span className="event-time mono">
                    {clock(twin.meta.start_time, event.t)}
                  </span>
                  <span className="event-body">
                    <strong>{event.title}</strong>
                    <small>{event.detail}</small>
                  </span>
                  <span className={`event-mark event-${event.kind}`} />
                </button>
              </li>
            ))}
          </ol>
        </Panel>
      </div>

      <Panel
        title="Facility status at replay time"
        subtitle={`Snapshot at ${clock(twin.meta.start_time, minute)}. Queue values are shared by facility type.`}
        dense
      >
        <div className="table-wrap tall">
          <table className="data-table">
            <thead>
              <tr>
                <th>Facility</th>
                <th>Type</th>
                <th className="num">Capacity</th>
                <th>State</th>
                <th className="num">Queue</th>
                <th className="num">Occupancy</th>
                <th className="num">Served</th>
                <th className="num">Util.</th>
              </tr>
            </thead>
            <tbody>
              {facilityRows.map(({ facility, runtime }) => (
                <tr key={facility.facility_id}>
                  <td className="mono">{facility.facility_id}</td>
                  <td>{facilityLabel(facility.facility_type)}</td>
                  <td className="num">
                    {nf(facility.capacity)} {facility.capacity_unit.replace(/_/g, " ")}
                  </td>
                  <td>
                    <Badge
                      tone={
                        runtime?.severity === "critical"
                          ? "critical"
                          : runtime?.severity === "warn"
                            ? "warn"
                            : "ok"
                      }
                    >
                      {runtime?.severity === "critical"
                        ? "Overloaded"
                        : runtime?.severity === "warn"
                          ? "Congested"
                          : "Nominal"}
                    </Badge>
                  </td>
                  <td className="num">{nf(runtime?.queueLength)}</td>
                  <td className="num">
                    {facility.facility_type === "waiting_area"
                      ? `${nf(runtime?.areaOccupancy)} / ${nf(runtime?.areaCapacity)}`
                      : runtime?.occupant ?? "—"}
                  </td>
                  <td className="num">{nf(runtime?.served)}</td>
                  <td className="num">{pct(runtime?.utilisation)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="analysis-grid">
        <Panel title="Timestamp consistency" subtitle="One clock for the scene and every panel">
          <KeyValue
            rows={[
              { label: "Replay timestamp", value: clock(twin.meta.start_time, minute), mono: true },
              { label: "In airport", value: nf(seriesAt(twin, "in_airport", minute)) },
              { label: "Processing", value: nf(seriesAt(twin, "processing", minute)) },
              { label: "Blocked upstream", value: nf(seriesAt(twin, "blocked", minute)) },
              { label: "Boarded (cumulative)", value: nf(seriesAt(twin, "boarded_cumulative", minute)) },
            ]}
          />
          <p className="note">
            The 3D figures are interpolated between recorded state changes. A
            passenger can begin a short connector walk up to 72 seconds before the
            recorded transition, but never arrives before it.
          </p>
        </Panel>
        <Panel title="Operating context" subtitle="Synthetic assumptions, stated explicitly">
          <div className="stat-row">
            <div>
              <span>Operating cost</span>
              <strong>{inr(twin.kpis.operating_cost_per_hour)}<small>/h</small></strong>
            </div>
            <div>
              <span>Gate utilisation</span>
              <strong>{pct(twin.kpis.gate_utilisation)}</strong>
            </div>
            <div>
              <span>Mean terminal wait</span>
              <strong>{minutes(twin.kpis.pooled_mean_wait)}</strong>
            </div>
            <div>
              <span>Blocking events</span>
              <strong>{nf(twin.kpis.blocking_events)}</strong>
            </div>
          </div>
          <p className="note">
            {titleCase(twin.kpis.currency)} costs are catalogue assumptions. The
            dashboard does not display flight delay because the schedule has no
            actual-departure record.
          </p>
        </Panel>
      </div>
    </div>
  );
}
