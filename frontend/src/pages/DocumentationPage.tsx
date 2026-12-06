import { Badge, KeyValue, Panel, SectionTitle } from "../components/ui";

const ENDPOINTS = [
  ["GET", "/api/research/scenarios", "Validated scenario catalogue with supported overrides"],
  ["GET", "/api/research/scenarios/{id}", "Scenario configuration and facility catalogue"],
  ["GET", "/api/research/catalog", "Facility catalogue used by the optimiser"],
  ["GET", "/api/research/runs", "Persisted completed runs"],
  ["POST", "/api/research/runs", "Run a scenario through the engine and persist a replayable twin"],
  ["GET", "/api/research/runs/{id}", "Stored run summary and KPIs"],
  ["GET", "/api/research/runs/{id}/twin", "Timestamped layout, agents, aircraft, series and events"],
  ["GET", "/api/research/runs/{id}/export?format=csv|json", "Export the stored series or run payload"],
  ["GET", "/api/research/experiments", "Committed experiment artefacts and status"],
  ["GET", "/api/research/experiments/{id}", "Aggregated experiment result and policy comparison"],
  ["GET", "/api/research/optimisations", "Persisted optimisation jobs"],
  ["POST", "/api/research/optimisations", "Submit a background optimisation job"],
  ["GET", "/api/research/optimisations/{id}", "Job status and real result when complete"],
  ["POST", "/api/research/optimisations/{id}/materialise", "Run the recommended plan as a new persisted run"],
];

