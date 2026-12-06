# References

The sources below were consulted for general aviation, airport and operations-research
context. They are **not** the source of the simulator's capacities, costs, demand rates or
objective weights; those are synthetic assumptions committed in the repository and labelled
as such.

Two distinctions matter:

- **Foundational** sources provide a conceptual framework. They may be dated and are not
  used for current prices, rules or statistics.
- **Current authoritative** sources are used only for definitions or stable industry
  principles. They are not used as forecasts or benchmarks.

> **Consultation note.** “Consulted” means the publisher or organisation page, abstract or
> available document was checked for the statement attributed to it. The full text of every
> book or report was not read cover to cover, and no source is quoted at length.

## Foundational sources

### 1. The Global Airline Industry

**Belobaba, Peter; Odoni, Amedeo; Barnhart, Cynthia (eds.).** *The Global Airline
Industry.* Chichester: Wiley, 2009. 520 pp. Print ISBN 978-0-470-74077-4; online ISBN
978-0-470-74473-4. DOI: 10.1002/9780470744734.

- **Official Wiley page:** <https://onlinelibrary.wiley.com/doi/book/10.1002/9780470744734>
- **Publisher listing:** <https://www.wiley.com/en-us/The+Global+Airline+Industry-p-00011502>

**What it supports.** The linked treatment of airline economics, markets and demand,
network and schedule planning, airline operations, airports and passenger processing. It is
the conceptual foundation for the industry overview, especially the idea that network,
fleet, schedule and airport capacity are joint planning problems.

**Use limits.** Published in 2009. It is **not** used for current prices, regulations,
traffic statistics or post-2009 industry developments. Where a current fact is needed, the
current sources below are used instead.

### 2. Airport passenger terminal planning

**National Academies of Sciences, Engineering, and Medicine (Transportation Research
Board / Airport Cooperative Research Program).** *Airport Passenger Terminal Planning and
Design, Volume 1: Guidebook.* ACRP Report 25. Washington, DC: The National Academies Press,
2010. ISBN 978-0-309-11820-4.

- **Catalog page (free PDF available):**
  <https://nap.nationalacademies.org/catalog/22964/airport-passenger-terminal-planning-and-design-volume-1-guidebook>

**What it supports.** Terminal planning as a system of landside, terminal-building and
airside components; passenger processing and level-of-service concepts. Used in
[How an airport works](AIRPORT_OPERATIONS.md) and
[The operations-control view](OPERATIONS_CONTROL.md).

**Use limits.** A planning guide, not a source for the model's facility counts, costs or
service times. It is also dated; current airport projects require current local standards
and data.

### 3. Little's law

