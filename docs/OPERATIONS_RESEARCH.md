# Operations research behind the simulator

This page explains the mathematical ideas in plain language and identifies which ones the
repository actually implements. It is not a derivation textbook. Where an equation is
general theory rather than a line of code, that is stated.

## 1. Simulation, optimisation and prediction are different

| Activity | Question | In this project |
|---|---|---|
| **Simulation** | “Given these inputs and this random seed, what happens?” | The engine generates demand, processes passengers, allocates gates and boards flights. |
| **Optimisation** | “Which feasible plan scores best under an objective?” | A beam search proposes constructions/upgrades and evaluates them with the simulator. |
| **Prediction** | “What will a real airport do next summer?” | **Not attempted.** No calibration to a real airport, no forecast claim. |

A simulation can be used inside an optimisation, but it is still not a forecast. Its
outputs are properties of its assumptions. This distinction is the most important one in
the project.

## 2. Discrete-event simulation

A **discrete-event simulation (DES)** moves from one event time to the next rather than
advancing in fixed real-time increments. The engine's events include passenger arrivals,
check-in completions and security completions. Ties are resolved deterministically by time,
event priority and insertion order.

The project's **clock** is separate from the event engine. Demand is generated in fixed
5-minute steps; processing uses exact event timestamps. Starting a run computes the entire
eight-hour window once. The play/pause/advance controls then move a **playback clock** over
the recorded timestamps. They do not re-run the simulation or change its result. This is why
pausing cannot alter the outcome and why replaying the same scenario and seed is identical.

This is a standard use of DES, but the replay layer is a presentation convenience, not a live
airport feed. DES design and output analysis are standard topics in simulation textbooks;
the project's own reproducibility evidence is in the tests and experiment records.

## 3. Demand generation

### Poisson arrivals

For each route, passenger category and 5-minute step, the engine draws a count from a
Poisson distribution. For a rate \(\lambda\) per day and an interval of \(m\) minutes:

\[
\mathbb{E}[N] = \lambda \times \frac{m}{1440}
\]

Here \(N\) is the random number of requests in that step, \(\lambda\) is the expected
number per day, and \(1440\) is the number of minutes in a day. The Poisson model treats
requests as independent random events at a known average rate. It does not guarantee that
the count equals its mean in any one step.

### What adjusts the rate in this project

For a route \(r\), category \(c\) and step starting at hour \(h\), the code computes:

\[
\lambda_{r,c,h} =
\text{base\_rate}_r \times \text{share}_c \times \text{intensity}
\times \frac{\text{time\_of\_day}_h}{\overline{\text{time\_of\_day}}}
\times \frac{\text{day\_of\_week}_d}{\overline{\text{day\_of\_week}}}
\]

- **base_rate** is the route's synthetic daily request rate.
- **share** is the category's proportion of demand.
- **intensity** is the scenario knob (1.6 in `ideal_morning`).
- **time-of-day** and **day-of-week multipliers** shape the wave; dividing by their means
  keeps the overall level comparable.
- The multiplier is evaluated at the hour in which the step starts.

Each request then gets a category-specific lead time, booking time, preferred departure
hour, willingness to pay and baggage flag. Those attributes are synthetic demand-model
outputs; the terminal does not price or sell a ticket.

### Arrival at the airport

The flow adapter deliberately does **not** use the preferred departure time, because the
demand model does not verify a real schedule. Instead, a request's airport arrival is:

\[
\text{arrival} = \text{request time} + \text{Normal}(-5, 6)\ \text{minutes}
\]

clipped to \([-30, +20]\) minutes. Arrivals before the simulation start are clamped to the
start; arrivals after the horizon are excluded and counted. This is an explicit project
choice, not a claim about how early real passengers arrive. It also means the `ideal_morning`
demand is not generated backwards from its flight schedule.

## 4. Queues and service

### Capacity becomes service time

For a check-in counter or security lane with declared capacity \(C\) passengers per hour,
the mean service time is:

\[
\text{mean service time (minutes)} = \frac{60}{C}
\]

A counter with capacity 45 passengers/hour therefore has a mean service time of 1.33
minutes. The engine samples each service duration from a **lognormal** distribution with
that mean and a scenario-specified coefficient of variation (CV). The CV controls
variability; it does not change the mean.

This mapping is a project design choice: the facility catalogue's throughput is
authoritative, and the flow configuration only chooses the distribution's shape. The
facility catalogue explicitly labels its capacities synthetic.

### FIFO and finite channels

Each operational unit is one service channel. Passengers join a first-in, first-out queue
and are served when a channel is free. If all channels are busy, the queue grows. Service
does not pre-empt; a passenger who starts service finishes at the sampled completion time.

### Little's law (general theory)

For a stable system in steady state, Little's law relates average number in the system
\(L\), arrival rate \(\lambda\), and average time in the system \(W\):

\[
L = \lambda W
\]

