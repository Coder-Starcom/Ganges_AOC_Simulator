# Aviation and the airline business

This page explains the industry context needed to read the simulator. It does not describe
the simulator's mechanics; those are in the [system guide](RESEARCH_WORKSTATION.md).

## 1. A flight is a coordinated product

An airline sells a journey, but operating it needs several organisations to agree on the
same aircraft, airport, time and passenger. A simplified division of responsibilities:

| Actor | Main responsibility | Typical objective |
|---|---|---|
| **Airline** | Sells seats, plans routes and schedules, operates aircraft, employs crews, sets fares. | Safe, profitable operation and network connectivity. |
| **Airport operator** | Provides terminals, runways, taxiways, stands, gates and airport services. | Safe, efficient capacity; recover costs and invest. |
| **Air navigation service provider (ANSP)** | Provides air traffic control and communication/navigation services. | Safe, orderly and efficient aircraft movement. |
| **Ground handler** | Ramp services, baggage, cleaning, catering, fuelling, towing, boarding support. | Turn aircraft safely and on time. |
| **Regulator** | Safety, security, economic and consumer oversight; certification. | Compliance with public-interest rules. |
| **Security authority** | Sets and/or performs aviation security screening and controls. | Prevent prohibited items and unlawful interference. |

The boundaries vary by country: an airport may run its own security, a state police force
may do it, or a contractor may operate lanes under regulation. This is why the guides use
“typically” rather than a single universal model. The broader institutional and regulatory
environment of airlines is covered by [Belobaba, Odoni and Barnhart (2009), chapter 2](
https://onlinelibrary.wiley.com/doi/book/10.1002/9780470744734).

Aviation is **safety-critical** because errors can cause harm at scale and because many
organisations act on the same flight with little slack. Safety is managed through formal
hazard identification, risk assessment, procedures, training and oversight, not only
through reliable equipment. ICAO's safety-management framework describes this as a State
Safety Programme plus service-provider Safety Management Systems
([ICAO, safety management SARPs](https://www.icao.int/safety-management/standards-and-recommended-practices-sarps)).

## 2. Networks, routes and schedules

### Direct and connecting journeys

A passenger's **origin–destination (O&D)** is the true start and end of the journey. A
flight is one leg. DEL→FRA→JFK is one O&D with two legs.

- **Direct travel** uses one flight (not necessarily non-stop; “direct” can include a stop
  with the same flight number).
- **Connecting travel** changes aircraft or flight number at a hub. It lets an airline sell
  many O&D markets without operating a flight for every pair.

Hubs create economies of scope but also concentrated banks of arrivals and departures.
A **schedule bank** clusters flights so connections are short. The cost is peak demand on
staff, gates, security and baggage systems. [Belobaba et al. (2009)](
https://onlinelibrary.wiley.com/doi/book/10.1002/9780470744734) treat network planning,
hubbing, fleet assignment and scheduling as linked planning problems, not independent
choices.

### Why an airline chooses a route, frequency and time

Airline planners weigh, among other things:

1. **Market size and willingness to pay** on the O&D, including local and connecting
   traffic.
2. **Competition and alternatives** (other airlines, rail, road) and the quality of the
   schedule relative to them.
3. **Airport capacity and slots** at both ends; congested airports allocate scarce
   capacity through slot coordination
   ([IATA, airport slots](https://www.iata.org/en/programs/ops-infra/slots)).
4. **Fleet capability and cost**: aircraft range, seats, cargo, runway performance and
   crew constraints.
5. **Network connections**: whether the flight feeds or is fed by other flights.
6. **Regulatory rights**, bilateral agreements and border rules.
7. **Seasonality**: demand and capacity vary by month, day of week and time of day.

The output is a schedule that must be feasible for aircraft, crews, maintenance, gates and
airport capacity at the same time. A schedule that looks good market-by-market can still
fail operationally.

### Capacity, traffic and load factor

Two standard airline metrics are:

\[
\text{RPK} = \sum (\text{paying passengers} \times \text{distance flown})
\]

\[
\text{ASK} = \sum (\text{seats offered} \times \text{distance flown})
\]

\[
\text{passenger load factor (PLF)} = \frac{\text{RPK}}{\text{ASK}}
\]

RPK measures traffic, ASK measures capacity, and PLF measures how full the capacity is
([IATA, “Understanding Air Traffic Metrics,” 2024](
https://www.iata.org/en/publications/newsletters/iata-knowledge-hub/understanding-air-traffic-metrics/)).
A high load factor is not automatically profitable: yield, cost, distance and connections
also matter.

**This project uses a different, simpler load factor.** The workstation's UI computes
`boarded passengers ÷ seats offered` for its scheduled flights, with no distance weighting.
It is a local flight-fill ratio, not IATA's RPK/ASK. See
[metric definitions](RESEARCH_WORKSTATION.md#5-metrics-and-replay-semantics).

### How route demand and profitability would really be estimated

There is no universal public formula, and this project does not claim one. In practice an
airline combines:

- observed booking and survey data, census/economic data and competitor schedules;
- market stimulation and abstraction models that estimate how travellers choose between
  itineraries (frequency, price, journey time, connections);
- spill and recapture analysis (passengers lost when a flight is full, and where they go);
- network optimisation that allocates aircraft and frequencies subject to fleet, crew,
  maintenance and airport constraints;
- revenue management, which prices seats differently over time;
- cost models for aircraft, fuel, crew, maintenance, airport charges and overheads.

[Belobaba et al. (2009)](https://onlinelibrary.wiley.com/doi/book/10.1002/9780470744734)
provide the standard treatment of these planning and pricing problems. The exact models
and data are commercial and route-specific. That is why this documentation explains the
**method and cost drivers** rather than inventing a “correct” route or profit figure.

## 3. Airport economics

### Revenue

Airports typically have two revenue families:

- **Aeronautical revenue**: landing and takeoff charges, aircraft parking, passenger
  charges, stand/gate charges and similar fees paid by aviation users.
- **Non-aeronautical or commercial revenue**: retail, food and beverage, parking, car
  rental, advertising, property and other concessions.

The mix varies enormously by airport type, location, ownership and regulation. ACI's
*Airport Economics 2023 Report* (financial year 2021 data) shows this diversity across more
than 1,000 airports; it should not be read as a single benchmark
([ACI, 2023](https://store.aci.aero/wp-content/uploads/2023/03/2023-Airport-Economics_Final.pdf)).

ICAO's charging principles emphasise non-discrimination, cost-relatedness, transparency
and consultation with users
([ICAO Doc 9082, 10th ed., 2024](https://www.icao.int/sites/default/files/2025-02/9082_10ed_en.pdf)).
Many airports are also subject to national economic regulation that limits or reviews
charges.

### Costs

Major cost drivers include:

- terminal and airfield **capital costs** (construction, expansion, major equipment) and
  their financing/depreciation;
- **staffing** for operations, security, maintenance, firefighting and administration;
- **utilities**, cleaning, IT and maintenance contracts;
- **security** equipment and personnel;
- **runway/taxiway** maintenance and airside services;
- **debt service** and regulatory obligations.

Exact costs depend on the airport, country, age of assets, labour agreements and accounting
conventions. ICAO's *Airport Economics Manual* describes cost recovery and the
building-block approach rather than universal prices
([ICAO Doc 9562, 4th ed., 2020](https://www.icao.int/sites/default/files/2024-12/9562_cons_en.pdf)).

### What the simulator's economy does instead

> **This project.** The simulator has a one-time **capital budget** and a synthetic
> **operating cost per hour** for each facility type. Construction costs are deducted
> immediately. The run reports an operating-cost estimate for the horizon, but the playable
> simulator **does not accrue or deduct operating cost during playback**, and it has **no
> revenue, fares, charges, financing or profit**. All values in
> [`data/config/facility_catalog.json`](../data/config/facility_catalog.json) are explicit
> synthetic assumptions, not airport observations.

This is a deliberate abstraction: it makes the trade-off between capacity and cost visible
without pretending to reproduce an airport's accounts. The scenario-specific numbers and
their status are in [“The First Wave”](RESEARCH_WORKSTATION.md).

## 4. Codes, flights, borders and time

### Airport and airline codes

- **IATA three-letter codes** identify airports or cities for commercial purposes:
  `DEL` (Delhi), `LHR` (London Heathrow), `BLR` (Bengaluru).
- **ICAO four-letter location indicators** identify aerodromes for operational and
  flight-planning purposes: `VIDP` for Delhi, `EGLL` for Heathrow. ICAO publishes the
  global list in Doc 7910
  ([ICAO, designators and indicators](https://www.icao.int/operational-safety/Designators-and-indicators)).
- **Airline designators** combine with a number to form a flight number, such as `GA101`.
  `GA` is fictional here; real designators are allocated through industry processes.
- A flight number identifies a scheduled service, not a specific aircraft. The same number
  can operate daily.

### Domestic and international

Domestic flights normally stay within one state; international flights cross a border and
involve immigration, customs and sometimes health or agricultural controls. The terminal
consequences differ: international departures often need passport control, larger
baggage-hall and arrival areas, and different gate separation. The model uses the labels
“domestic” and “international” in its synthetic route data, but its terminal process does
**not** include border control, customs or separate terminals. A passenger's route code is
only an identifier for matching demand to flights.

### Time zones and schedules

Schedules are published in local time for passengers, while operational coordination often
uses UTC to avoid ambiguity. A time without a zone is not a complete aviation timestamp.
Civil offsets and daylight-saving changes are maintained in the
[IANA time-zone database](https://www.iana.org/time-zones). This project stores
timezone-aware ISO 8601 timestamps, and the `ideal_morning` schedule uses one scenario clock
(offset `+00:00`) without a daylight-saving transition.

### Departure time is not takeoff time

A **scheduled departure time** is when the flight is planned to leave the gate/stand,
not when wheels leave the runway. Boarding, pushback, taxi and takeoff clearance follow.
This project simplifies the chain: it has a scheduled departure, boarding start/close and a
gate-occupancy interval, but no pushback, taxi, runway queue or takeoff.

## 5. What this project borrows, and what it does not

| Real-world idea | In this project |
|---|---|
| Airlines plan networks and schedules | Fixed synthetic schedules per scenario; no airline decision-making or optimisation of routes. |
| Demand depends on market, time, season and price | Poisson demand from fixed route rates, category shares, time-of-day/day-of-week multipliers and a demand-intensity knob. No fares or competitor response. |
| Load factor = RPK/ASK | UI “load factor” = boarded/seats offered for the scheduled flights. |
| Airports earn charges and commercial revenue | No revenue at all. Only a synthetic capital budget and hourly operating-cost rate. |
| Gates are coordinated with stands and aircraft turns | Gate occupancy intervals with simple allocation; no aircraft type, turnaround tasks or pushback. |
| Security and border controls are distinct | One security lane model; no immigration, customs or transfer flows. |
| Slots constrain congested airports | No slots; flights are simply scheduled. |
| Safety is managed through SMS and regulation | Not modelled; no safety, incident or compliance behaviour. |

For the passenger-processing chain that the simulator **does** model, continue to
[How an airport works](AIRPORT_OPERATIONS.md).

Back to: [Documentation index](README.md) · Next: [How an airport works](AIRPORT_OPERATIONS.md)
