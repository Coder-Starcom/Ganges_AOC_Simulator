import { lazy, Suspense } from "react";
import { useWorkspace } from "../state/Workspace";
import { clock, facilityLabel, inr, minutes, nf, pct, titleCase } from "../lib/format";
import {
  aircraftStatus,
  facilityRuntime,
  PHASE_LABEL,
  sampleAgent,
  seriesAt,
} from "../lib/twin";
import type { TwinLayers } from "./TwinViewport";
import { Badge, KeyValue, Loading, Toggle } from "./ui";

const TwinViewport = lazy(() => import("./TwinViewport"));

const LAYER_LABELS: { key: keyof TwinLayers; label: string; hint: string }[] = [
  { key: "queues", label: "Queues", hint: "Measured queue length per facility type" },
  { key: "utilisation", label: "Utilisation", hint: "Gateway/lane load from assigned service intervals" },
  { key: "routes", label: "Walkways", hint: "Schematic presentation routes" },
  { key: "congestion", label: "Congestion", hint: "Amber/red when measured queues are high" },
  { key: "flights", label: "Aircraft", hint: "Only aircraft with a gate allocation" },
];

function FacilityInspector({ facilityId }: { facilityId: string }) {
  const { twin, minute, focusFacility, setSelection } = useWorkspace();
  if (!twin) return null;
  const runtime = facilityRuntime(twin, facilityId, minute);
  if (!runtime) return null;
  const { facility } = runtime;
  const metric = twin.facility_metrics.find((row) => row.facility_id === facilityId);
  return (
    <div className="inspector">
      <div className="inspector-head">
        <div>
          <span className="eyebrow">{facilityLabel(facility.facility_type)}</span>
          <h2>{facility.facility_id}</h2>
        </div>
        <Badge
          tone={
            runtime.severity === "critical"
              ? "critical"
              : runtime.severity === "warn"
                ? "warn"
                : "ok"
          }
        >
          {runtime.severity === "critical"
            ? "Overloaded"
            : runtime.severity === "warn"
              ? "Congested"
              : "Nominal"}
        </Badge>
      </div>
      <KeyValue
        rows={[
          {
            label: "Capacity",
            value: `${nf(facility.capacity)} ${facility.capacity_unit.replace(/_/g, " ")}`,
          },
          {
            label: "Served this window",
            value: metric ? nf(metric.served) : "—",
          },
          {
            label: "Utilisation",
            value: metric?.utilisation !== null && metric?.utilisation !== undefined
              ? pct(metric.utilisation)
              : "—",
          },
          {
            label: "Operating cost",
            value: `${inr(facility.operating_cost_per_hour)} / h`,
          },
          {
            label: "Upgrade level",
            value: `${facility.upgrade_level}`,
          },
        ]}
      />
      {runtime.queueKey ? (
        <div className="inspector-block">
          <h3>Queue</h3>
          <div className="queue-readout">
            <strong>{nf(runtime.queueLength)}</strong>
            <span>passengers waiting at this facility type</span>
          </div>
          <p className="note">
            The engine keeps one FIFO queue per facility type, not per unit. Every
            counter or lane draws from the same measured queue.
          </p>
        </div>
      ) : null}
      {facility.facility_type === "check_in_counter" ||
      facility.facility_type === "security_lane" ? (
        <div className="inspector-block">
          <h3>Current occupant</h3>
          <p className="mono">{runtime.occupant ?? "Idle at this timestamp"}</p>
          <p className="note">
            Occupancy comes from the service interval recorded for the assigned
            channel.
          </p>
        </div>
      ) : null}
      {facility.facility_type === "waiting_area" ? (
        <div className="inspector-block">
          <h3>Post-security occupancy</h3>
          <div className="queue-readout">
            <strong>
              {nf(runtime.areaOccupancy)} / {nf(runtime.areaCapacity)}
            </strong>
            <span>passengers in the waiting area</span>
          </div>
          <p className="note">
            {nf(twin.kpis.blocking_events)} blocking events occurred because this
            area reached capacity.
          </p>
        </div>
      ) : null}
      {facility.facility_type === "gate" ? (
        <div className="inspector-block">
          <h3>Aircraft at stand</h3>
          {runtime.aircraft ? (
            <KeyValue
              rows={[
                { label: "Flight", value: runtime.aircraft.flight_id, mono: true },
                { label: "Destination", value: runtime.aircraft.destination, mono: true },
                {
                  label: "Status",
                  value: aircraftStatus(runtime.aircraft, minute),
                },
                {
                  label: "Boarded",
                  value: `${nf(runtime.aircraft.boarded)} / ${nf(runtime.aircraft.seats)}`,
                },
              ]}
            />
          ) : (
            <p className="note">No allocated aircraft at this stand at this time.</p>
          )}
        </div>
      ) : null}
      <div className="inspector-actions">
        <button
          type="button"
          className="button subtle"
          onClick={() => focusFacility(facilityId)}
        >
          Focus camera
        </button>
        <button
          type="button"
          className="button ghost"
          onClick={() => setSelection(null)}
        >
          Clear
        </button>
      </div>
    </div>
  );
}

