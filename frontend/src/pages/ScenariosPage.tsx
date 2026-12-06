import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../api";
import { Badge, ErrorState, Loading, Panel, SectionTitle } from "../components/ui";
import { dateTime, facilityLabel, inr, nf } from "../lib/format";
import { useWorkspace } from "../state/Workspace";
import type { Route } from "../lib/router";
import type { ScenarioDetail } from "../types";

interface FormState {
  seed: string;
  demand: string;
  capital: string;
  units: Record<string, string>;
  checkInCv: string;
  securityCv: string;
  label: string;
}

function formFrom(detail: ScenarioDetail): FormState {
  return {
    seed: String(detail.random_seed ?? 1),
    demand: String(detail.demand_intensity ?? 1),
    capital: String(detail.starting_capital_inr ?? 0),
    units: Object.fromEntries(
      Object.entries(detail.facility_units ?? {}).map(([key, value]) => [
        key,
        String(value),
      ]),
    ),
    checkInCv: String(detail.service_variability?.check_in_counter ?? 0.35),
    securityCv: String(detail.service_variability?.security_lane ?? 0.3),
    label: "",
  };
}

export default function ScenariosPage({
  navigate,
}: {
  navigate: (route: Route) => void;
}) {
  const {
    scenarios,
    runs,
    createRun,
    selectRun,
    booting,
    bootError,
  } = useWorkspace();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ScenarioDetail | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const playable = useMemo(
    () => scenarios.filter((row) => row.playable),
    [scenarios],
  );

  useEffect(() => {
    if (!selectedId && playable.length) setSelectedId(playable[0].scenario_id);
  }, [playable, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .scenario(selectedId)
      .then((payload) => {
        if (cancelled) return;
        setDetail(payload);
        setForm(formFrom(payload));
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "Could not load scenario");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const update = (patch: Partial<FormState>) => {
    setForm((current) => (current ? { ...current, ...patch } : current));
  };

  const submit = async () => {
    if (!detail || !form) return;
    setError(null);
    setNotice(null);
    const seed = Number(form.seed);
    const demand = Number(form.demand);
    const capital = Number(form.capital);
    const units = Object.fromEntries(
      Object.entries(form.units).map(([key, value]) => [key, Number(value)]),
    );
    if (!Number.isInteger(seed) || seed < 0) {
      setError("Seed must be a non-negative integer.");
      return;
    }
    if (!Number.isFinite(demand) || demand <= 0 || demand > 10) {
      setError("Demand intensity must be greater than 0 and at most 10.");
      return;
    }
    if (!Number.isFinite(capital) || capital < 0) {
      setError("Starting capital must be zero or greater.");
      return;
    }
    if (Object.values(units).some((value) => !Number.isInteger(value) || value < 1)) {
      setError("Every facility count must be a positive integer.");
      return;
    }
    setBusy(true);
    try {
      const created = await createRun({
        scenario_id: detail.scenario_id,
        seed,
        demand_intensity: demand,
        starting_capital_inr: capital,
        facility_units: units,
        check_in_cv: Number(form.checkInCv),
        security_cv: Number(form.securityCv),
        label: form.label || undefined,
      });
      setNotice(`Completed ${created.id} in ${new Date().toLocaleTimeString()}.`);
      selectRun(created.id);
      navigate("operations");
    } catch (reason: unknown) {
      setError(
        reason instanceof ApiError
          ? reason.message
          : reason instanceof Error
            ? reason.message
            : "The simulation could not be completed.",
      );
    } finally {
      setBusy(false);
    }
  };

  if (booting) return <Loading label="Loading scenario catalogue" />;
  if (bootError && !scenarios.length) {
    return (
      <div className="page">
        <SectionTitle title="Scenarios and runs" />
        <ErrorState message={bootError} onRetry={() => window.location.reload()} />
      </div>
    );
  }

  return (
    <div className="page">
      <SectionTitle
        eyebrow="Experiment design"
        title="Scenarios and simulation runs"
        description="Every control here maps to a validated engine input. Runs are batch-completed before they are added to replay."
      />

      <div className="split-layout">
        <Panel title="Scenario catalogue" subtitle={`${playable.length} replayable scenarios`} dense>
          <div className="scenario-list">
            {playable.map((scenario) => (
              <button
                key={scenario.scenario_id}
                type="button"
                className={`scenario-card ${selectedId === scenario.scenario_id ? "is-active" : ""}`}
                onClick={() => setSelectedId(scenario.scenario_id)}
              >
                <div className="scenario-card-head">
                  <strong>{scenario.name}</strong>
                  <Badge tone="neutral">
                    {(scenario.duration_minutes ?? 0) / 60}h
                  </Badge>
                </div>
                <span className="mono">{scenario.scenario_id}</span>
                <p>{scenario.description}</p>
                <div className="scenario-meta">
                  <span>{scenario.route_count} routes</span>
                  <span>seed {scenario.random_seed}</span>
                  <span>{inr(scenario.starting_capital_inr)} capital</span>
                </div>
              </button>
            ))}
          </div>
        </Panel>

        <div className="stack">
          {loading ? <Loading label="Loading scenario configuration" /> : null}
          {error ? <ErrorState message={error} /> : null}
          {notice ? <div className="success-banner">{notice}</div> : null}
          {detail && form ? (
            <>
              <Panel
                title={detail.name}
                subtitle={detail.description}
                actions={<Badge tone="accent">{detail.scenario_id}</Badge>}
              >
                <div className="config-summary">
                  <div>
                    <span>Window</span>
                    <strong>{(detail.duration_minutes ?? 0) / 60} hours</strong>
                  </div>
                  <div>
                    <span>Simulation start</span>
                    <strong className="mono">{detail.simulation?.start_time.slice(0, 16)}Z</strong>
                  </div>
                  <div>
                    <span>Airport</span>
                    <strong>{detail.airport?.code} · {detail.airport?.name}</strong>
                  </div>
                  <div>
                    <span>Facilities</span>
                    <strong>
                      {Object.entries(detail.facility_units ?? {})
                        .map(([key, value]) => `${value}× ${facilityLabel(key)}`)
                        .join(", ")}
                    </strong>
                  </div>
                </div>
                <p className="note">
                  All scenarios are synthetic. Capacity, costs and demand are
                  modelling assumptions, not observations from a real airport.
                </p>
              </Panel>

              <Panel title="Run configuration" subtitle="Only parameters with a real engine effect are shown">
                <div className="form-grid">
                  <label className="field">
                    <span>Random seed</span>
                    <input
                      type="number"
                      min={0}
                      value={form.seed}
                      onChange={(event) => update({ seed: event.target.value })}
                    />
                    <small>Controls demand and service-time realisations.</small>
                  </label>
                  <label className="field">
                    <span>Demand intensity</span>
                    <input
                      type="number"
                      min={0.1}
                      max={10}
                      step={0.1}
                      value={form.demand}
                      onChange={(event) => update({ demand: event.target.value })}
                    />
                    <small>Scales the generated passenger demand.</small>
                  </label>
                  <label className="field">
                    <span>Starting capital (INR)</span>
                    <input
                      type="number"
                      min={0}
                      step={100000}
                      value={form.capital}
                      onChange={(event) => update({ capital: event.target.value })}
                    />
                    <small>Does not buy capacity by itself; it is the budget context.</small>
                  </label>
                  <label className="field">
                    <span>Run label</span>
                    <input
                      value={form.label}
                      maxLength={80}
                      placeholder="Optional"
                      onChange={(event) => update({ label: event.target.value })}
                    />
                    <small>Shown in the run selector and results.</small>
                  </label>
                  <label className="field">
                    <span>Check-in service CV</span>
                    <input
                      type="number"
                      min={0}
                      max={5}
                      step={0.01}
                      value={form.checkInCv}
                      onChange={(event) => update({ checkInCv: event.target.value })}
                    />
                    <small>Lognormal coefficient of variation.</small>
                  </label>
                  <label className="field">
                    <span>Security service CV</span>
                    <input
                      type="number"
                      min={0}
                      max={5}
                      step={0.01}
                      value={form.securityCv}
                      onChange={(event) => update({ securityCv: event.target.value })}
                    />
                    <small>Lognormal coefficient of variation.</small>
                  </label>
                </div>

                <div className="facility-grid">
                  {Object.entries(detail.facility_units ?? {}).map(([key, value]) => (
                    <label key={key} className="field">
                      <span>{facilityLabel(key)}</span>
                      <input
                        type="number"
                        min={1}
                        value={form.units[key] ?? String(value)}
                        onChange={(event) =>
                          update({
                            units: { ...form.units, [key]: event.target.value },
                          })
                        }
                      />
                      <small>
                        Max {detail.facility_catalog.facility_types[key as keyof typeof detail.facility_catalog.facility_types]?.max_units ?? "—"} units.{" "}
                        {nf(
                          detail.facility_catalog.facility_types[
                            key as keyof typeof detail.facility_catalog.facility_types
                          ]?.capacity_per_unit,
                        )}{" "}
                        pax/h each.
                      </small>
                    </label>
                  ))}
                </div>

                <div className="form-actions">
                  <button
                    type="button"
                    className="button primary"
                    onClick={submit}
                    disabled={busy}
                  >
                    {busy ? "Running simulation…" : "Run this scenario"}
                  </button>
                  <span className="note">
                    The engine runs the full window before returning; there is no
                    partial result.
                  </span>
                </div>
              </Panel>
            </>
          ) : null}
        </div>
      </div>

      <Panel
        title="Completed runs"
        subtitle="Persisted on the server and available for replay and export"
        dense
      >
        {runs.length ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Scenario</th>
                  <th>Seed</th>
                  <th>Demand</th>
                  <th className="num">Admitted</th>
                  <th className="num">Boarded</th>
                  <th>Created</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td className="mono">{run.label}</td>
                    <td>{run.scenario_name}</td>
                    <td className="mono">{run.seed}</td>
                    <td className="mono">{run.config.demand_intensity.toFixed(1)}×</td>
                    <td className="num">{nf(run.kpis.admitted)}</td>
                    <td className="num">{nf(run.kpis.boarded)}</td>
                    <td>{dateTime(run.created_at)}</td>
                    <td className="right">
                      <button
                        type="button"
                        className="button ghost small"
                        onClick={() => {
                          selectRun(run.id);
                          navigate("operations");
                        }}
                      >
                        Replay
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="note">No runs yet.</p>
        )}
      </Panel>
    </div>
  );
}