**Little, John D. C.** “A Proof for the Queuing Formula: \(L = \lambda W\).” *Operations
Research*, 9(3), 1961, pp. 383–387. DOI:
[10.1287/opre.9.3.383](https://doi.org/10.1287/opre.9.3.383).

**What it supports.** The general relationship between average number in a stable queueing
system, arrival rate and average time in the system, explained in
[Operations research](OPERATIONS_RESEARCH.md). The theorem's stationarity assumptions are
stated there; the simulator does not assume steady state when computing metrics.

## Current authoritative sources

### 4. ICAO Airport Economics Manual

**International Civil Aviation Organization.** *Airport Economics Manual*, Doc 9562, 4th
edition, 2020. ISBN 978-92-9258-857-1.

- **Official PDF:** <https://www.icao.int/sites/default/files/2024-12/9562_cons_en.pdf>
- **ICAO Doc 9562 page:** <https://www.icao.int/publications/doc-series/doc-9562>

**What it supports.** Airport cost recovery, aeronautical/non-aeronautical activities and
the principles behind airport charges. Used in
[Aviation and the airline business](AVIATION_INDUSTRY.md#3-airport-economics).

**Use limits.** Guidance for states and airport operators, not a universal price list. No
figure from it is used in the model.

### 5. ICAO policies on charges

**International Civil Aviation Organization.** *ICAO's Policies on Charges for Airports and
Air Navigation Services*, Doc 9082, 10th edition, 2024.

- **Official PDF:** <https://www.icao.int/sites/default/files/2025-02/9082_10ed_en.pdf>

**What it supports.** The four charging principles — non-discrimination, cost-relatedness,
transparency and consultation — and the building-block approach. Used only as context for
why real airport economics is regulated and negotiated; the simulator has no charges.

### 6. ACI airport economics

**Airports Council International.** *Airport Economics 2023 Report.* Published 2023; the
report states its financial data are primarily for 2021 and cover over 1,000 airports.

- **PDF:** <https://store.aci.aero/wp-content/uploads/2023/03/2023-Airport-Economics_Final.pdf>

**What it supports.** The general statement that airports have aeronautical and commercial
revenue streams and that financial outcomes vary widely by size, ownership and region. Used
in [Aviation and the airline business](AVIATION_INDUSTRY.md#3-airport-economics).

**Use limits.** The data are historical and aggregate. No ACI aggregate is used as model input
parameter or as a current market forecast.

### 7. IATA air traffic metrics

**International Air Transport Association.** “Understanding Air Traffic Metrics.” IATA
Knowledge Hub, 20 August 2024.

- **Article:**
  <https://www.iata.org/en/publications/newsletters/iata-knowledge-hub/understanding-air-traffic-metrics/>

**What it supports.** Definitions of RPK, ASK and passenger load factor
(`PLF = RPK / ASK`). Used in [Aviation and the airline business](AVIATION_INDUSTRY.md) and
to contrast the simulator's simpler `boarded / seats offered` label.

### 8. IATA airport slots and WASG

**International Air Transport Association, Airports Council International and Worldwide
Airport Coordinators Group.** *Worldwide Airport Slot Guidelines (WASG)*, 3rd edition,
2023. IATA airport-slots programme page, updated 2025.

- **Overview:** <https://www.iata.org/en/programs/ops-infra/slots>
- **WASG PDF:**
  <https://www-int.iata.org/contentassets/4ede2aabfcc14a55919e468054d714fe/wasg-edition-3-english-version.pdf>

**What it supports.** The statement that coordinated airports allocate scarce capacity as
slots and that schedules at congested airports are capacity-constrained. Used in
[Aviation and the airline business](AVIATION_INDUSTRY.md). Slots are not modelled.

### 9. FAA airport design definitions

**U.S. Federal Aviation Administration.** *AC 150/5300-13B, Airport Design*, 31 March 2022,
consolidated with Change 1 (16 August 2024) and errata.

- **PDF:**
  <https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC-150-5300-13B-Airport-Design-Chg1-w-errata.pdf>

**What it supports.** Definitions of movement area, apron and related airside geometry used
in [How an airport works](AIRPORT_OPERATIONS.md). A U.S. design standard; ICAO terminology
is broadly consistent, but this is not presented as a universal regulation.

### 10. ICAO safety-management framework

**International Civil Aviation Organization.** *Safety Management — Standards and
Recommended Practices (SARPs)*, covering the State Safety Programme and Safety Management
Systems (Annex 19 context).

- **ICAO page:**
  <https://www.icao.int/safety-management/standards-and-recommended-practices-sarps>

**What it supports.** The statement that aviation safety is managed through formal hazard
identification, risk assessment and oversight. Used in
[Aviation and the airline business](AVIATION_INDUSTRY.md). The simulator is not a safety
tool and makes no compliance claim.

### 11. IANA time-zone database

**Internet Assigned Numbers Authority (IANA).** *Time Zone Database.*

- **Database page:** <https://www.iana.org/time-zones>

**What it supports.** Civil time-zone offsets and daylight-saving rules, referenced in
[Aviation and the airline business](AVIATION_INDUSTRY.md). The simulator uses timezone-aware
timestamps but does not model a daylight-saving transition inside its eight-hour window.

### 12. ICAO location indicators

**International Civil Aviation Organization.** *Location Indicators*, Doc 7910, 201st
edition, September 2026.

- **ICAO designators page:**
  <https://www.icao.int/operational-safety/Designators-and-indicators>

**What it supports.** The distinction between ICAO four-letter location indicators and
IATA three-letter airport/city codes. Used in
[Aviation and the airline business](AVIATION_INDUSTRY.md). The model uses three-letter codes.

## What is deliberately not cited

- **Exact construction, staffing, security or operating costs for a real airport.** These
  are site-specific and commercially sensitive. The guides explain cost drivers and
  estimation methods instead. The model's catalogue values are synthetic and are not
  presented as estimates of any real facility.
- **Route demand or profitability for the eight `ideal_morning` destinations.** No reliable public
  figure was established for these specific city pairs, and the scenario is fictional.
- **Current traffic, delay or financial statistics.** The project does not use them, and
  citing them would not make the synthetic model calibrated.
- **Safety, security or regulatory compliance claims.** No source is used to imply that the
  simulator meets a standard.

## Source-to-document map

| Source | Main documents |
|---|---|
| Belobaba, Odoni and Barnhart (2009) | [Aviation and the airline business](AVIATION_INDUSTRY.md), [Research and limitations](RESEARCH_AND_LIMITATIONS.md) |
| ACRP Report 25 (2010) | [How an airport works](AIRPORT_OPERATIONS.md), [The operations-control view](OPERATIONS_CONTROL.md) |
| Little (1961) | [Operations research](OPERATIONS_RESEARCH.md) |
| ICAO Doc 9562 / Doc 9082 | [Aviation and the airline business](AVIATION_INDUSTRY.md) |
| ACI *Airport Economics 2023* | [Aviation and the airline business](AVIATION_INDUSTRY.md) |
| IATA traffic metrics / slots | [Aviation and the airline business](AVIATION_INDUSTRY.md) |
| FAA AC 150/5300-13B | [How an airport works](AIRPORT_OPERATIONS.md) |
| ICAO safety management / Doc 7910 | [Aviation and the airline business](AVIATION_INDUSTRY.md) |

All links were checked in December 2026. Wiley and some DOI pages return HTTP 403 to
automated clients; their bibliographic details were confirmed through the publisher's
search listing. If a page changes, use the document identifier and edition above.

Back to: [Documentation index](README.md) · [Glossary](GLOSSARY.md)