function AircraftInspector({ flightId }: { flightId: string }) {
  const { twin, minute, setSelection, focusFacility } = useWorkspace();
  if (!twin) return null;
  const aircraft = twin.aircraft.find((row) => row.flight_id === flightId);
  if (!aircraft) {
    return (
      <div className="inspector">
        <p className="note">This aircraft is not present at the selected time.</p>
        <button type="button" className="button ghost" onClick={() => setSelection(null)}>
          Clear
        </button>
      </div>
    );
  }
  return (
    <div className="inspector">
      <div className="inspector-head">
        <div>
          <span className="eyebrow">Flight</span>
          <h2>{aircraft.flight_id}</h2>
        </div>
        <Badge tone="accent">{aircraftStatus(aircraft, minute)}</Badge>
      </div>
      <KeyValue
        rows={[
          { label: "Destination", value: aircraft.destination, mono: true },
          { label: "Gate", value: aircraft.gate_id, mono: true },
          {
            label: "Boarding opens",
            value: aircraft.boarding_start === null
              ? "—"
              : clock(twin.meta.start_time, aircraft.boarding_start),
            mono: true,
          },
          {
            label: "Boarding closes",
            value: aircraft.boarding_close === null
              ? "—"
              : clock(twin.meta.start_time, aircraft.boarding_close),
            mono: true,
          },
          {
            label: "Scheduled departure",
            value: clock(twin.meta.start_time, aircraft.departure),
            mono: true,
          },
          { label: "Seats", value: nf(aircraft.seats) },
          { label: "Boarded", value: nf(aircraft.boarded) },
          { label: "Load factor", value: pct(aircraft.load_factor) },
        ]}
      />
      <p className="note">
        Aircraft are shown only while a gate allocation exists and are removed at
        the scheduled departure. Taxi, runway sequencing and turnaround are not
        modelled, so no taxi movement is animated.
      </p>
      <div className="inspector-actions">
        <button
          type="button"
          className="button subtle"
          onClick={() => focusFacility(aircraft.gate_id)}
        >
          Focus gate
        </button>
        <button type="button" className="button ghost" onClick={() => setSelection(null)}>
          Clear
        </button>
      </div>
    </div>
  );
}

