## 2. Passive optical networks in brief

A passive optical network (PON) connects an operator's **optical line terminal (OLT)** to many homes over one
shared fibre. A passive splitter divides the light among the customers' **optical network units (ONUs)**.

- **Downstream**, the OLT broadcasts and each ONU picks out its own data.
- **Upstream**, all ONUs share one wavelength. The OLT grants each ONU a time slot, and an ONU must keep its laser
  off outside its slot. The G-PON and XG-PON transmission convergence layers are specified in ITU-T G.984.3 [3] and G.987.3 [4].

This works only if every ONU obeys its grants. The splitter is passive: the OLT cannot tell from which branch a given
burst of light arrived, only when it arrived.

## 3. The rogue ONU problem

ITU-T Supplement 49 to the G-series [1] is the standards body's guidance on rogue ONUs. An ITU-T flyer about it [2]
describes a rogue ONU as one that emits power above the "off" level outside its allocated time slot, and lists
software errors, media-access-control errors and transmitter hardware errors (such as a laser stuck on) as causes.

Three properties make the culprit hard to find:

1. **The victim is not the culprit.** The damaged burst belongs to a well-behaved ONU.
2. **The fault can be intermittent.** Silence during a test may mean "found it" or "it happened to be quiet".
3. **Testing costs service.** Switching ONUs off to see whether the problem stops interrupts healthy customers.

Other faults look alike: a bad connector on one customer's drop fibre damages that customer's bursts, and a
problem on the shared feeder fibre damages everyone's.

## 4. Existing approaches and literature

| Approach | What it does | Source |
|---|---|---|
| Self-monitoring | An ONU checks itself and shuts down on error | described in [2] |
| Error monitoring at the OLT | Errors are counted per ONU; patterns can flag a rogue | [2]; patent [5] |
| Slot-order reasoning | If errors at ONU N vanish when the gap after N's neighbour changes, the neighbour is the culprit | patent [5] |
| Dark-interval power | Measures light in gaps that should be dark and counts anomalies | patent [6] |
| Disable and re-enable one by one | Finds the culprit by elimination; service-affecting and best triggered manually, according to [2] | [1], [2] |
| Extended disable commands | XG-PON has an annex on extended rogue-ONU mitigation | G.987.3 Annex F [4] |
| Machine learning on PON faults | Learns fault patterns from optical reflection (OTDR) measurements; aimed at fibre and equipment faults, not at choosing tests for rogue ONUs | [7] |

Related ideas from other fields:

- **Active probing.** Rish and co-authors choose diagnostic probes in distributed computer systems adaptively, by
  the information they are expected to give [8]. RogueTrace applies the same principle to PON tests.
- **Bayesian experimental design.** Lindley proposed measuring an experiment by its expected information [9];
  reviews are given in [10] and [11].
- **Group testing** finds a few defective items by testing pooled groups [12]. It is one of our baselines.
- **Burst-noise channels.** Gilbert's two-state model [13] and hidden Markov methods [14] are the basis of our burst model.

## 5. Research gap

From the sources above, the individual ingredients are known: error counting, slot-order reasoning, dark-interval
measurement and one-by-one isolation. We did not find a published method that

- keeps a probability for *every* explanation, including fibre faults and "nothing is wrong",
- chooses the next test by information gained **against customers interrupted**, under hard limits,
- allows for rogues that are bursty, ignore commands, or react to the tests, and
- says "I cannot tell" when the evidence does not support a name.

This is a statement about our literature search, which was limited to openly accessible pages. It is not a claim that no
such system exists; vendors may have unpublished ones.

## 6. Objectives and contribution

**Objective.** Find the rogue ONU, or show that there is none, with few false accusations and little
interruption to healthy customers.

**What is ours**

1. A joint probability model over rogue ONUs, drop and feeder faults and "nothing", using *who was hit* as evidence.
2. A planner that trades information against service disruption, with limits that information cannot buy back.
3. A rule that an ONU is named only after an intervention confirms it.
4. A model-fit check that escalates when no explanation fits.
5. A stress test with six attackers that react to the investigation, two of them designed against our own method.
6. A paired evaluation of seven methods, including where ours is worse.

**What is not ours**: PON protocols, the general ideas listed in section 4, and the statistical tests.