The theorem requires finite, stationary means and a suitable arrival process; it is not
valid for an arbitrary transient peak
([Little, 1961](https://doi.org/10.1287/opre.9.3.383)). The simulator does **not** assume
this relationship when computing metrics. It records exact queue states and timestamps,
then reports time-weighted queue length and observed waits. Little's law is useful for
sanity-checking intuition, not for deriving the simulator's results.

### Blocking

The waiting area is finite storage. If a passenger completes security while the area is
full, the passenger is placed in a blocked-upstream FIFO queue. The security channel is
released, but the passenger is not admitted. This can stop security from serving new
passengers once all lanes are similarly blocked. The model avoids deadlock by explicitly
recording blocked passengers and allowing them to enter when space frees up. In this
project, no flight departure frees waiting-area space during the flow run; boarding is
computed afterwards. That is a significant simplification.

## 5. Gates, boarding and outcomes

Gate allocation is a deterministic rule, not an optimiser:

1. process flights in scheduled departure order;
2. for each flight, find the first gate by facility ID whose existing occupancy does not
   overlap the flight's gate interval;
3. if none is free, leave the flight unallocated.

Intervals are half-open, so touching endpoints do not conflict. Gate occupancy is
configured per scenario (50 minutes before to 20 minutes after departure in `ideal_morning`).

Boarding matches a post-security passenger to a flight only if:

- the flight's destination equals the passenger's demand destination;
- the flight has an allocated gate;
- the passenger entered the waiting area at or before the flight's boarding close;
- a seat remains.

Flights are processed in departure order; eligible passengers board in waiting-area entry
order. The demand model's preferred departure time is not used. This avoids pretending that
a generated preference is a confirmed booking, but it also means passengers are not matched
to a specific departure time.

## 6. Optimisation

### Objective

The optimiser minimises a synthetic monetary score over several demand realisations:

\[
J = \text{waiting cost} + \text{operating cost} + \text{capital charge}
+ \text{unresolved penalty} + \text{no-gate penalty}
\]

The terms in the current implementation are:

| Term | Definition | Synthetic weight |
|---|---|---:|
| Waiting cost | Total recorded waiting minutes across stages | ₹25 per passenger-minute |
| Operating cost | Final hourly operating rate × 8-hour horizon | catalogue rates |
| Capital charge | Capital expenditure | 2% of capex |
| Unresolved penalty | Passengers unresolved at the horizon | ₹1,000 each |
| No-gate penalty | Passengers with no allocated gate | ₹5,000 each |

These weights are **modelling assumptions**, not prices, interest rates or regulatory
penalties. The operating-cost term is a flat horizon estimate, not time-weighted accrual.
The objective deliberately excludes revenue because the engine has none.

### Search and baselines

The solver uses **beam search** over engine-validated actions: construct one unit of a
facility type or upgrade one eligible unit. Each candidate is realised through the
infrastructure manager, so budget, prerequisites and caps are enforced by the same code the
simulator uses. The search keeps a small number of best plans per depth and stops at a maximum
depth. It is heuristic; there is no global-optimality guarantee.

Baselines are:

- **no investment** (the initial facilities);
- **greedy bottleneck** (repeatedly add capacity at the measured bottleneck, with a
  deterministic fallback to an upgrade).

The comparison is only meaningful within the synthetic model. It tests whether the search
beats a simple rule under the stated objective, not whether either policy is good for a
real airport. Full details and results are in [`OPTIMISATION.md`](OPTIMISATION.md) and
[`EXPERIMENTS.md`](EXPERIMENTS.md).

## 7. Experiments and reproducibility

The experiment runner varies demand intensity, capital budget and service variability while
holding routes, schedule, facility catalogue and objective weights fixed. Planning seeds
are disjoint from evaluation seeds: policies choose plans using seeds 201–203 and are
scored on 101–105. This prevents the evaluation demand from selecting the plan.

For each cell and policy, the aggregation reports the mean, sample standard deviation and a
two-sided 95% Student-t interval across five evaluation seeds. With only five seeds, these
intervals describe variability in this sample; they are not a significance test. The
project reports no p-values and makes no “statistically significant” claim.

Reproducibility is explicit: the scenario and seed determine the demand and service draws;
the engine reports flow and boarding fingerprints; experiment records include a config hash
and complete metrics. The same inputs produce the same plan and the same run metrics
(wall-clock timings aside).

## 8. What the research can and cannot conclude

**Can conclude (about the model):**

- how the optimiser's chosen plan changes with demand, budget and service variability;
- how a greedy rule compares under the stated synthetic weights;
- how much outcomes vary across the sampled seeds;
- whether the implementation is deterministic and reproducible.

**Cannot conclude:**

- that a real airport should buy a particular number of counters or gates;
- that the optimiser is universally better than a human planner;
- that the synthetic demand, service times or costs resemble a specific airport;
- that the confidence intervals establish real-world statistical significance;
- that the model captures safety, regulation, revenue or airline behaviour.

The [research and limitations](RESEARCH_AND_LIMITATIONS.md) page summarises the shipped
experiments and these boundaries.

Back to: [The operations-control view](OPERATIONS_CONTROL.md) · Next:
[the research workstation guide](RESEARCH_WORKSTATION.md)
