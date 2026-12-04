# Ganges International Airport — Documentation

This is the guided documentation set for the **Ganges International Airport Operations
Control Simulator**. It has two jobs:

1. teach the real-world aviation and airport concepts a new reader needs; and
2. explain exactly how this repository represents those concepts, including where it
   simplifies them or does not represent them at all.

You do not need aviation knowledge to start. You should be comfortable with basic algebra
and with running a Python or JavaScript project.

> **Ganges International Airport and Ganges Airways are fictional.** The simulator is a
> synthetic teaching and research model. It is not a real airport, not an operational
> system and not a source of aviation or financial advice. See
> [Research and limitations](RESEARCH_AND_LIMITATIONS.md).

## Start here

Read in this order if you are new to the project:

1. **[Aviation and the airline business](AVIATION_INDUSTRY.md)** — who does what, how
   airlines choose routes and schedules, and how airports earn and spend money.
2. **[How an airport works](AIRPORT_OPERATIONS.md)** — the passenger journey, landside and
   airside, gates versus stands, queues and disruption.
3. **[The operations-control view](OPERATIONS_CONTROL.md)** — what a shift team watches
   and why improving one resource can move the bottleneck.
4. **[Operations research behind the game](OPERATIONS_RESEARCH.md)** — simulation,
   queueing, optimisation and reproducibility in plain language.
5. **[“The First Wave” scenario](IDEAL_SCENARIO.md)** — every number and story element in
   `/ideal`, classified by where it comes from.
6. **[How the simulator works](SYSTEM_GUIDE.md)** — architecture, API, clock, metrics,
   local setup and troubleshooting.
7. **[Research and limitations](RESEARCH_AND_LIMITATIONS.md)** — what the experiments show,
   what they do not show, and what is intentionally absent.

Use the **[glossary](GLOSSARY.md)** whenever a term is unfamiliar and the
**[references](REFERENCES.md)** for the external sources behind real-world statements.

## Documentation map

| Document | Answers |
|---|---|
| [Aviation and the airline business](AVIATION_INDUSTRY.md) | Who operates, regulates and secures a flight? How do networks, routes, load factor and airport economics work? |
| [How an airport works](AIRPORT_OPERATIONS.md) | What happens from kerbside to takeoff? What are terminals, gates, stands, aprons, runways and queues? |
| [The operations-control view](OPERATIONS_CONTROL.md) | What does an airport operations manager watch, decide and trade off during a shift? |
| [Operations research behind the game](OPERATIONS_RESEARCH.md) | How do discrete-event simulation, queueing, bottleneck analysis and optimisation work here? |
| [“The First Wave” scenario](IDEAL_SCENARIO.md) | Why 05:30, these eight flights, these facilities and this capital? Which parts are real, designed or fictional? |
| [How the simulator works](SYSTEM_GUIDE.md) | What are the components, API calls, scenario files, clock controls and metrics? How do I run and test it? |
| [Research and limitations](RESEARCH_AND_LIMITATIONS.md) | What was researched, what were the results, and why can they not guide a real airport? |
| [Glossary](GLOSSARY.md) | Definitions and acronyms from aeronautical charge to waiting area. |
| [References](REFERENCES.md) | Traceable external sources, with dates and links. |

Existing engineering references go deeper on specific layers and are linked from the
system guide:

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — package boundaries and dependency direction.
- [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md) and [`DATA_VALIDATION.md`](DATA_VALIDATION.md)
  — raw data fields and validation.
