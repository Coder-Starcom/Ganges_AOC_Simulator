# “The First Wave” — the `/ideal` scenario

`/ideal` is a story-driven entry point to the same simulation used by the rest of the game.
It adds a fictional morning, a briefing page and a departure board. It does **not** add a
second engine or special scripted events.

Source of truth: [`data/scenarios/ideal_morning.json`](../data/scenarios/ideal_morning.json),
the scenario loader and the API/frontend code listed at the end. This page explains the
design values and, just as importantly, separates them from real aviation.

> **Fictional:** Ganges International Airport and Ganges Airways are invented. No real
> airline, airport operator or aviation authority is involved. The scenario data uses
> `DEL` and the name “Indira Gandhi International Airport”; that is a data inconsistency,
> not a claim that this is a real Delhi scenario.

## 1. The setting in one paragraph

It is 05:30. The first Ganges Airways departures are being prepared while the morning
passenger wave builds. The terminal opens with three check-in counters, a single security
lane, five gates and two post-security waiting areas. The player is the operations manager
for an eight-hour window and must decide what capacity to add before the queues take hold.
The last scheduled departure is at 08:25.

The page presents four story beats (05:30 handover, 06:10 wave, 07:10 long-haul push, 08:25
last departure), a live departure board read from the scenario, objectives, and a launch
button. The beats are **narrative text only**. No scripted event at 06:10 or 07:10 changes
the simulation.

## 2. Inputs and where they come from

### Timing and demand

The JSON records values, not reasons. The notes below separate what can be observed from
what the project actually documents. Where no rationale is committed, this guide says so
instead of inventing one.

| Input | Value | Status |
|---|---|---|
| Start | `2026-06-01T05:30:00+00:00` (a Monday) | **Project design / fictional.** It is 70 minutes before the first departure. No calibration or separate rationale is recorded. |
| Duration | 8 hours, to 13:30 | **Project design.** It ends five hours after the last departure. No rationale is recorded; the long tail keeps processing outcomes visible. |
| Time step | 5 minutes | **Project design.** Demand generation granularity. |
| Random seed | 731 | **Project design.** Makes the run reproducible. |
| Demand intensity | 1.6 | **Illustrative.** A stress multiplier; not a forecast or measured load. |
| Route base rates | 80–240 requests/day | **Illustrative synthetic values.** Not market data. |
| Category mix | leisure 40%, business 22%, early booker 13%, late booker 15%, connecting 10% | **Fictional assumption.** Controls lead times, preferences and WTP; not calibrated. |
| Time-of-day multipliers | 0.2–1.8 over 24 hours | **Project design.** The 05:30–08:25 shift sees 0.7 at 05:00, 1.3 at 06:00, 1.7 at 07:00 and 1.6 at 08:00. |
| Day-of-week multipliers | 0.9 Monday to 1.1 weekend | **Project design.** Monday uses 0.9. |

