import type { ScenarioListItem } from "./types";

const FACILITY_LABELS: Record<string, string> = {
  check_in_counter: "check-in counters",
  security_lane: "security lanes",
  gate: "gates",
  waiting_area: "waiting areas",
};

function departureTime(iso: string): string {
  // Scenario times are written as local scenario clock values in the fixture.
  return iso.slice(11, 16);
}

interface Props {
  scenarios: ScenarioListItem[];
  error: string | null;
  busy: boolean;
  onLaunch: () => void;
}

export function IdealScenario({ scenarios, error, busy, onLaunch }: Props) {
  const scenario = scenarios.find((row) => row.id === "ideal_morning");
  const flights = scenario?.flights ?? [];
  const facilities = scenario?.initial_facilities ?? [];
  const capital = scenario?.starting_capital_inr;

  return (
    <div className="ideal-page">
      <header className="ideal-hero">
        <p className="ideal-kicker">Ganges International Airport · 05:30 · Terminal 2</p>
        <h1>The First Wave</h1>
        <p className="ideal-lede">
          The terminal lights are on, the first buses are pulling up outside, and eight Ganges
          Airways departures are waiting on the morning board. Three check-in counters and a
          single security lane are open. In seventy minutes the first aircraft leaves. You are
          the operations manager on shift.
        </p>
        <div className="ideal-hero-meta">
          <span>Fictional scenario</span>
          <span>8-hour operating window</span>
          <span>{flights.length} departures</span>
        </div>
      </header>

      <div className="ideal-grid">
        <section className="panel ideal-brief">
          <h2>Who is arriving</h2>
          <p>
            The first wave is a mix of early business travellers with cabin bags, families
            starting holidays with checked luggage, and connecting passengers who have already
            cleared one airport today. They are heading to Bengaluru, Amritsar, Nagpur,
            Tirupati, London, Paris, Frankfurt and Barcelona.
          </p>
          <p>
            Check-in closes forty minutes before departure. Security is shared by every
            passenger. After security, everyone waits in the same seating area until their gate
            is called. If that area fills, security has to hold passengers back.
          </p>
          <h2>What you can do</h2>
          <ul className="ideal-list">
            <li>Build check-in counters, security lanes, gates or waiting-area space.</li>
            <li>Upgrade existing counters and lanes when that is cheaper than building.</li>
            <li>Start the morning, watch the queues, pause or advance the clock, and reset to try a different plan.</li>
            <li>Keep an eye on the bottleneck panel: it names the constraint the simulation actually measured.</li>
          </ul>
        </section>

        <aside className="panel ideal-facts">
          <h2>Shift handover</h2>
          <dl>
            <div>
              <dt>Role</dt>
              <dd>Airport operations manager</dd>
            </div>
            <div>
              <dt>Window</dt>
              <dd>05:30 to 13:30</dd>
            </div>
            <div>
              <dt>Capital</dt>
              <dd>
                {capital === undefined || capital === null
                  ? "—"
                  : `₹${Math.round(capital).toLocaleString("en-IN")}`}
              </dd>
            </div>
            <div>
              <dt>Departures</dt>
              <dd>{flights.length} Ganges Airways flights</dd>
            </div>
          </dl>
          <h2>Terminal at handover</h2>
          <ul className="ideal-inventory">
            {facilities.map((row) => (
              <li key={row.facility_type}>
                <span>{FACILITY_LABELS[row.facility_type] ?? row.facility_type}</span>
                <strong>{row.units}</strong>
              </li>
            ))}
          </ul>
        </aside>
      </div>

      <section className="panel">
        <h2>Morning departure board</h2>
        <p className="muted small">
          The board below is read from the committed scenario that the simulation will load.
          Times are scenario local time.
        </p>
        <div className="ideal-table-wrap">
          <table className="ideal-table">
            <thead>
              <tr>
                <th>Departure</th>
                <th>Flight</th>
                <th>Destination</th>
                <th>Seats</th>
                <th>Boarding</th>
              </tr>
            </thead>
            <tbody>
              {flights.map((flight) => {
                const departure = departureTime(flight.scheduled_departure);
                const [hours, minutes] = departure.split(":").map(Number);
                const boardingMinutes = hours * 60 + minutes - 40;
                const boarding = `${String(Math.floor(boardingMinutes / 60)).padStart(2, "0")}:${String(
                  boardingMinutes % 60,
                ).padStart(2, "0")}`;
                return (
                  <tr key={flight.flight_id}>
                    <td>{departure}</td>
                    <td>{flight.flight_id}</td>
                    <td>{flight.destination}</td>
                    <td>{flight.seat_capacity}</td>
                    <td>{boarding}</td>
                  </tr>
                );
              })}
              {flights.length === 0 && (
                <tr>
                  <td colSpan={5}>Departure board unavailable.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="ideal-beats">
        <article className="panel">
          <span className="ideal-beat-time">05:30</span>
          <h3>Handover</h3>
          <p>Counters open. The first passengers reach security with plenty of time.</p>
        </article>
        <article className="panel">
          <span className="ideal-beat-time">06:10</span>
          <h3>The wave builds</h3>
          <p>Four short-haul flights share the same check-in window. Queues lengthen fastest here.</p>
        </article>
        <article className="panel">
          <span className="ideal-beat-time">07:10</span>
          <h3>Long-haul push</h3>
          <p>London, Paris and Frankfurt passengers arrive with bags and tighter connections.</p>
        </article>
        <article className="panel">
          <span className="ideal-beat-time">08:25</span>
          <h3>Last departure</h3>
          <p>The board clears. Whatever is still queueing will miss its flight.</p>
        </article>
      </section>

      <section className="panel ideal-objectives">
        <h2>Your objectives</h2>
        <ol>
          <li>Get the first wave through check-in and security before boarding closes.</li>
          <li>Board at least 280 passengers across the eight departures.</li>
          <li>Keep mean recorded waiting time under 5 minutes.</li>
          <li>Stay within the capital budget, and do not build capacity you cannot justify.</li>
        </ol>
        <p className="muted small">
          These are player goals, not scripted win conditions. The game reports the measured
          waiting times, boardings and costs after the run so you can judge the shift yourself.
        </p>
        <p className="ideal-note">
          Story beats are narrative flavour. The simulation itself is driven by the committed
          demand model and flight schedule; no scripted event changes the result.
        </p>
      </section>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
        </div>
      )}

      <div className="ideal-launch-row">
        <button type="button" className="primary ideal-launch" disabled={busy} onClick={onLaunch}>
          {busy ? "Opening the terminal…" : "Take the operations desk"}
        </button>
        <p className="muted small">
          Starts the real simulation with this scenario. You can reset and rebuild at any time.
        </p>
      </div>

      <footer className="ideal-footer">
        Ganges International Airport and Ganges Airways are fictional. Every capacity, cost and
        passenger figure in this scenario is a synthetic modelling assumption.
      </footer>
    </div>
  );
}