export default function DocumentationPage() {
  return (
    <div className="page">
      <SectionTitle
        eyebrow="Reference"
        title="Research documentation"
        description="What this platform measures, how the digital twin is derived, and what it deliberately does not claim."
      />

      <div className="doc-intro">
        <div>
          <Badge tone="accent">Research prototype</Badge>
          <p>
            Ganges AOC couples a discrete-event airport operations model with a
            schematic 3D presentation layer and a research workstation. The engine is
            the source of truth for passenger states, facility occupancy, gate
            allocation and metrics. The scene is a derived view of a completed run.
          </p>
        </div>
        <div>
          <Badge tone="warn">Synthetic data</Badge>
          <p>
            Demand, service times, capacities, construction costs, operating costs and
            the optimisation objective weights are modelling assumptions. None are
            observations from a real airport, and none are presented as regulatory or
            financial guidance.
          </p>
        </div>
      </div>

      <div className="analysis-grid">
        <Panel title="Passenger flow model" subtitle="What the engine actually records">
          <ol className="doc-list">
            <li>
              <strong>Demand generation.</strong> Passengers are generated from route
              base rates, time-of-day and lead-time profiles, then given a scheduled
              flight where one exists.
            </li>
            <li>
              <strong>Arrival and check-in.</strong> Each passenger arrives, joins the
              shared check-in FIFO queue if required, waits for an available counter, and
              is served with a lognormal service time.
            </li>
            <li>
              <strong>Security.</strong> The passenger joins the shared security queue,
              waits for a lane, and is served. Service times are stochastic.
            </li>
            <li>
              <strong>Post-security capacity.</strong> The finite waiting area can fill.
              Passengers who cannot enter are recorded as blocked upstream until space is
              released by boarding.
            </li>
            <li>
              <strong>Boarding.</strong> Passengers are matched to flights and gates. The
              boarding model classifies each passenger as boarded, late, no seat, no gate,
              no scheduled flight, or not processed.
            </li>
          </ol>
          <p className="note">
            The engine does not record coordinates or continuous trajectories. It records
            state transitions and timestamps.
          </p>
        </Panel>

        <Panel title="Flight and gate operations" subtitle="Schedule-level, not aircraft-level">
          <ul className="doc-list">
            <li>Gate allocation is greedy over the operational gate inventory.</li>
            <li>Gate occupancy starts 50 minutes before departure and ends 20 minutes after.</li>
            <li>Boarding opens 40 minutes before departure and closes 10 minutes before.</li>
            <li>Flights without a gate are not operated; the count is reported.</li>
            <li>Seat capacity is fixed per flight; load factor is boarded / seats offered.</li>
          </ul>
          <p className="note">
            Taxi, runway sequencing, turnaround, aircraft rotations and pushback are not
            modelled. No aircraft movement is animated beyond appearing at an allocated
            stand and being removed at the scheduled departure.
          </p>
        </Panel>
      </div>

      <Panel title="Metric definitions" subtitle="Every dashboard figure maps to one of these">
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Definition</th>
                <th>Unit</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>In airport</td>
                <td>Cumulative arrivals minus cumulative boardings at the replay minute.</td>
                <td>passengers</td>
              </tr>
              <tr>
                <td>Queue length</td>
                <td>Passengers who joined the facility-type queue minus those whose service has started.</td>
                <td>passengers</td>
              </tr>
              <tr>
                <td>Utilisation</td>
                <td>Recorded service-interval overlap divided by (operational channels × window).</td>
                <td>percent</td>
              </tr>
              <tr>
                <td>Mean wait</td>
                <td>Mean recorded wait before service at check-in and security; pooled values weight by passengers served.</td>
                <td>minutes</td>
              </tr>
              <tr>
                <td>Wait p95</td>
                <td>Maximum of the per-stage p95 values, not a pooled-distribution p95.</td>
                <td>minutes</td>
              </tr>
              <tr>
                <td>Gate utilisation</td>
                <td>Allocated gate-occupancy minutes divided by available gate-minutes.</td>
                <td>percent</td>
              </tr>
              <tr>
                <td>Flight delay</td>
                <td>Not computed. The schedule has no actual-departure record.</td>
                <td>—</td>
              </tr>
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="analysis-grid">
        <Panel title="Digital twin honesty" subtitle="Presentation data versus recorded facts">
          <div className="doc-callout">
            <strong>Recorded by the engine</strong>
            <p>
              Passenger state, facility assignment, queue entry, service start and finish,
              waiting-area entry, blocking duration, boarding time, gate allocation and
              flight schedule.
            </p>
          </div>
          <div className="doc-callout">
            <strong>Derived for presentation</strong>
            <p>
              Coordinates, queue slot positions, seat positions and walk paths. Queue
              slots use the passenger's real FIFO rank; service positions use the assigned
              channel; boarding walks end at the allocated gate door. A connector walk may
              begin up to about one minute before the recorded transition, but a passenger
              never arrives at a facility before the engine event.
            </p>
          </div>
          <div className="doc-callout">
            <strong>Visual aggregation</strong>
            <p>
              One rendered agent may represent 2, 5 or 10 passengers. Grouping is
              client-side, spatial and phase-aware; group counts are the exact sum of real
              passengers. Metrics and tracks never use the aggregated count.
            </p>
          </div>
          <p className="note">
            There is no runway, taxiway, baggage handling or immigration geometry because
            those systems are not in the simulation. Adding them would imply capabilities
            the model does not have.
          </p>
        </Panel>

        <Panel title="Live time and replay" subtitle="A deliberate product decision">
          <p>
            The engine is a batch simulator: a run completes before any result is
            available. The dashboard therefore replays completed runs and labels them
            <strong> Historical replay</strong>. It does not claim to be a live operations
            feed.
          </p>
          <ul className="doc-list">
            <li>Replay can be paused, scrubbed and sped up; historical analysis requires it.</li>
            <li>There is no live pause control because there is no live streaming run.</li>
            <li>The 3D scene, inspector, KPIs and charts read the same replay timestamp.</li>
            <li>Scrubbing never mutates the stored run or its metrics.</li>
          </ul>
        </Panel>
      </div>

      <div className="analysis-grid">
        <Panel title="Experiments" subtitle="Committed artefacts, reproducible seeds">
          <p>
            Experiment configurations live in <code>data/experiments/</code>. The existing
            runner writes derived summaries under{" "}
            <code>research/experiments/results/</code>. The dashboard reads those files and
            shows cell means, 95% confidence intervals for paired differences, recorded run
            counts, failures and environment metadata.
          </p>
          <p className="note">
            A confidence interval excluding zero is evidence about the recorded seeds, not
            a universal claim about airport operations.
          </p>
        </Panel>

        <Panel title="Optimisation" subtitle="Heuristic search over engine evaluations">
          <p>
            The solver performs beam search over construction and upgrade actions. Every
            candidate is realised through the engine and evaluated by the real flow and
            boarding runners. No analytical waiting-time surrogate is used.
          </p>
          <KeyValue
            rows={[
              { label: "Search", value: "Beam search over validated actions" },
              { label: "Objective", value: "Wait + operating + capital charge + penalties" },
              { label: "Budget", value: "Hard constraint", mono: true },
              { label: "Global optimality", value: "Not claimed" },
              { label: "Recommendation", value: "Not applied to existing runs" },
            ]}
          />
        </Panel>
      </div>

      <Panel title="Run locally" subtitle="From the repository root">
        <pre className="code-block">{`# Backend (port 8000)
.venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000

# Frontend dev server (port 5173, proxies /api)
cd frontend
npm install
npm run dev

# Production build served by FastAPI
cd frontend && npm run build`}</pre>
        <p className="note">
          The API schema is available at <code>/docs</code> when the backend is running.
          Completed runs and twin payloads are stored under{" "}
          <code>data/processed/research_runs/</code>, which is gitignored.
        </p>
      </Panel>

      <Panel title="API surface" subtitle="Additive research routes; legacy game routes remain available" dense>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Method</th>
                <th>Path</th>
                <th>Purpose</th>
              </tr>
            </thead>
            <tbody>
              {ENDPOINTS.map(([method, path, purpose]) => (
                <tr key={path}>
                  <td className="mono">{method}</td>
                  <td className="mono">{path}</td>
                  <td>{purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Known limitations" subtitle="Stated rather than hidden">
        <ul className="doc-list muted-list">
          <li>Synthetic demand, service distributions, capacities and costs.</li>
          <li>No aircraft delay record, so no delay KPI or delay visualisation.</li>
          <li>No runway, taxiway, baggage, immigration, staff or disruption model.</li>
          <li>Gate allocation is greedy; a conflict is prevented by construction, not optimised.</li>
          <li>Schematic spatial layout; not a surveyed or CAD plan of any airport.</li>
          <li>Waiting-area seat placement is illustrative; only occupancy is modelled.</li>
          <li>Optimisation is heuristic and reports no intermediate progress.</li>
          <li>No authentication or multi-user collaboration in this prototype.</li>
        </ul>
      </Panel>
    </div>
  );
}