function GroupInspector({ ids, count }: { ids: string[]; count: number }) {
  const { twin, minute, setSelection } = useWorkspace();
  if (!twin) return null;
  const agents = ids
    .map((id) => twin.agents.find((agent) => agent.id === id))
    .filter((agent): agent is NonNullable<typeof agent> => Boolean(agent));
  const representative = agents[0];
  const live = representative ? sampleAgent(representative, minute) : null;
  const reachedStages = (representative?.stages ?? []).filter(
    (row) => (row.queued_at ?? row.entered_at ?? 0) <= minute,
  );
  const stage = reachedStages[reachedStages.length - 1];
  const outcomes = new Map<string, number>();
  const destinations = new Map<string, number>();
  for (const agent of agents) {
    outcomes.set(agent.outcome, (outcomes.get(agent.outcome) ?? 0) + 1);
    destinations.set(agent.destination, (destinations.get(agent.destination) ?? 0) + 1);
  }
  return (
    <div className="inspector">
      <div className="inspector-head">
        <div>
          <span className="eyebrow">Passenger group</span>
          <h2>{nf(count)} passengers</h2>
        </div>
        <Badge tone="accent">Visual aggregate</Badge>
      </div>
      <p className="note">
        This icon represents {nf(count)} real passengers from the simulation. The
        aggregation factor changes rendering only; every metric on this dashboard
        uses the exact passenger count.
      </p>
      <KeyValue
        rows={[
          {
            label: "Current phase",
            value: live ? PHASE_LABEL[live.phase] : "Not yet in the terminal",
          },
          {
            label: "Last recorded stage",
            value: stage ? stage.stage : "—",
          },
          {
            label: "Facility",
            value: stage?.facility ?? "—",
            mono: true,
          },
          {
            label: "Destination mix",
            value: [...destinations.entries()]
              .map(([name, value]) => `${name} ×${value}`)
              .join(", ") || "—",
            mono: true,
          },
          {
            label: "Outcome mix (members)",
            value: [...outcomes.entries()]
              .map(([name, value]) => `${titleCase(name)} ×${value}`)
              .join(", "),
          },
        ]}
      />
      {representative ? (
        <div className="inspector-block">
          <h3>Represented passenger journey</h3>
          <ol className="stage-list">
            {representative.stages.map((row) => (
              <li key={`${row.stage}-${row.facility ?? "none"}`}>
                <strong>{row.stage}</strong>
                <span>{row.facility ?? "—"}</span>
                <em>
                  {row.wait_minutes !== null
                    ? `waited ${minutes(row.wait_minutes)}`
                    : row.queued_at !== undefined
                      ? `since ${clock(twin.meta.start_time, row.queued_at)}`
                      : ""}
                </em>
              </li>
            ))}
          </ol>
          <p className="mono note">
            Sample passenger {representative.id} · {representative.category} ·{" "}
            {representative.destination}
          </p>
        </div>
      ) : null}
      <div className="inspector-actions">
        <button type="button" className="button ghost" onClick={() => setSelection(null)}>
          Clear
        </button>
      </div>
    </div>
  );
}