## 7. Mathematical foundation

Notation: N ONUs; G the ONUs that sent a burst in a window, m = |G|; V the ONUs whose bursts were damaged; L = 1 if
light was seen on idle fibre; ε = 0.05 the noise rate; q = 0.9 the chance that an active fault has a visible effect.

If nothing visible happens, P₀(∅) = 1 − ε and P₀({v}) = ε/m. If something does, the outcome depends on the cause:

| Cause | Who is hit |
|---|---|
| Rogue i, random times | one ONU v ≠ i, uniformly |
| Rogue i, laser stuck on | every other ONU, and light on idle fibre |
| Rogue i, overruns its slot | the ONU that follows i; light if a gap follows |
| Drop fibre of ONU i | ONU i itself |
| Feeder fibre | one ONU, uniformly |

For a rogue at i that transmits at random times, with m′ = |G \ {i}|,

$$P_1(\{v\}) = \frac{1-\varepsilon}{m'} + \frac{\varepsilon}{m\,m'} \;\; (v \neq i), \qquad P_1(\{i\}) = 0 .$$

An ONU does not collide with itself, so each victim is evidence *against* itself being that kind of rogue. After about
(N − 1) ln(N − 1) hits every innocent ONU has been a victim at least once: about 41 hits for 16 ONUs, but 261 for 64.
Watching alone is therefore strong on small PONs and weak on large ones, which is where active tests pay off.

The full derivation is in [`docs/v1.2-model.md`](../v1.2-model.md).

## 8. Bayesian inference

A hypothesis H combines a cause with an activity pattern. Activity follows a two-state Markov chain with long-run share
d and mean burst length B. One step of the forward algorithm per window gives

