# `/ideal` — "The First Wave"

`/ideal` is a story-driven entry point into the existing airport simulation. It is not a
separate engine, a research dashboard, or a new game mode with different rules.

## The scenario

It is 05:30 at Ganges International Airport. The first Ganges Airways departures of the day
are being prepared while the morning passenger wave builds. Three check-in counters, one
security lane, five gates and two waiting areas are open. The player is the operations
manager on shift for the next eight hours.

The fictional morning board:

| Departure | Flight | Destination | Seats | Boarding opens |
|---|---|---|---|---|
| 06:40 | GA101 | BLR | 200 | 06:00 |
| 06:55 | GA102 | ATQ | 180 | 06:15 |
| 07:10 | GA103 | NAG | 160 | 06:30 |
| 07:25 | GA104 | TIR | 160 | 06:45 |
| 07:40 | GA105 | LHR | 220 | 07:00 |
| 07:55 | GA106 | CDG | 200 | 07:15 |
| 08:10 | GA107 | FRA | 180 | 07:30 |
| 08:25 | GA108 | BCN | 160 | 07:45 |

Starting conditions (from `data/scenarios/ideal_morning.json`):

- Simulation window: 05:30–13:30, 5-minute ticks.
- Capital: INR 25,000,000.
- Initial facilities: 3 check-in counters, 1 security lane, 5 gates, 2 waiting areas.
- Demand intensity 1.6 on the synthetic route network, seed 731.
- Boarding opens 40 minutes before departure, closes 10 minutes before; a gate is occupied
  from 50 minutes before to 20 minutes after departure.

## Player flow

1. Open `/ideal` directly. The briefing explains who is arriving, what is open, the
   departure board and the objectives.
2. Press **Take the operations desk**. This calls the existing `POST /api/games` with
   `scenario_id = ideal_morning` and renders the normal game UI.
3. Build or upgrade facilities, start the simulation, advance the clock, watch queues,
   boardings and the measured bottleneck, then reset to try another plan.
4. Use **Mission brief** in the game header to return to the story page without losing the
   current session.

The departure board on the briefing page is read from the API's scenario list, which is
built from the same committed scenario file the game loads. It is not retyped in the UI.

## What is simulated and what is narrative

- **Simulated:** demand, arrivals, check-in and security queues, service variability,
  finite waiting-area blocking, gate allocation, boarding, unresolved and no-gate outcomes,
  costs and budget.
- **Narrative only:** the four story beats (05:30 handover, 06:10 wave, 07:10 long-haul
  push, 08:25 last departure), the passenger descriptions and the atmospheric text. These
  are labelled as flavour on the page. They do not inject events into the engine.
- The objectives (280 boardings, mean wait under 5 minutes) are player goals. They are not
  enforced by the server and are not described as scripted win conditions.

No chart or research output appears on `/ideal`.

## Verification performed

- `cd frontend && npm run build` → exit 0.
- `.venv/Scripts/python.exe -m pytest -q` → 356 passed.
- API tests confirm the scenario list exposes the eight flights and initial facilities, and
  that starting `ideal_morning` yields a `FlightRun` with eight scheduled flights.
- Headless Chrome against a local uvicorn server:
  - `/ideal` returns the SPA entry and the briefing renders.
  - Clicking **Take the operations desk** changes the scenario selector to
    `ideal_morning`.
  - Clicking **Start simulation** produces the running state and a live WebSocket
    connection.
  - Reloading `/ideal` renders the briefing again at the same path.
- The existing game route and all previous scenarios still work; their tests are unchanged
  apart from the expected scenario count.

## Limitations

- The story beats are fixed text; there are no trigger-based events, delays or disruptions.
- One fixed seed and one fixed schedule define the shift. Replaying gives the same demand
  realisation.
- Success is judged by the player from the live metrics; there is no score, persistence or
  saved result.
- The briefing is desktop-oriented, matching the existing game layout.

Both Ganges International Airport and Ganges Airways are fictional. All capacities, costs
and demand values are synthetic.