export default function SceneWorkspace({
  compact = false,
  children,
}: {
  compact?: boolean;
  children?: React.ReactNode;
}) {
  const {
    twin,
    twinLoading,
    twinError,
    clockRef,
    layers,
    toggleLayer,
    aggregation,
    selection,
    setSelection,
    roofVisible,
    setRoofVisible,
    focusId,
    focusToken,
    resetToken,
    resetView,
    runs,
    selectedRunId,
    selectRun,
    minute,
  } = useWorkspace();

  if (twinLoading) return <Loading label="Loading simulation twin" />;
  if (twinError) {
    return (
      <div className="error-state" role="alert">
        <strong>Twin unavailable</strong>
        <p>{twinError}</p>
      </div>
    );
  }
  if (!twin) {
    return (
      <div className="empty-state">
        <strong>No completed run loaded</strong>
        <p>Run a scenario to generate a replayable 3D twin payload.</p>
      </div>
    );
  }

  return (
    <div className={`scene-workspace ${compact ? "is-compact" : ""}`}>
      <div className="scene-main">
        <div className="scene-toolbar">
          <div className="toolbar-group">
            {LAYER_LABELS.map((layer) => (
              <button
                key={layer.key}
                type="button"
                className={layers[layer.key] ? "chip is-active" : "chip"}
                onClick={() => toggleLayer(layer.key)}
                title={layer.hint}
              >
                {layer.label}
              </button>
            ))}
          </div>
          <div className="toolbar-group">
            <button
              type="button"
              className={roofVisible ? "chip is-active" : "chip"}
              onClick={() => setRoofVisible(!roofVisible)}
            >
              {roofVisible ? "Roof shown" : "Cutaway roof"}
            </button>
            <button type="button" className="chip" onClick={resetView}>
              Reset view
            </button>
            {runs.length > 1 ? (
              <select
                className="chip-select"
                value={selectedRunId ?? ""}
                onChange={(event) => selectRun(event.target.value)}
                aria-label="Selected run"
              >
                {runs.map((run) => (
                  <option key={run.id} value={run.id}>
                    {run.label} · seed {run.seed}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
        </div>
        <Suspense fallback={<Loading label="Starting 3D renderer" />}>
          <TwinViewport
            twin={twin}
            clock={clockRef}
            aggregation={aggregation}
            layers={layers}
            roofVisible={roofVisible}
            selection={selection}
            onSelect={setSelection}
            focusId={focusId}
            focusToken={focusToken}
            resetToken={resetToken}
          />
        </Suspense>
        {children}
      </div>
      <aside className="scene-side">
        <div className="scene-side-head">
          <span className="eyebrow">Inspector</span>
          <span className="mono">{twin.meta.scenario_id}</span>
        </div>
        {selection?.kind === "facility" ? (
          <FacilityInspector facilityId={selection.id} />
        ) : selection?.kind === "aircraft" ? (
          <AircraftInspector flightId={selection.id} />
        ) : selection?.kind === "group" ? (
          <GroupInspector ids={selection.ids} count={selection.count} />
        ) : (
          <div className="inspector">
            <div className="inspector-head">
              <div>
                <span className="eyebrow">Run</span>
                <h2>{twin.meta.scenario_name}</h2>
              </div>
              <Badge tone="neutral">{twin.meta.duration_minutes / 60}h window</Badge>
            </div>
            <p className="note">
              Select a facility, aircraft or passenger group in the 3D scene. The
              inspector reads the same timestamp as the clock and charts.
            </p>
            <KeyValue
              rows={[
                { label: "Airport", value: `${twin.meta.airport_code} · ${twin.meta.airport_name}` },
                { label: "Seed", value: nf(twin.meta.seed), mono: true },
                { label: "Passengers admitted", value: nf(twin.kpis.admitted) },
                { label: "Agent tracks", value: nf(twin.meta.agent_count) },
                {
                  label: "Facilities",
                  value: Object.entries(twin.meta.facility_counts)
                    .map(([key, value]) => `${value}× ${facilityLabel(key)}`)
                    .join(" · "),
                },
                {
                  label: "Flow fingerprint",
                  value: twin.meta.flow_fingerprint.slice(0, 16),
                  mono: true,
                },
              ]}
            />
            <div className="inspector-block">
              <h3>At this timestamp</h3>
              <KeyValue
                rows={[
                  {
                    label: "In airport",
                    value: nf(seriesAt(twin, "in_airport", minute)),
                  },
                  {
                    label: "Check-in queue",
                    value: nf(seriesAt(twin, "check_in_queue", minute)),
                  },
                  {
                    label: "Security queue",
                    value: nf(seriesAt(twin, "security_queue", minute)),
                  },
                ]}
              />
            </div>
            <p className="note">
              Positions are derived presentation data. The engine records states and
              timestamps, not physical coordinates.
            </p>
          </div>
        )}
        <div className="overlay-settings">
          <h3>Layers</h3>
          {LAYER_LABELS.map((layer) => (
            <Toggle
              key={layer.key}
              checked={layers[layer.key]}
              onChange={() => toggleLayer(layer.key)}
              label={layer.label}
              description={layer.hint}
            />
          ))}
        </div>
      </aside>
    </div>
  );
}
