# Glossary and acronyms

Definitions are written for a reader new to aviation. Where a term means something
different in the simulator, the difference is stated explicitly.

## A–C

| Term | Meaning |
|---|---|
| **ACI** | Airports Council International, a global airport industry association. It publishes airport economics and traffic data. |
| **Aeronautical revenue** | Airport income from aviation users: landing and parking charges, passenger charges, aircraft stand or gate charges, and similar. In reality it is usually regulated or negotiated; it is not modelled in this simulator. |
| **Airside** | The controlled part of an airport beyond passenger and staff screening: aprons, taxiways, runways and the departure area after security. Access is restricted. |
| **Aircraft stand** | A designated parking position on an apron where an aircraft is loaded, unloaded, serviced or parked. A stand may or may not have a passenger boarding bridge. |
| **Airline** | The commercial operator of flights. It decides routes, schedules, aircraft, fares and staffing, subject to safety, economic and slot regulation. |
| **Air navigation service provider (ANSP)** | The organisation that provides air traffic control, communication, navigation and surveillance services. It may be a state body or a corporatised entity. |
| **Apron** | The paved area where aircraft park, load and unload, fuel and receive ground services. Often called the ramp in North America. |
| **ASK (available seat kilometre)** | One seat flown one kilometre. A measure of airline capacity: seats × distance. |
| **ATC (air traffic control)** | The service that separates aircraft and issues clearances in the air and on the movement area. |
| **Baseline** | A comparison case. In this project, the no-investment plan or the starting infrastructure. |
| **Boarding** | The process of admitting passengers to an aircraft before departure. In this simulator, a passenger is “boarded” when matched to a flight with a free seat and a post-security entry time at or before that flight's boarding close. |
| **Boarding close** | The deadline after which a flight no longer accepts boarding passengers. In `ideal_morning` it is 10 minutes before scheduled departure. |
| **Boarding start** | When boarding is treated as beginning. In `ideal_morning` it is 40 minutes before scheduled departure. |
| **Bottleneck** | The resource or rule that most limits throughput or service quality in the measured run. In this project it is a measured hint, not an optimisation result. |
| **CAPEX (capital expenditure)** | Money spent to create or upgrade long-lived assets such as counters, lanes, gates or terminal space. In the model it is deducted immediately when construction succeeds. |
| **Check-in** | The process of confirming a passenger's travel, accepting baggage and issuing a boarding document. In this simulator it is one FIFO queue served by check-in counter channels. |
| **Check-in close** | An airline deadline for accepting checked passengers. **The simulator does not implement a check-in close**, even though the `ideal_morning` briefing uses the phrase. See [the scenario guide](RESEARCH_WORKSTATION.md#9-assumptions-and-limitations). |
| **Coefficient of variation (CV)** | Standard deviation divided by the mean. It describes relative variability. In this project, service-time CV controls the spread of a lognormal service distribution. |
| **Connecting passenger** | A traveller who changes aircraft or flight number at an airport to reach a final destination. In this project, “connecting” is a demand category; no transfer, immigration or baggage-reclaim process is simulated. |
| **Counter (check-in counter)** | A staffed position that accepts passengers and baggage. Its declared capacity in the model is passengers per hour. |
| **CUTE** | Common-use terminal equipment: shared check-in, boarding and bag-drop systems used by multiple airlines. Not modelled. |
| **Currency (model)** | Indian rupees (INR). All costs are synthetic model units expressed in INR. |

## D–H

| Term | Meaning |
|---|---|
| **Demand** | The number of travellers who want to fly a route or through an airport in a period. In this project, demand is generated as a Poisson process from synthetic route rates, category shares and time-of-day factors. |
| **Demand intensity** | A scenario multiplier on every route's base daily rate. `ideal_morning` uses 1.6. It is a modelling knob, not a forecast. |
| **Discrete-event simulation (DES)** | A simulation in which state changes happen at discrete event times rather than in continuous time. The engine processes arrivals, service completions and related events in timestamp order. |
| **Domestic flight** | A flight with origin and destination in the same state. In this model, the route table marks some destinations as domestic; the simulation itself uses three-letter codes and does not apply customs or immigration rules. |
| **Dwell time** | Time a passenger spends in a space, such as a waiting area or queue. The simulator records queue wait and processing time, not every dwell segment. |
| **FIFO** | First in, first out. The queue discipline for check-in and security: the passenger who entered earliest is served first, with deterministic tie-breaking. |
| **Fingerprint** | A hash of engine records used to check that a run is reproducible. This project reports separate flow and boarding fingerprints. |
| **Flight number** | An identifier for a scheduled service, combining an airline designator and a number (for example `GA101`). The same number may be reused on different days. |
| **Fictional scenario** | A synthetic story setting created for the scenario. It is not a calibrated real-world case. |
| **Gate** | The passenger-facing boarding point. In common usage “gate” often includes the waiting lounge, the boarding desk and the aircraft stand. In this project a gate is a facility that supports one aircraft stand and a boarding window. |
| **General theory** | An established idea (for example queueing or optimisation) that is not, by itself, a claim about this implementation. |
| **Ground handler** | The company that provides ramp, baggage, cleaning, catering, towing and other aircraft ground services. Ground handling is not modelled. |
| **Horizon** | The simulated time window. `ideal_morning` runs 8 hours, from 05:30 to 13:30 scenario clock time. |
| **Hub** | An airport where an airline concentrates flights so passengers can connect between many origins and destinations. Not modelled as a connecting operation; the scenario airport is an origin only. |

## I–O

| Term | Meaning |
|---|---|
| **IATA** | International Air Transport Association, the airline trade association. It administers three-letter airport/city codes, airline designators and many industry standards. |
| **ICAO** | International Civil Aviation Organization, the United Nations specialised agency for civil aviation standards and recommended practices. |
| **International flight** | A flight crossing a national border. It normally involves immigration, customs and border health controls. This simulator does not model those processes. |
| **Landside** | The publicly accessible part of an airport before security: kerbside, check-in hall, retail before screening. |
| **Lead time** | Time between booking and travel. This project's demand categories have different lead-time distributions. |
| **Load factor** | Real-world airline metric: passenger traffic divided by available capacity, usually RPK/ASK. **In this simulator the UI label means boarded passengers ÷ seats offered on scheduled flights**, not RPK/ASK. See [system metrics](RESEARCH_WORKSTATION.md#5-metrics-and-replay-semantics). |
| **Lognormal distribution** | A distribution of a positive quantity whose logarithm is normal. Used here for service durations so most services are short and a few are long. |
| **MCT (minimum connecting time)** | The minimum time needed to transfer between flights at an airport. Not modelled. |
| **Movement area** | Runways, taxiways and other areas used for takeoff, landing and taxiing, excluding aprons. The simulator contains no runway or taxiway model. |
| **No-gate passenger** | A passenger whose destination has scheduled flights but none received a gate, so the passenger cannot board. |
| **No-seat passenger** | A post-security passenger whose destination has an open, gated flight but every seat is already allocated. |
| **No-scheduled-flight passenger** | A passenger whose destination appears in demand but has no scheduled flight at all in the scenario. `ideal_morning` has two such demand routes. |
| **O&D (origin–destination)** | The true start and end points of a journey, as opposed to each flight leg. A passenger travelling DEL→FRA→JFK has O&D DEL–JFK. |
| **Objective function** | A numerical score that an optimisation tries to minimise or maximise. The project's objective combines waiting cost, operating cost, capital charge and service-failure penalties. |
| **OPEX (operating expenditure)** | Recurring cost of running facilities: staff, utilities, maintenance, contracts and similar. The model stores a synthetic hourly rate per facility type, but does not accrue it during a run. |
| **Operations control** | The function that monitors and coordinates an airport or airline in real time: flights, stands, gates, queues, staffing and disruptions. |

## P–S

| Term | Meaning |
|---|---|
| **p95** | The 95th percentile: the value below which 95% of observations fall. This project computes it only when at least 20 observations exist. |
| **Passenger load factor (PLF)** | IATA's percentage of available seating filled, calculated as RPK/ASK. See the real-world distinction under **load factor**. |
| **Playback** | In this workstation, a clock that moves through a pre-computed run. Starting the simulation computes the full window; play/pause/advance changes which recorded timestamp is displayed. |
| **Poisson process** | A model of independent random events at a known average rate. This project draws passenger counts per time step from a Poisson distribution. |
| **Queue** | A line of entities waiting for a service. This project models FIFO queues for check-in and security, plus a FIFO blocked-upstream queue for passengers who cleared security but cannot enter a full waiting area. |
| **Regulator** | A government or independent authority that sets or oversees safety, security, economic and consumer rules. Examples include national civil aviation authorities and competition regulators. |
| **RPK (revenue passenger kilometre)** | One paying passenger flown one kilometre. A measure of airline traffic: passengers × distance. |
| **Runway** | The defined rectangular area used for takeoff and landing. The simulator has no runway length, runway capacity or takeoff queue. |
| **Safety management system (SMS)** | A formal, organisation-wide system for identifying hazards, assessing risk and improving safety, required in various forms by ICAO standards. Not modelled. |
| **Scenario** | A committed JSON configuration of simulation time, demand, facilities, flow rules and flights. It is an input, not a live feed. |
| **Schedule bank** | A group of arrivals or departures clustered in time to support connections or use a hub efficiently. The 05:30–08:25 departure wave is a simple fictional bank. |
| **Seat capacity** | The number of seats a scheduled flight offers. It is not a booking count or a load factor. |
| **Security authority** | The body responsible for aviation security regulation and/or screening. In reality roles differ by country; this project models a single security-lane process with no authority or threat model. |
| **Seed** | The integer that initialises the random streams. The same scenario and seed reproduce the same demand and service outcomes. |
| **Slot** | Permission to use airport capacity at a coordinated airport at a specific time. Slots are not modelled; flights are simply scheduled. |
| **Stand** | See **aircraft stand**. A gate in this model implies one stand, but a real stand can exist without a passenger gate. |

## T–Z

| Term | Meaning |
|---|---|
| **Taxiway** | A defined path linking runways, aprons and other aerodrome areas for aircraft taxiing. Not modelled. |
| **Terminal** | The building where passengers check in, pass security, wait and board. “Terminal 2” in the `ideal_morning` briefing is narrative; the scenario data does not define a terminal number. |
| **Throughput** | The number of entities processed per unit time. In this model, counters and lanes have a declared throughput in passengers per hour. |
| **Time step** | The interval at which demand is generated and the clock advances. `ideal_morning` uses 5-minute steps. |
| **Turnaround** | The sequence between an aircraft arriving at a stand and departing again: deboarding, cleaning, catering, fuelling, baggage, boarding and related checks. Not simulated in detail; the gate occupancy interval is a stand-in. |
| **UTC** | Coordinated Universal Time. Aviation operational times are often expressed in UTC to avoid time-zone ambiguity. Scenario timestamps are timezone-aware ISO 8601 values. |
| **Utilisation** | The share of available facility time that is busy serving passengers. The engine computes busy channel minutes ÷ (units × horizon minutes). |
| **Waiting area** | The post-security space where departing passengers wait. In this project it has a finite storage capacity; when full, security service cannot release passengers into it and a blocking event is recorded. |
| **Willingness to pay (WTP)** | The maximum amount a traveller would pay, in a demand model. This project assigns synthetic WTP values by category; the terminal flow and model do not price tickets. |
| **Yield** | Airline revenue per passenger kilometre. Not modelled. |
| **Zero-investment baseline** | The plan that constructs and upgrades nothing, leaving the scenario's initial facilities unchanged. |

## Acronyms quick list

| Acronym | Expansion |
|---|---|
| ACI | Airports Council International |
| ANSP | Air Navigation Service Provider |
| ASK | Available Seat Kilometre |
| ATC | Air Traffic Control |
| CAPEX | Capital Expenditure |
| CV | Coefficient of Variation |
| DES | Discrete-Event Simulation |
| FIFO | First In, First Out |
| IATA | International Air Transport Association |
| ICAO | International Civil Aviation Organization |
| INR | Indian Rupee |
| MCT | Minimum Connecting Time |
| O&D | Origin and Destination |
| OPEX | Operating Expenditure |
| PLF | Passenger Load Factor |
| RPK | Revenue Passenger Kilometre |
| SMS | Safety Management System |
| UTC | Coordinated Universal Time |
| WTP | Willingness To Pay |

Back to: [Documentation index](README.md) · See also: [References](REFERENCES.md)
