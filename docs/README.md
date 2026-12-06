# Ganges AOC — Documentation

This is the documentation set for the **Ganges Airport Operations research
workstation**. It teaches the aviation concepts a new reader needs and explains
how the repository represents them, including where it simplifies or omits them.

You do not need aviation knowledge to start. Basic algebra and familiarity with
running a Python or JavaScript project are enough.

> **Ganges International Airport and Ganges Airways are fictional.** The model is
> synthetic and is not a real airport, an operational system or a source of
> aviation or financial advice. See
> [Research and limitations](RESEARCH_AND_LIMITATIONS.md).

## Start here

1. **[Aviation and the airline business](AVIATION_INDUSTRY.md)** — operators,
   routes, schedules and airport economics.
2. **[How an airport works](AIRPORT_OPERATIONS.md)** — the passenger journey,
   landside and airside, gates and stands, queues and disruption.
3. **[The operations-control view](OPERATIONS_CONTROL.md)** — what a shift team
   watches and how one resource can move the bottleneck.
4. **[Operations research behind the simulator](OPERATIONS_RESEARCH.md)** —
   simulation, queueing, optimisation and reproducibility in plain language.
5. **[Research workstation guide](RESEARCH_WORKSTATION.md)** — dashboard
   workflow, every workspace, API, metrics, persistence and deployment.
6. **[How the simulator works](RESEARCH_WORKSTATION.md#3-components-and-how-they-connect)** —
   engine, twin, API and frontend boundaries.
7. **[Research and limitations](RESEARCH_AND_LIMITATIONS.md)** — what the
   experiments show, what they do not show, and what is intentionally absent.

Use the **[glossary](GLOSSARY.md)** for unfamiliar terms and the
**[references](REFERENCES.md)** for external sources.

## Documentation map

| Document | Answers |
|---|---|
| [Aviation and the airline business](AVIATION_INDUSTRY.md) | Who operates, regulates and secures a flight? How do networks, routes, load factor and airport economics work? |
| [How an airport works](AIRPORT_OPERATIONS.md) | What happens from kerbside to takeoff? What are terminals, gates, stands, aprons, runways and queues? |
| [The operations-control view](OPERATIONS_CONTROL.md) | What does an airport operations manager watch, decide and trade off? |
| [Operations research behind the simulator](OPERATIONS_RESEARCH.md) | How do discrete-event simulation, queueing, bottleneck analysis and optimisation work here? |
| [Research workstation guide](RESEARCH_WORKSTATION.md) | How do I run and inspect scenarios, use the twin, optimise, compare runs and deploy the dashboard? |
| [Research API](API.md) | What are the endpoints, payloads and twin semantics? |
| [Research and limitations](RESEARCH_AND_LIMITATIONS.md) | What was researched, what were the results, and why can they not guide a real airport? |
| [Glossary](GLOSSARY.md) | Definitions and acronyms from aeronautical charge to waiting area. |
| [References](REFERENCES.md) | Traceable external sources, with dates and links. |

Engineering references go deeper:

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — package boundaries and dependency direction.
- [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md) and [`DATA_VALIDATION.md`](DATA_VALIDATION.md)
  — raw data fields and validation.
- [`PASSENGER_FLOW.md`](PASSENGER_FLOW.md), [`FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md)
  and [`INFRASTRUCTURE.md`](INFRASTRUCTURE.md) — engine-level mechanics.
- [`OPTIMISATION.md`](OPTIMISATION.md), [`EXPERIMENTS.md`](EXPERIMENTS.md) and
  [`AUDIT.md`](AUDIT.md) — research method, results and repository audit.
- [`DEPLOYMENT.md`](DEPLOYMENT.md) — Render topology, environment and verification.

## Four kinds of statement

Documentation is only useful if a reader can tell evidence from design. Claims are
labelled with one of four kinds:

| Label | Meaning | Example |
|---|---|---|
| **Real-world aviation** | An industry fact, definition or practice supported by a cited source. | Security screening happens airside of check-in. |
| **General theory** | A mathematical or operations-research idea, not a claim about this code or a real airport. | In a stable queue, average length = arrival rate × average time in system. |
| **This project** | Behaviour traced to code, a test, a committed scenario or a project note. | `ideal_morning` starts at 05:30 with three check-in counters. |
| **Synthetic scenario** | A modelling assumption with no calibration claim. | The eight departures are spaced 15 minutes apart. |

If a number or behaviour cannot be traced to one of these, it is not asserted.
No capacity, cost, demand rate or objective weight is a real-world benchmark.

## What the project is

```mermaid
flowchart LR
    W["Research workstation<br/>React + Three.js"] --> A["Research API<br/>FastAPI"]
    A --> E["Simulation engine<br/>demand, queues, flights"]
    V["Twin derivation<br/>tracks, series"] --> A
    E --> V
    O["Optimiser<br/>beam search"] --> E
    X["Experiments<br/>seeded comparisons"] --> O
    X --> E
```

The engine is a deterministic, seeded discrete-event model. Runs complete as a
batch and are replayed by the dashboard. The frontend never computes simulation
results; it renders persisted summaries and twin payloads through the API.

See the [research workstation guide](RESEARCH_WORKSTATION.md) for the full data
flow, workspace reference and limitations.

## Running examples

```bash
.venv/Scripts/python.exe -m pytest -q
cd frontend && npm test && npm run build
.venv/Scripts/python.exe -m uvicorn api.app:app --port 8000
```

Open `http://127.0.0.1:8000/` for the workstation. Setup, environment variables
and split-origin deployment are in the
[workstation guide](RESEARCH_WORKSTATION.md#7-local-setup).
