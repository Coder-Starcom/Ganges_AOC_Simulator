# How an airport works

This page follows a departing passenger through an airport and introduces the physical
and operational vocabulary. The simulator's implementation of each stage is summarised
here; exact formulas and API details are in the [system guide](RESEARCH_WORKSTATION.md).

## 1. Landside, terminal and airside

An airport is usually described in three connected zones:

```mermaid
flowchart LR
    K["Kerbside / car park<br/>landside"] --> C["Check-in hall<br/>landside"]
    C --> S["Security screening"]
    S --> W["Post-security waiting<br/>airside"]
    W --> G["Gate / boarding desk"]
    G --> A["Aircraft stand and apron<br/>airside"]
    A --> T["Taxiway"]
    T --> R["Runway"]
```

- **Landside** is publicly accessible: kerbside, car parks, check-in halls and pre-security
  retail. Access is not restricted by screening.
- **Airside** is the controlled area beyond screening: departure lounges, gates, aprons,
  taxiways and runways. Access is restricted to screened passengers, staff and vehicles.
- The **terminal** building spans both. The boundary is the security checkpoint (and, for
  international travel, border control).

These definitions follow standard aerodrome usage; the FAA's airport design advisory
circular defines the movement area as runways, taxiways and other areas used for taxiing,
takeoff and landing, excluding aprons and parking areas
([FAA AC 150/5300-13B, 2022/2024](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC-150-5300-13B-Airport-Design-Chg1-w-errata.pdf)).
Terminal planning guidance describes the same landside/terminal/airside split and the need
to size each component as a system
([ACRP Report 25, 2010](https://nap.nationalacademies.org/catalog/22964/airport-passenger-terminal-planning-and-design-volume-1-guidebook)).

## 2. The physical pieces

| Element | What it is | In this simulator |
|---|---|---|
| **Check-in counter** | Staffed desk for travel document check, seat/bag acceptance. | A throughput facility. Each unit adds a service channel; capacity is passengers/hour. |
| **Bag drop** | Separates baggage acceptance from full check-in. | Not a separate facility. Baggage is a passenger attribute but does not change service time. |
| **Security lane** | Screening lane with staff, X-ray and/or body scanner. | A throughput facility shared by all passengers; capacity is passengers/hour. |
| **Waiting area** | Post-security seating and circulation before boarding. | A finite storage facility measured in persons. It can block security from releasing passengers when full. |
| **Gate** | Passenger boarding point, usually with a desk, seating and a boarding bridge or bus gate. | A facility supporting one aircraft stand; gates are allocated for a time interval. |
| **Aircraft stand** | A parking position on the apron for an aircraft. | Represented implicitly by a gate. No separate stand inventory. |
| **Apron** | Paved aircraft parking/loading area, often called the ramp. | Not drawn or simulated. |
| **Taxiway** | Path for aircraft between apron and runway. | Not simulated. |
| **Runway** | Area for takeoff and landing. | Not simulated. No runway capacity, takeoff queue or landing flow. |

### Gate versus stand

A **stand** is where the aircraft parks. A **gate** is where passengers wait and board. They
are often paired, but not always:

- a remote stand uses buses, so the “gate” is a bus lounge rather than a bridge;
- a stand can exist for parking or maintenance without a passenger gate;
- one gate may serve multiple stands over time, and a stand can be shared.

This project collapses gate and stand into one facility. That is a simplification, not a
claim that they are the same in reality.

### Aircraft turnaround

A real turnaround is a coordinated sequence: deboarding, cleaning, catering, fuelling,
baggage unloading/loading, potable water, lavatory service, maintenance checks, boarding and
documentation. Ground handlers, airline staff and airport teams coordinate it under time
pressure. The aircraft may then push back, taxi and wait for takeoff clearance.

The simulator does **not** model these tasks. It reserves a gate interval around each
scheduled departure. In `ideal_morning` the interval is 50 minutes before departure to 20 minutes
after (a 70-minute occupancy), while boarding is treated as open from 40 minutes before to
10 minutes before departure. Those are scenario parameters, not industry turnaround
standards.

## 3. The departing passenger journey

A typical international departure looks like this. The right-hand column is what the
project actually implements.

| Step | Real-world description | This project |
|---|---|---|
| 1. Travel to airport | Road/rail access, drop-off, parking. | Not modelled. Passengers appear at a synthetic arrival time. |
| 2. Check-in / bag drop | Airline verifies booking and documents, accepts bags, issues boarding pass. Online check-in may remove this step. | Every admitted passenger is treated as requiring check-in in `ideal_morning`. One FIFO queue, finite counters. |
| 3. Security | Identity and cabin-bag screening; prohibited items removed. | One FIFO queue, finite lanes. No identity check or threat model. |
| 4. Border control | International passengers clear passport/immigration control. | Not modelled. |
| 5. Airside waiting | Retail, food, seating; passengers wait for boarding. | One finite waiting area. If full, passengers are held upstream after security. |
| 6. Boarding | Gate staff check documents, scan passes, manage seat loading and baggage. | Passengers are matched by destination to an open flight with seats, based on when they entered the waiting area. No gate call or boarding pass. |
| 7. Gate close | Flight stops accepting passengers before departure. | Boarding close is 10 minutes before scheduled departure in `ideal_morning`. |
| 8. Pushback/taxi/takeoff | Aircraft leaves stand, taxis, waits for clearance, takes off. | No pushback, taxi, runway or takeoff. “Departure” is the schedule timestamp. |

The exact sequence for arrivals, transfers and domestic passengers differs. Arriving
passengers use immigration, baggage reclaim and customs; connecting passengers may use a
transfer desk and a minimum connecting time. None of those flows exist here.

### What “check-in closes” means

Airlines commonly stop accepting checked passengers and baggage some time before departure,
and boarding closes closer to departure. The two deadlines are different. The `ideal_morning`
briefing says “Check-in closes forty minutes before departure,” but the implementation has
**no check-in closure rule**. What it actually has is boarding open 40 minutes before and
boarding close 10 minutes before. The [scenario guide](RESEARCH_WORKSTATION.md#9-assumptions-and-limitations)
records this discrepancy. Do not treat the briefing sentence as a mechanic.

## 4. Queues, capacity and bottlenecks

A queue forms when arrivals exceed service capacity for a period, even if total daily
capacity is sufficient. Three ideas explain most terminal congestion:

1. **Service rate.** A counter processing 45 passengers/hour has a mean service time of
   \(60/45 = 1.33\) minutes per passenger. If 60 passengers/hour arrive, the queue grows
   even though the counter is busy.
2. **Variability.** Passenger arrivals and service times are not perfectly regular.
   Variability creates queues even when average capacity exceeds average demand, and long
   peaks matter more than daily averages.
3. **Blocking.** A downstream space can stop upstream service. If the post-security area is
   full, a security lane cannot release a passenger, so it stops processing; the security
   queue then grows even though the lane itself is available.

The mathematical relationship between queue length, arrival rate and time in system is
covered in [Operations research](OPERATIONS_RESEARCH.md); it is not repeated here.

A **bottleneck** is the constrained stage that limits the system in the period observed. It
can move: adding check-in counters may simply shift the longest queue to security or fill
the waiting area faster. This is why the workstation reports a measured bottleneck rather than
assuming that the facility with the most units is the constraint.

## 5. How disruption propagates

Real airports are tightly coupled. A delay rarely stays local:

- late passengers miss bag drop or boarding;
- a full waiting area blocks security, which lengthens check-in queues;
- a late aircraft occupies its stand, so the next flight has no gate;
- a gate change sends passengers across the terminal and delays boarding;
- a missed slot or crew duty limit delays the next rotation;
- baggage and catering delays hold the aircraft after passengers have boarded.

The simulator captures a narrow, explicit slice: finite queues, a finite waiting area,
gate intervals, finite seats, and distinct “late”, “no gate”, “no seat”,
“no scheduled flight” and “not processed” outcomes. It does **not** inject random
disruptions, model aircraft rotations, crews, baggage systems or slot constraints. A
passenger who is “late” in the simulation is late relative to a flight's boarding close, not
because of a delayed inbound aircraft.

## 6. Why airport design is a system problem

Sizing one component in isolation is misleading. A terminal with fast check-in but one
security lane, or many lanes but a small waiting area, will still congest. Planners use
passenger-flow models, level-of-service standards and sensitivity analysis to size the
whole chain; ACRP Report 25 is a standard planning reference for this
([ACRP, 2010](https://nap.nationalacademies.org/catalog/22964/airport-passenger-terminal-planning-and-design-volume-1-guidebook)).
Real designs also account for baggage systems, retail, accessibility, evacuation, cleaning,
staff circulation and future flexibility — all outside this simulation.

The project's own terminal chain is deliberately small: check-in → security → finite
waiting area → gate/boarding. The next page explains how an operations team would watch
that chain during a shift.

Back to: [Aviation and the airline business](AVIATION_INDUSTRY.md) · Next:
[The operations-control view](OPERATIONS_CONTROL.md)