- [`PASSENGER_FLOW.md`](PASSENGER_FLOW.md), [`FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md)
  and [`INFRASTRUCTURE.md`](INFRASTRUCTURE.md) — engine-level mechanics.
- [`API.md`](API.md) and [`GAME.md`](GAME.md) — HTTP contract and playable interface.
- [`OPTIMISATION.md`](OPTIMISATION.md), [`EXPERIMENTS.md`](EXPERIMENTS.md) and
  [`AUDIT.md`](AUDIT.md) — research method, results and repository audit.
- [`DEPLOYMENT.md`](DEPLOYMENT.md), [`PERSISTENCE.md`](PERSISTENCE.md) and
  [`AUTH.md`](AUTH.md) — proposed or prepared infrastructure, not simulation behaviour.

## Four kinds of statement

Documentation is only useful if a reader can tell evidence from design. Throughout this
suite, claims are labelled with one of four kinds:

| Label | Meaning | Example |
|---|---|---|
| **Real-world aviation** | A general industry fact, definition or practice, supported by a cited source. | Security screening happens airside of check-in. |
| **General theory** | A mathematical or operations-research idea, not a claim about this code or a real airport. | In a stable queue, average length = arrival rate × average time in system. |
| **This project** | Behaviour traced to code, a test, a committed scenario or a project note. | The `/ideal` scenario starts at 05:30 with three check-in counters. |
| **Fictional scenario** | A synthetic assumption created for the game. It has no calibration claim. | The eight departures are spaced 15 minutes apart. |

If a number or behaviour cannot be traced to one of these, it is not asserted. In
particular, **no in-game capacity, cost, demand rate or objective weight is a real-world
benchmark**.

## What the project is, in one page

The repository has four related but distinct products:

```mermaid
flowchart LR
    G["Playable game<br/>React UI + FastAPI"] --> E["Simulation model<br/>demand, queues, flights"]
    O["Optimiser<br/>beam search over plans"] --> E
    X["Experiments<br/>seeded policy comparison"] --> O
    X --> E
    S["Fictional story scenario<br/>/ideal"] --> G
    P["Research paper<br/>synthetic results"] --> X
```

- **The playable game** lets a player choose a scenario, build facilities, run an
  eight-hour window and inspect measured outcomes.
- **The simulation model** is a deterministic, seeded discrete-event engine for passenger
  demand, check-in and security queues, a finite waiting area, gate allocation and
  boarding.
- **The optimisation and experiment layer** searches facility plans and compares policies
  across synthetic demand and budget conditions.
- **The narrative scenario** `/ideal` wraps the same engine in a fictional morning shift.
  It adds story, not new mechanics.

The UI never computes the simulation. React renders snapshots produced by the Python
engine through FastAPI. This separation is what makes the same results reproducible in the
game, tests, optimiser and experiments.

## Running the documentation examples

All paths and commands are for this repository. On Windows use Git Bash; the commands are
otherwise the same on macOS and Linux with the virtual-environment path adjusted.

```bash
# Python environment used by the committed test evidence
.venv/Scripts/python.exe -m pytest -q

# Production frontend build
cd frontend && npm run build

# Backend, serving the built frontend
.venv/Scripts/python.exe -m uvicorn api.app:app --port 8000
```

Open `http://127.0.0.1:8000/` for the normal game and
`http://127.0.0.1:8000/ideal` for the story briefing. The complete setup, including the
Vite development server, is in the [system guide](SYSTEM_GUIDE.md).

## Scope and freshness

This suite describes the repository state after commit `3f9dd44` (December 2026). It is a
documentation-only addition: it does not change the engine, scenarios, API, UI or
deployment configuration.

The **code and committed tests are the source of truth**. Where an older document or a UI
label disagrees with the implementation, this suite states the discrepancy rather than
repeating the claim. Known examples are called out in the
[scenario guide](IDEAL_SCENARIO.md#6-known-inconsistencies-and-open-questions).

## A note on real-world numbers

Airport costs, charges, route profitability and demand are commercially sensitive,
location-specific and change over time. This suite therefore explains **cost drivers and
estimation methods** instead of inventing precise figures. Where an external figure is
quoted, it is dated and linked. Real-world figures are always kept separate from in-game
values, which are labelled synthetic.

Back to: [Start here](#start-here) · Next: [Aviation and the airline business](AVIATION_INDUSTRY.md)