The exact demand formula is in [Operations research](OPERATIONS_RESEARCH.md#3-demand-generation).
The important point here is that the wave is **shaped by the multipliers**, not by a list
of scripted flight-specific passenger loads. The flight schedule does not drive demand.

### Flights

Eight departures, spaced 15 minutes apart. The spacing makes the boarding and gate windows
overlap; it is a fictional schedule, not an airline-optimal bank, and no project note
records why 15 minutes was chosen.

| Flight | Destination | Scheduled departure | Seats | Boarding opens | Boarding closes |
|---|---|---|---:|---|---|
| GA101 | BLR | 06:40 | 200 | 06:00 | 06:30 |
| GA102 | ATQ | 06:55 | 180 | 06:15 | 06:45 |
| GA103 | NAG | 07:10 | 160 | 06:30 | 07:00 |
| GA104 | TIR | 07:25 | 160 | 06:45 | 07:15 |
| GA105 | LHR | 07:40 | 220 | 07:00 | 07:30 |
| GA106 | CDG | 07:55 | 200 | 07:15 | 07:45 |
| GA107 | FRA | 08:10 | 180 | 07:30 | 08:00 |
| GA108 | BCN | 08:25 | 160 | 07:45 | 08:15 |

All flights use `origin = DEL`, have no aircraft type, and are scheduled on one day. The
seats are a seat **capacity**, not a booking count. Boarding is a modelling window, not a
predicted boarding duration: passengers are matched after processing, and the recorded
“boarded at” time is the later of waiting-area entry and boarding start.

**Why these destinations?** The set mixes four Indian destinations (Bengaluru, Amritsar,
Nagpur, Tirupati) with four European ones (London, Paris, Frankfurt, Barcelona). That
supports the briefing's domestic/international and short/long-haul narrative. The network
file records approximate distances from 414 km (ATQ) to 6,774 km (BCN), but the simulation
does not use distance to determine service time, gate occupancy or demand. The route set is
a **fictional illustrative choice**; no project note claims it is commercially optimal or
historically accurate.

### The ten-route fixture and two flights that do not exist

The scenario's route list has **ten** demand routes: BLR, ATQ, NAG, TIR, LHR, CDG, FRA,
**ATH**, BCN and **VIE**. Only eight destinations have flights; ATH and VIE have demand but
no scheduled departure. As a result, those passengers end as
`no_scheduled_flight` (90 in the baseline run below).

No committed project note explains why ATH and VIE were left in the route list. Possible
readings — leftover fixture data, deliberate illustration of unserved demand, or an
oversight — are **not documented**. The documentation therefore states the behaviour and
does not invent an intent.

### Facilities and capital

| Input | Value | Status |
|---|---|---|
| Capital | ₹25,000,000 | **Project design.** A budget for changes, not a valuation or airport budget; no derivation is recorded. |
| Check-in counters | 3 | **Project design.** The baseline makes check-in the longest queue. No note records why three was chosen. |
| Security lanes | 1 | **Project design.** The baseline security wait is short; a second lane is available to build. |
| Gates | 5 | **Project design.** Under the 70-minute gate interval, the eight flights fit and none is unallocated at baseline. No note explains why five. |
| Waiting areas | 2 (700 persons total) | **Project design.** The baseline fills all 700 places and records upstream blocking. |
| Boarding lead / close | 40 / 10 minutes before departure | **Fictional assumption.** Not an airline or airport standard. |
| Gate occupancy | 50 minutes before to 20 minutes after departure | **Fictional assumption.** A stand-in for turnaround, not a real turnaround plan. |

Facility capacities and construction/operating costs come from
[`data/config/facility_catalog.json`](../data/config/facility_catalog.json):

| Facility | Capacity per unit | Build cost | Upgrade | Operating rate |
|---|---:|---:|---|---:|
| Check-in counter | 45 passengers/hour | ₹250,000 | +15/h for ₹75,000 (max 90) | ₹400/hour |
| Security lane | 180 passengers/hour | ₹1,500,000 | +60/h for ₹450,000 (max 300) | ₹1,200/hour |
| Gate | 1 stand | ₹8,000,000 | not upgradeable | ₹2,500/hour |
| Waiting area | 350 persons | ₹12,000,000 | +150 persons for ₹3,000,000 (max 800) | ₹1,500/hour |

Every one of these is a **synthetic modelling assumption**. The catalogue file says so
explicitly. The capital budget is not reduced by the value of the initial facilities: they
are an endowed starting state. Rebuilding the initial inventory at catalogue prices would
cost ₹66.25 million, far more than the ₹25 million budget. That is an observable design
property, not a documented rationale.

The practical trade-off is therefore incremental: with ₹25M the player cannot rebuild the
terminal, but can choose, for example, several counter upgrades, one or two new counters, a
security-lane upgrade, one additional waiting area (₹12M), or three gates (₹24M). Those are
not equivalent buys: upgrades add capacity to an existing unit, while a new unit adds a
service channel. The game does not recommend a choice; the player bears the consequences.

The game deducts construction cost immediately. It does **not** deduct the hourly operating
rate during playback; the run reports an estimate. It has no revenue, so capital is not
recovered by passenger charges or retail.

### Which design ideas follow real-world principles

Some structural ideas are grounded in real operations, even though the numbers are not
calibrated:

- **Demand varies by time and is stochastic.** The model uses a Poisson process with
  time-of-day and day-of-week factors, a standard demand-model idea.
- **Finite service capacity creates queues.** Counters and lanes have a passengers/hour
  capacity and a sampled service time; this is the queueing principle described in
  [How an airport works](AIRPORT_OPERATIONS.md#4-queues-capacity-and-bottlenecks).
- **A terminal is a serial chain with finite storage.** Passengers pass check-in, security
  and a bounded waiting area, so one stage can block another.
- **Flights need gate occupancy and boarding windows.** The schedule geometry creates
  overlapping demand for gates and boarding, as it would in a real bank.

The implementation values — 45 passengers/hour per counter, 1.6 demand intensity, 15-minute
departure spacing, 70-minute gate occupancy — are **synthetic**. The principles are real;
the calibration is not.

## 3. What the starting configuration produces

At the initial capacities, check-in can process 135 passengers/hour and security 180/hour.
The demand multiplier is 1.7 at 07:00 and 1.6 at 08:00, and the fixed schedule creates
overlapping boarding windows. Under the committed seed, the starting configuration produces a large
queue and a full waiting area.

A read-only baseline run at this commit gives:

| Measure | Result |
|---|---:|
| Demand requests admitted | 948 |
| Boarded | 161 |
| Seats offered | 1,460 |
| Boarded / seats offered | 11.0% |
| Check-in wait, mean / p95 | 11.80 / 30.36 minutes |
| Security wait, mean / p95 | 0.13 / 0.51 minutes |
| Reached post-security area | 700 |
| Waiting area at horizon | 700 / 700 |
| Blocking events | 248 |
| Unresolved at horizon | 248 |
| `no_scheduled_flight` | 90 |
| `late_boarding` | 449 |
| `no_gate` / `no_seat` | 0 / 0 |

This is **one synthetic seed**, not a target or a realistic airport result. It shows where
the initial design binds: check-in is the longest measured queue; security itself is fast
once passengers reach it, but the full waiting area causes blocking and leaves 248
passengers unresolved. The baseline also records 449 passengers reaching post-security
arrival after every allocated flight to their destination had closed boarding. That is a
result of generated arrival times, queueing and the early schedule; it is not a statement
that 449 people literally arrived at the terminal after check-in closed.

The objectives on the briefing page (board at least 280, mean wait under 5 minutes, stay
within budget) are **player goals**. They are not server-enforced win conditions. No project
note records why those exact thresholds were chosen; they are best read as design targets
that require intervention, not as calibrated service standards.

## 4. Launching the scenario

1. Open `/ideal`. The frontend fetches `/api/scenarios`, finds `ideal_morning`, and renders
   the story, inventory and departure board.
2. **Take the operations desk** calls `POST /api/games` with
   `{"scenario_id": "ideal_morning"}`.
3. The API loads the committed JSON, builds the in-memory session, and returns the normal
   game snapshot. The UI switches from the briefing to the game.
4. **Start simulation** computes the full eight-hour run and starts playback at minute 0.
   **Pause**, **Resume**, **Advance +30m/+60m** and **Reset** behave exactly as in every
   other scenario.
5. **Mission brief** returns to `/ideal` without discarding the current game session.
   Reloading `/ideal` shows the briefing again because the briefing is the route's initial
   view.

Direct navigation and refresh work through the FastAPI `/ideal` route and the static-site
SPA rewrite. The normal `/` route still auto-starts `flight_normal`.

## 5. What is narrative, input or mechanic

| Element | Kind | Affects the simulation? |
|---|---|---|
| “Ganges International Airport”, “Ganges Airways”, Terminal 2 | Narrative branding | No, except the visible text. |
| 05:30 handover, four story beats | Narrative flavour | No scripted trigger. |
| Eight flights, destinations, times, seats | Scenario input | Yes: gate allocation, boarding, load factor. |
| Initial facilities and capital | Scenario input | Yes: capacity, budget, construction. |
| Demand intensity, route rates, category mix, multipliers | Scenario input | Yes: generated demand. |
| “Check-in closes forty minutes before departure” | Narrative text | **No.** No check-in close exists. Boarding starts at −40 and closes at −10. |
| “Four short-haul flights share the same check-in window” | Narrative text | **No.** Check-in has no per-flight window; the flights are simply 15 minutes apart. |
| “Connecting passengers who cleared one airport” | Narrative text | **No transfer process**; they are an ordinary category that checks in at DEL. |
| Families with checked luggage | Narrative text | Baggage is an attribute; in this scenario every passenger checks in regardless, and baggage does not change service time. |
| “Everyone waits in the same seating area until their gate is called” | Simplified mechanic | One finite waiting area; there is no gate call. |
| Objectives (280 boarded, mean wait <5) | Player goals | Not enforced by the engine. |

## 6. Known inconsistencies and open questions

These are documented rather than silently repeated:

1. **Airport identity.** The narrative says Ganges International Airport, but
   `infrastructure.airport` in the JSON is `{"code": "DEL", "name": "Indira Gandhi
   International Airport"}` and every flight's origin is `DEL`. The file gives no rationale;
   this is a data inconsistency, and the fiction does not make the scenario a model of
   Delhi.
2. **Check-in close.** The briefing says check-in closes 40 minutes before departure. The
   engine has no check-in closure. This should not be described as an implemented rule.
3. **ATH and VIE demand without flights.** Ten demand routes, eight flights. The baseline
   has 90 `no_scheduled_flight` passengers. No rationale is recorded.
4. **Connecting category.** The demand model creates connecting itineraries, but the
   terminal flow does not model transfers, immigration or minimum connecting times. A
   “connecting” passenger still starts at DEL and goes through check-in and security.
5. **Terminal 2.** Hard-coded in the React briefing; not a field in the scenario.
6. **Objective thresholds.** The 280-passenger and 5-minute targets are UI copy with no
   recorded derivation.
7. **Operating cost.** The briefing shows capital only. The game does not deduct hourly
   operating costs during the run, so “stay within budget” refers to capital expenditure.

None of these change the underlying simulation results. They are labelling and scenario
data issues that a future cleanup could resolve without touching the engine.

## 7. Source map

| Claim or behaviour | Source in the repository |
|---|---|
| Scenario values, routes, facilities and flights | [`data/scenarios/ideal_morning.json`](../data/scenarios/ideal_morning.json) |
| Scenario schema, timestamps and boarding-window validation | [`simulation/scenario.py`](../simulation/scenario.py), [`simulation/flights/schedule.py`](../simulation/flights/schedule.py) |
| Facility capacities, costs and upgrade limits | [`data/config/facility_catalog.json`](../data/config/facility_catalog.json) |
| Playable-scenario list and exposed departure board | [`api/sessions.py`](../api/sessions.py) |
| `/ideal` SPA route | [`api/app.py`](../api/app.py) |
| Briefing copy, story beats and objectives | [`frontend/src/IdealScenario.tsx`](../frontend/src/IdealScenario.tsx) |
| Route detection and launch | [`frontend/src/App.tsx`](../frontend/src/App.tsx) |
| Scenario API tests | [`tests/api/test_ideal_scenario.py`](../tests/api/test_ideal_scenario.py) |
| Engine definitions cited above | [`docs/PASSENGER_FLOW.md`](PASSENGER_FLOW.md), [`docs/FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md), [`docs/INFRASTRUCTURE.md`](INFRASTRUCTURE.md) |

## 8. Verification

The scenario was checked against the loader, API tests and browser flow at the time it was
added:

- `tests/api/test_ideal_scenario.py` asserts the exposed schedule, initial facilities,
  runnability and `/ideal` route.
- The frontend production build passes.
- In a local browser, `/ideal` renders, launching creates `ideal_morning`, starting the
  simulation reaches `Running` with a live WebSocket, and reload renders the briefing again.
- The full test suite passed at the `/ideal` commit; see `progress.md` for the current
  recorded count.

For the exact API and metric definitions, continue to the [system guide](SYSTEM_GUIDE.md).
For why the economy cannot be treated as a real airport budget, read
[Research and limitations](RESEARCH_AND_LIMITATIONS.md).

Back to: [Operations research](OPERATIONS_RESEARCH.md) · Next:
[How the simulator works](SYSTEM_GUIDE.md)