$$P(O\mid H,\text{past}) = a\,e_1 + (1-a)\,e_0, \qquad W(H) \leftarrow \frac{W(H)\,P(O\mid H,\text{past})}{\sum_{H'} W(H')\,P(O\mid H',\text{past})}$$

where a is the predicted chance that the fault is active now, e₁ and e₀ are the outcome probabilities with and without an
active fault, and W is the belief. Earlier versions treated windows as independent, so ten quiet windows during one
quiet spell looked like ten separate proofs. That caused 31 of V1's 90 wrong reports.

A **model-fit check** in the prequential spirit of Dawid [15] compares how surprising the data were with how surprising
the model expected them to be. If the difference is too large, the case is escalated.

## 9. Adaptive test selection

$$\text{score}(a) = \underbrace{H(\text{cause}) - \mathbb{E}\,H(\text{cause}\mid \text{outcome of } a)}_{\text{expected information, bits}} - \lambda\,\text{cost}(a)$$

$$\text{cost}(a) = 0.0005\,T + s_a\,(0.004\,\mathbb{E}[\text{healthy ONU-seconds}] + 0.01\,\mathbb{E}[\text{healthy ONUs hit}]) + 0.01\,[\text{slot move}]$$

The expectation is estimated from 32 simulated futures. Hard limits come first: a test that breaks one is removed,
whatever it would teach.

```mermaid
flowchart TD
    A[Alarm raised] --> B[Start from prior beliefs]
    B --> C{Data fit the model?}
    C -- no --> Z[Escalate]
    C -- yes --> D{One ONU at 95%?}
    D -- yes --> E{Ignores commands?}
    E -- yes --> Y[Escalate with a lead]
    E -- no --> F[Confirm: switch off, then on]
    F -- agrees --> G[Name the ONU]
    F -- disagrees --> C
    D -- no --> H{No ONU at fault, 95%?}
    H -- yes --> I[Close: fibre fault or nothing]
    H -- no --> J[List tests and remove unsafe ones]
    J --> K{Any test worth its cost?}
    K -- no --> Y
    K -- yes --> L[Run the best test and update beliefs]
    L --> C
```

## 10. Fault and attacker models

**Faults** (all simulated): rogues that are continuous, periodic, random, bursty or tied to their own slot; rogues that
partly or never obey; drop and feeder faults; no fault.

**Broken assumptions**: more noise, a noisy link without a culprit, bursts from a family the model does not contain, uneven
victims, light traffic, and two faults at once.

**Attackers** see the broadcast control signals and react:

| Level | Behaviour |
|---|---|
| Quiet | stops during every test |
| Framer | stops when *another* group is disabled, so that group looks guilty |
| Framer B | the same, and ignores its own disable command |
| Mimic | hits one victim only, imitating a fault on the victim's fibre |
| Low and slow | reacts by dropping its activity close to the noise level |
| Scapegoat | designed against V1.2: never hits one innocent ONU and stops when that ONU is off |

That a rogue could see and exploit these signals is our assumption, not a documented attack.

## 11. System architecture

```mermaid
flowchart LR
    subgraph Simulator
      S1[Scenario generator] --> S2[PON simulator]
    end
    S2 -- ordinary traffic --> AL[Alarm: threshold rule or learned model]
    AL -- something is wrong --> ENG
    subgraph RogueTrace V1.2
      ENG[Belief engine] --> PL[Planner]
      PL --> SAFE[Hard safety limits]
      ENG --> FIT[Model-fit check]
      ENG --> STOP[Stopping and confirmation]
    end
    SAFE --> ENV[Shared environment: permitted actions and budgets]
    BASE[Baselines and earlier versions] --> ENV
    ENV -- test --> S2
    S2 -- who was hit, stray light --> ENV
    ENV -- observations only --> ENG
    STOP --> OUT[Verdict, lead and log]
    OUT --> EV[Evaluation]
    OUT --> UI[Dashboard]
```

The true cause never crosses into the method. It is read only for scoring.

```mermaid
sequenceDiagram
    participant O as OLT (simulated)
    participant A as Alarm
    participant E as Belief engine
    participant P as Planner
    participant S as Safety limits
    O->>A: ordinary traffic, window by window
    A->>E: interference detected
    loop until decided or out of budget
        E->>P: current beliefs
        P->>S: candidate tests
        S->>P: permitted tests
        P->>O: best test
        O->>E: victims and stray light
        E->>E: update beliefs, check model fit
    end
    E->>O: switch suspect off
    O->>E: interference stops?
    E->>O: switch suspect on
    O->>E: interference returns?
    E-->>A: name the ONU, or escalate
```

## 12. Diagnostic test library

| Test | Takes off the air | What it separates |
|---|---|---|
| Watch | nobody | which ONUs are ever hit |
| Slot move: reverse order | nobody | a rogue overrunning its slot from a drop fault |
| Slot move: gaps after suspects | nobody | the same, by making the overrun visible |
| Pause grants | the chosen group | faults that need a grant from rogues that do not |
| Disable | the chosen group | obedient rogues in the group from everything else |
| Silent window | everyone, 2 to 4 s | rogues (light on dark fibre) from fibre faults |

Slot moves cost no service in our simulator. We do not claim that every OLT offers this control, or that it is free of side effects.

## 13. Machine-learning anomaly detection

The alarm decides *whether* to investigate. It never names an ONU. We compared the threshold rule (at least 6 bad windows in the last
20) with logistic regression, a random forest, an Isolation Forest [16] and a one-class support vector machine [17].

- **Input**: nine features of the last 20 windows of ordinary traffic, such as error rate, longest bad run and how evenly victims are spread.
- **No leakage**: training, development and test use different scenarios and seeds; 9 of 16 scenario types appear only in the test.
- **Fair setting**: every learned alarm is tuned to at most the rule's own number of false alarms on development networks.

## 14. Implementation

Python 3.11 or newer; NumPy and SciPy for the core; Streamlit, Plotly and pandas for the dashboard; scikit-learn only to retrain the
alarm; Matplotlib only for these figures; pytest for tests. The shipped alarm is a small JSON file of weights. Everything runs on one computer.

| Part | Code |
|---|---|
| Simulator, scenarios, attackers | `roguetrace/sim/` |
| V1.2 method | `roguetrace/adaptive/` |
| Earlier versions and baselines | `roguetrace/beliefs.py`, `planner.py`, `investigation.py`, `baselines.py` |
| Alarms | `roguetrace/detection.py`, `alarm.py` |
| Evaluation and statistics | `roguetrace/study.py`, `study_report.py`, `stats.py` |
| Dashboard | `roguetrace/dashboard/lab.py` |

