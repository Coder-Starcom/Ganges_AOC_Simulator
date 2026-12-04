import { useCallback, useEffect, useMemo, useState } from "react";
import {
  construct,
  createGame,
  getSnapshot,
  listScenarios,
  previewConstruct,
  simulate,
  upgrade,
  websocketUrl,
} from "./api";
import { AirportScene } from "./AirportScene";
import { IdealScenario } from "./IdealScenario";
import type {
  ColumnValue,
  FacilityRow,
  GameSnapshot,
  PreviewResult,
  ScenarioListItem,
} from "./types";
import type { GameStatus } from "./types";

function money(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

function minutes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(2)} min`;
}

function pct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

function statusLabel(status: GameStatus): string {
  switch (status) {
    case "ready":
      return "Ready to run";
    case "running":
      return "Running";
    case "paused":
      return "Paused";
    case "completed":
      return "Window complete";
  }
}

const IS_IDEAL_ROUTE = window.location.pathname.replace(/\/+$/, "") === "/ideal";

type Connection = "connecting" | "live" | "polling";

interface Selection {
  facilityType: string;
  facilityId: string | null;
}

export default function App() {
  const [scenarios, setScenarios] = useState<ScenarioListItem[]>([]);
  const [snapshot, setSnapshot] = useState<GameSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [connection, setConnection] = useState<Connection>("connecting");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [buildType, setBuildType] = useState("check_in_counter");
  const [units, setUnits] = useState(1);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [showBriefing, setShowBriefing] = useState(IS_IDEAL_ROUTE);

  const gameId = snapshot?.game_id ?? null;
  const currency = snapshot?.economy.currency ?? "INR";

  useEffect(() => {
    listScenarios()
      .then(setScenarios)
      .catch((err: Error) => setError(err.message));
    if (!IS_IDEAL_ROUTE) {
      void startGame("flight_normal");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function startGame(scenarioId: string): Promise<boolean> {
    setBusy(true);
    setError(null);
    setSelection(null);
    setPreview(null);
    try {
      const game = await createGame(scenarioId);
      setSnapshot(game);
      setBuildType("check_in_counter");
      setUnits(1);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function startIdeal() {
    const started = await startGame("ideal_morning");
    if (started) setShowBriefing(false);
  }

  useEffect(() => {
    if (!gameId) return;
    let stopped = false;
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let poll: number | undefined;

    const connect = () => {
      if (stopped) return;
      setConnection("connecting");
      try {
        socket = new WebSocket(websocketUrl(gameId));
      } catch {
        setConnection("polling");
        return;
      }
      socket.onopen = () => setConnection("live");
      socket.onmessage = (event) => {
        try {
          setSnapshot(JSON.parse(event.data) as GameSnapshot);
        } catch {
          setError("Received an invalid update from the server.");
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (stopped) return;
        setConnection("polling");
        retry = window.setTimeout(connect, 2000);
      };
    };
    connect();
    poll = window.setInterval(() => {
      getSnapshot(gameId)
        .then((next) => {
          if (!stopped) setSnapshot(next);
        })
        .catch(() => {
          if (!stopped) setConnection("polling");
        });
    }, 5000);

    return () => {
      stopped = true;
      window.clearInterval(poll);
      window.clearTimeout(retry);
      socket?.close();
    };
  }, [gameId]);

  useEffect(() => {
    if (!gameId) return;
    let cancelled = false;
    previewConstruct(gameId, buildType, units)
      .then((result) => {
        if (!cancelled) setPreview(result);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [gameId, buildType, units, snapshot?.economy.capital_spent, snapshot?.status]);

  const run = useCallback(
    async (action: () => Promise<GameSnapshot>) => {
      setBusy(true);
      setError(null);
      try {
        setSnapshot(await action());
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  const onSelect = useCallback((facilityType: string, facilityId: string | null) => {
    setSelection({ facilityType, facilityId });
  }, []);

  const selectedRow: FacilityRow | null = useMemo(() => {
    if (!snapshot || !selection) return null;
    return (
      snapshot.facilities.find((row) => row.facility_type === selection.facilityType) ??
      null
    );
  }, [snapshot, selection]);

  const selectedFacilityId = useMemo(() => {
    if (!selection) return null;
    if (selection.facilityId) return selection.facilityId;
    return selectedRow?.facility_ids[0] ?? null;
  }, [selection, selectedRow]);

  const buildCatalog = useMemo(
    () => snapshot?.catalog.find((row) => row.facility_type === buildType) ?? null,
    [snapshot, buildType],
  );

  function build() {
    if (!gameId || !preview?.valid) return;
    run(async () => {
      const next = await construct(gameId, buildType, units);
      setPreview(null);
      return next;
    });
  }

  function upgradeSelected() {
    if (!gameId || !selectedFacilityId) return;
    run(() => upgrade(gameId, selectedFacilityId));
  }

  function control(action: "start" | "pause" | "resume" | "advance" | "reset", minutesToAdvance = 30) {
    if (!gameId) return;
    run(() => simulate(gameId, action, minutesToAdvance));
  }

  const flow = snapshot?.metrics?.flow;
  const flights = snapshot?.metrics?.flights;
  const area = flow?.waiting_area;
  const outcomes = flights?.outcomes ?? {};
  const waitingForBoard =
    (snapshot?.playback.post_security ?? 0) - (snapshot?.playback.boarded ?? 0);

  if (showBriefing) {
    return (
      <IdealScenario
        scenarios={scenarios}
        error={error}
        busy={busy}
        onLaunch={() => {
          void startIdeal();
        }}
      />
    );
  }

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>Ganges Airport</h1>
          <p>Build · Operate · Observe · Invest · Improve</p>
        </div>
        <div className="topbar-controls">
          {IS_IDEAL_ROUTE && (
            <button type="button" className="ghost" onClick={() => setShowBriefing(true)}>
              Mission brief
            </button>
          )}
          <label>
            Scenario
            <select
              value={snapshot?.scenario.id ?? "flight_normal"}
              disabled={busy}
              onChange={(event) => startGame(event.target.value)}
            >
              {scenarios.length === 0 && <option value="flight_normal">flight_normal</option>}
              {scenarios.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </select>
          </label>
          <div className="budget">
            <span>Available budget</span>
            <strong>{money(snapshot?.economy.available_budget)}</strong>
            <small>{currency}</small>
          </div>
          <span className={`connection ${connection}`} title="Live snapshot source">
            {connection === "live" ? "Live" : connection === "connecting" ? "Connecting" : "Polling"}
          </span>
        </div>
      </header>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} aria-label="Dismiss error">
            ×
          </button>
        </div>
      )}

      <main className="layout">
        <aside className="panel left">
          <h2>Build facilities</h2>
          <label className="field">
            Facility type
            <select value={buildType} onChange={(event) => setBuildType(event.target.value)}>
              {(snapshot?.catalog ?? []).map((row) => (
                <option key={row.facility_type} value={row.facility_type}>
                  {row.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Units
            <input
              type="number"
              min={1}
              max={20}
              value={units}
              onChange={(event) =>
                setUnits(Math.max(1, Math.min(20, Number(event.target.value) || 1)))
              }
            />
          </label>

          {buildCatalog && (
            <p className="muted small">
              {buildCatalog.description} Adds {buildCatalog.capacity_per_unit}{" "}
              {buildCatalog.capacity_unit} per unit. Max {buildCatalog.max_units} units.
            </p>
          )}

          <div className="preview-card">
            <div>
              <span>Capital cost</span>
              <strong>{money(preview?.capex)}</strong>
            </div>
            <div>
              <span>Budget after</span>
              <strong className={preview?.valid ? "" : "negative"}>
                {money(preview?.available_budget_after)}
              </strong>
            </div>
            {preview?.operating_cost_per_hour_after !== undefined && (
              <div>
                <span>Operating cost</span>
                <strong>{money(preview.operating_cost_per_hour_after)} / h</strong>
              </div>
            )}
            {preview && !preview.valid && <p className="negative small">{preview.error}</p>}
          </div>
          <button
            type="button"
            className="primary"
            disabled={busy || !preview?.valid}
            onClick={build}
          >
            {busy ? "Working…" : `Build ${units} × ${buildCatalog?.display_name ?? ""}`}
          </button>

          <h2>Inspector</h2>
          {!selection || !selectedRow ? (
            <p className="muted small">
              Select a facility on the map or build one. Every map unit is clickable; this
              inspector is the keyboard-friendly fallback.
            </p>
          ) : (
            <div className="inspector">
              <div className="inspector-title">
                <strong>{selectedRow.display_name}</strong>
                <span>{selectedRow.units} units</span>
              </div>
              <dl>
                <div>
                  <dt>Capacity</dt>
                  <dd>
                    {selectedRow.capacity} {selectedRow.capacity_unit}
                  </dd>
                </div>
                <div>
                  <dt>Operating cost</dt>
                  <dd>{money(selectedRow.operating_cost_per_hour)} / h</dd>
                </div>
                <div>
                  <dt>Utilisation</dt>
                  <dd>
                    {pct(
                      selectedRow.facility_type === "check_in_counter" ||
                        selectedRow.facility_type === "security_lane"
                        ? flow?.facilities[selectedRow.facility_type]?.utilisation
                        : null,
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Selected unit</dt>
                  <dd className="mono">{selectedFacilityId ?? "—"}</dd>
                </div>
              </dl>
              {selectedRow.upgrade_supported ? (
                <button
                  type="button"
                  disabled={busy || !selectedFacilityId}
                  onClick={upgradeSelected}
                >
                  Upgrade for {money(selectedRow.upgrade_cost)}
                </button>
              ) : (
                <p className="muted small">This facility does not support upgrades.</p>
              )}
            </div>
          )}

          <h2>Capacity table</h2>
          <table className="compact">
            <thead>
              <tr>
                <th>Facility</th>
                <th>Units</th>
                <th>Capacity</th>
                <th>Busy</th>
              </tr>
            </thead>
            <tbody>
              {(snapshot?.facilities ?? []).map((row) => (
                <tr key={row.facility_type}>
                  <td>{row.display_name}</td>
                  <td>{row.units}</td>
                  <td>
                    {row.capacity} {row.capacity_unit}
                  </td>
                  <td>
                    {pct(
                      row.facility_type === "check_in_counter" || row.facility_type === "security_lane"
                        ? flow?.facilities[row.facility_type]?.utilisation
                        : null,
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </aside>

        <section className="center">
          <div className="scene-wrap">
            {snapshot ? (
              <AirportScene
                snapshot={snapshot}
                selectedFacilityId={selectedFacilityId}
                selectedType={selection?.facilityType ?? null}
                onSelect={onSelect}
              />
            ) : (
              <div className="scene placeholder">{busy ? "Starting scenario…" : "No game loaded"}</div>
            )}
          </div>

          <div className="controls">
            <div className="clock">
              <strong>{snapshot ? statusLabel(snapshot.status) : "Loading"}</strong>
              <span>
                {snapshot ? `${snapshot.clock_minutes} / ${snapshot.scenario.duration_hours * 60} min` : "—"}
              </span>
            </div>
            <button
              type="button"
              className="primary"
              disabled={busy || !snapshot || snapshot.status === "running" || snapshot.status === "paused"}
              onClick={() => control("start")}
            >
              {snapshot?.status === "completed" ? "Replay window" : "Start simulation"}
            </button>
            <button
              type="button"
              disabled={busy || snapshot?.status !== "running"}
              onClick={() => control("pause")}
            >
              Pause
            </button>
            <button
              type="button"
              disabled={busy || snapshot?.status !== "paused"}
              onClick={() => control("resume")}
            >
              Resume
            </button>
            <button
              type="button"
              disabled={busy || snapshot?.status !== "running"}
              onClick={() => control("advance", 30)}
            >
              Advance +30m
            </button>
            <button
              type="button"
              disabled={busy || snapshot?.status !== "running"}
              onClick={() => control("advance", 60)}
            >
              +60m
            </button>
            <button type="button" className="ghost" disabled={busy || !snapshot} onClick={() => control("reset")}>
              Reset
            </button>
          </div>
          {snapshot && (
            <p className="muted small scene-note">
              Simulation clock runs from {new Date(snapshot.scenario.start_time).toLocaleString()} for{" "}
              {snapshot.scenario.duration_hours} hours. The map shows counts recorded by the backend
              up to the current clock; it never invents passenger movement.
            </p>
          )}
        </section>

        <aside className="panel right">
          <h2>Bottleneck</h2>
          {snapshot?.bottleneck ? (
            <div className={`bottleneck ${snapshot.bottleneck.area}`}>
              <strong>{snapshot.bottleneck.area.replaceAll("_", " ")}</strong>
              <p>{snapshot.bottleneck.reason}</p>
              <small>metric: {snapshot.bottleneck.metric ?? "none"}</small>
            </div>
          ) : (
            <p className="muted small">Run the simulation to measure the bottleneck.</p>
          )}

          <h2>Passenger flow</h2>
          <div className="metric-grid">
            <Metric label="Admitted" value={flow?.passengers.admitted_to_processing ?? "—"} />
            <Metric label="Post-security" value={flow?.passengers.reached_post_security_area ?? "—"} />
            <Metric label="Unresolved" value={flow?.passengers.unresolved_at_horizon ?? "—"} />
            <Metric label="Waiting now" value={waitingForBoard} />
            <Metric label="Check-in mean" value={minutes(flow?.waiting_times_minutes.check_in.mean)} />
            <Metric label="Check-in p95" value={minutes(flow?.waiting_times_minutes.check_in.p95)} />
            <Metric label="Security mean" value={minutes(flow?.waiting_times_minutes.security.mean)} />
            <Metric label="Security p95" value={minutes(flow?.waiting_times_minutes.security.p95)} />
            <Metric label="Area occupancy" value={area ? `${area.occupancy_at_horizon} / ${area.capacity}` : "—"} />
            <Metric label="Blocking events" value={area?.blocking_events ?? "—"} />
          </div>

          <h2>Flights &amp; boarding</h2>
          <div className="metric-grid">
            <Metric label="Scheduled" value={flights?.scheduled_flights ?? "—"} />
            <Metric label="Gated" value={flights?.gates.allocated_flights ?? "—"} />
            <Metric label="No gate" value={outcomes.no_gate ?? "—"} />
            <Metric label="No seat" value={outcomes.no_seat ?? "—"} />
            <Metric label="Late" value={outcomes.late_boarding ?? "—"} />
            <Metric label="No flight" value={outcomes.no_scheduled_flight ?? "—"} />
            <Metric label="Boarded" value={flights?.boarded ?? "—"} />
            <Metric label="Load factor" value={pct(flights?.load_factor)} />
          </div>
          {flights && (
            <table className="compact flights">
              <thead>
                <tr>
                  <th>Flight</th>
                  <th>Gate</th>
                  <th>Board</th>
                  <th>Seats</th>
                </tr>
              </thead>
              <tbody>
                {flights.flight_rows.slice(0, 8).map((flight) => (
                  <tr key={flight.flight_id}>
                    <td>
                      {flight.flight_id} <span className="muted">{flight.destination}</span>
                    </td>
                    <td>{flight.gate_id ?? "—"}</td>
                    <td>{flight.boarded}</td>
                    <td>{flight.seat_capacity}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <h2>Compared with start</h2>
          <table className="compact">
            <thead>
              <tr>
                <th>Facility</th>
                <th>Start</th>
                <th>Now</th>
              </tr>
            </thead>
            <tbody>
              {(snapshot?.baseline.facilities ?? []).map((row) => {
                const now = snapshot?.facilities.find((item) => item.facility_type === row.facility_type);
                const current = now?.capacity ?? 0;
                return (
                  <tr key={row.facility_type}>
                    <td>{row.display_name}</td>
                    <td>{row.capacity}</td>
                    <td className={current !== row.capacity ? "improved" : ""}>{current}</td>
                  </tr>
                );
              })}
              <tr>
                <td>Operating cost</td>
                <td>{money(snapshot?.baseline.facilities.reduce((sum, row) => sum + row.operating_cost_per_hour, 0))}/h</td>
                <td>{money(snapshot?.facilities.reduce((sum, row) => sum + row.operating_cost_per_hour, 0))}/h</td>
              </tr>
            </tbody>
          </table>
          {snapshot?.baseline.economy && (
            <p className="muted small">
              Capital at start {money(snapshot.baseline.economy.starting_capital)}, spent{" "}
              {money(snapshot.economy.capital_spent)}.
            </p>
          )}
        </aside>
      </main>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: ColumnValue }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
