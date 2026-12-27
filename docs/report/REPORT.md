# RogueTrace: finding rogue ONUs on a passive optical network with few interruptions

Technical report, version 1.2, 26 December 2026. References and wording revised on 27 December 2026; no result changed.

> **All reported results are simulated. No real OLT, ONU or production PON network was used.** Nothing here shows readiness for production or compliance with a standard.

How to read the claims: numbers in square brackets point to published sources (section 23). Everything else is our own design, our own
assumption, or a result measured in our own simulator, and the text says which.

## 1. Abstract

On a passive optical network, one faulty customer device (a *rogue ONU*) can damage the traffic of its neighbours. Finding it is hard
because the damaged traffic belongs to innocent devices, the fault may come and go, and testing interrupts healthy customers.

RogueTrace keeps a probability for every explanation, chooses the next test by information gained minus service interrupted, obeys hard
safety limits, and names a device only after switching it off and on confirms the suspicion.

On 100 unseen seeds for each of ten core scenarios and three network sizes, in simulation:

| | 16 ONUs | 32 ONUs | 64 ONUs |
|---|---|---|---|
| Correct, V1.2 (V1.0.1) | **78.3%** (53.5%) | **75.8%** (53.4%) | **65.7%** (53.0%) |
| Wrong ONU named, V1.2 (V1.0.1) | **0.1%** (5.4%) | **0.0%** (6.3%) | **0.1%** (4.4%) |
| Interruption in healthy ONU-seconds, V1.2 (V1.0.1) | **27** (205) | **66** (288) | **67** (313) |
| Investigation time in seconds, V1.2 (V1.0.1) | 274 (**124**) | 322 (**122**) | 367 (**105**) |

The method has clear limits. On 128 ONUs it is correct in 51% of cases and finds almost no intermittent rogues. It takes 2.2 to 3.5 times as long. It practically never confirms a rogue that ignores commands. Attackers that watch the
tests make it name an innocent device in 35% to 57% of attack scenarios, far more often than the earlier versions.

"Correct" includes cases without a rogue in which nobody was accused. The stricter *right decision*, and the shares of false and inconclusive outcomes, are reported separately in section 17.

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
| Slot-order reasoning | If the errors at ONU N vanish when the gap before the next granted ONU is widened, that next ONU is transmitting too early | patent [5] |
| Dark-interval power | Measures light in gaps that should be dark and counts anomalies | patent [6] |
| Disable all, then re-enable one by one | Finds the culprit when the errors return; service-affecting and best triggered manually, according to [2] | [2] |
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
5. A stress test with six attackers that react to the investigation, one of them designed against our own method.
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

T is the length of the test in seconds. The factor $s_a$ says how hard a test is on the ONUs it takes off the air: 1 for disabling, 0.7 for pausing grants and for a silent window, 0 for watching and slot moves. λ is 1 by default.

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

One investigation, step by step. Watching rules out ONUs that get hit; the disable tests then confirm:

![Beliefs during one investigation](figures/example.png)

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
flowchart TB
    S1[Scenario generator] --> S2[PON simulator]
    S2 -- ordinary traffic --> AL[Alarm: threshold rule or learned model]
    AL -- something is wrong --> ENG
    subgraph RT[RogueTrace V1.2]
      ENG[Belief engine] --> PL[Planner] --> SAFE[Hard safety limits]
      ENG --> FIT[Model-fit check] --> STOP[Stopping and confirmation]
    end
    BASE[Baselines and earlier versions] --> ENV
    SAFE -- chosen test --> ENV[Shared environment: permitted actions, budgets]
    ENV <-- test and observations --> S2
    ENV -- who was hit, stray light --> ENG
    STOP --> OUT[Verdict, lead and log] --> EV[Evaluation and dashboard]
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

## 15. Experimental setup

**Data split.** Settings were chosen on development seeds, committed, and only then run on validation seeds.

| Purpose | Seeds |
|---|---|
| Tuning and reporting of V1 to V1.1 (historical) | 0–999, 100000–100999 |
| V1.2 development | 200000–200999 |
| V1.2 final evaluation | 300000–300999 |
| Alarm: training, development, test | 400000+, 410000+, 420000+ |

| Study | Scenarios | ONUs | Seeds per cell | Methods | Trials |
|---|---|---|---|---|---|
| Main | 23 | 16, 32, 64 | 100 | 7 | 48,300 |
| Same hard limits for all | 10 core | 16, 64 | 50 | 7 | 7,000 |
| Large network | 10 core | 128 | 40 | 5 | 2,000 |

Every method meets the same scenario with the same random draws, the same alarm and the same budgets (600 s, 30 + N tests,
20 healthy ONU-seconds per ONU). V1.2 additionally obeys its own stricter limits; the second study imposes those on everyone.

**Measures**

- *Correct*: the true rogue is named, or no ONU is named when none is at fault.
- *Right decision*: stricter; the case is also closed with the right answer. Escalating a fibre fault counts as correct but not as a right decision.
- *False identification*: a wrong ONU is named. *Inconclusive*: a rogue exists and nobody is named.
- *Disruption*: seconds of lost upstream service summed over healthy ONUs, computed by the environment in the same way for all methods.

**Statistics.** 95% Wilson intervals [19] for rates; exact McNemar tests on paired outcomes [20], adjusted with Holm's method within each study; paired
bootstrap intervals, resampled within scenario, for differences. Calibration error compares stated with observed frequency in confidence bins, as in [18]; our bins are narrower near 100%, where most conclusions fall.

**Chosen setting.** The rule was fixed before the sweep was read: among cost weights λ with at most 1% false identifications and accuracy within
2 points of the best, take the least disruptive. That gave **λ = 1**. The hard limits are policy, not tuning: at most 25% of ONUs and 16 ONUs off at once,
128 ONU-seconds per test, 10 per ONU in total.

![Accuracy and disruption against the cost weight](figures/lambda-sweep.png)

At 64 ONUs, λ = 0.5 was 4.3 points more accurate on development seeds, at 2.7 times the disruption. This is a trade an operator could reasonably make differently.

## 16. Baselines

| Method | Idea |
|---|---|
| Sequential isolation | Disable ONUs one at a time until the interference stops |
| Group testing | Disable halves and keep the half that matters |
| Timeslot correlation | Rank ONUs by how errors line up with slots, then check the top suspects |
| RogueTrace V1 | The original proposal: only "were there errors?" as evidence, rogue ONUs as the only causes besides "nothing" and a shared fault |
| RogueTrace V1.0.1 | V1 with explicit tie-breaking; the frozen reference |
| RogueTrace V1.1 | Adds drop, feeder and grant-tied causes and two more tests |

The baselines are our own implementations of generic ideas, not vendor products.

## 17. Results and statistical analysis

Full tables: [`results/v1.2/REPORT.md`](../../results/v1.2/REPORT.md).

### 17.1 Main result, core scenarios

![Share of correct, inconclusive and false results](figures/outcomes.png)

V1.2 was correct more often than every other method at every size (all adjusted p < 0.001). Against V1.0.1 the gain is
24.8 points (22.3 to 27.3) at 16 ONUs, 22.4 (20.0 to 24.8) at 32 and 12.7 (10.4 to 15.0) at 64. It named a wrong ONU 2 times in 3,000 trials.
Compared with **V1.1**, the lower false-identification rate is *not* statistically significant (adjusted p ≥ 0.18).

"Correct" flatters every careful method, because three of the ten scenarios contain no rogue. On the stricter *right decision*, V1.2 reaches 71.1%, 66.7% and 55.6%, against
36.6%, 38.0% and 34.6% for V1.0.1.

![Tests, time and disruption](figures/effort.png)

V1.2 interrupts far fewer customers: 27, 66 and 67 healthy ONU-seconds, against 205, 288 and 313 for V1.0.1. It pays in **time**: 274, 322 and 367 seconds, 2.2 to 3.5 times as long.
It runs a similar number of tests at 16 and 32 ONUs and more at 64 (10.6, 12.8 and 14.3, against 10.9, 11.7 and 11.6), but gentler and longer ones.

### 17.2 By fault type

![Correct results by scenario, core](figures/core-by-scenario.png)

*32 ONUs; the other sizes are in the result tables. Lists below give 16, 32 and 64 ONUs.*

- **Solved in simulation**: stuck-on lasers, grant-tied rogues, drop faults (100%, 96–99% and 100%). V1.0.1 blamed the customer's ONU for 20% to 47% of drop faults.
- **Better, not solved**: bursty rogues, 71%, 59% and 32% (V1.0.1: 23%, 36%, 17%); partly obedient rogues, 56%, 43% and 19%.
- **Not solved**: rogues that ignore commands, 2%, 1% and 0%. The final lead pointed to the right ONU in 79%, 42% and 1%; a lead is a hint for a person, not an identification.
- **Feeder faults** never led to an accusation, but were closed as fibre faults in only 28%, 10% and 0%; the rest were escalated.

### 17.3 When the model is wrong

![Correct results by scenario, broken assumptions](figures/mismatch-by-scenario.png)

V1.2 is still ahead of V1.0.1 at 16 and 32 ONUs (+15.6 and +11.6 points). At 64 ONUs its accuracy differs from neither V1.0.1 (+4.6, adjusted p = 0.22) nor V1.1 (+0.3, p = 1).
Its stated confidence is then too high: of the conclusions stated at 99% or more, 85% to 90% were right.

- **Two faults at once** are found in only 10% to 21%. The model-fit check notices 57% to 65% of these cases.
- **A noisy link** never led to an accusation, but V1.2 spent 541 to 582 seconds testing and closed it correctly in 5% at best.
- **Bursty feeder faults** were blamed on an ONU in 1% to 5%.

### 17.4 Attackers that watch the tests

This stress test is separate and does not enter the numbers above.

![False identification under attack](figures/attack-false-id.png)

| All six attackers | 16 ONUs | 32 ONUs | 64 ONUs |
|---|---|---|---|
| V1.2 correct / wrong ONU named | 21.5% / **35.0%** | 10.7% / **56.3%** | 3.7% / **57.3%** |
| V1.0.1 correct / wrong ONU named | 9.7% / 10.8% | 10.3% / 15.0% | 10.0% / 10.8% |
| V1.1 correct / wrong ONU named | 8.7% / 0.0% | 10.3% / 0.0% | 9.5% / 0.0% |

**V1.2 is worse than its predecessors here.** At 64 ONUs it is also significantly *less often correct* than every other method.

- *Why:* V1.2 draws strong conclusions from who is hit and from how the interference reacts to a command. These attackers control both. By going quiet whenever others are tested, an attacker supplies exactly
  the pattern that an innocent suspect would show if guilty, including during confirmation.
- *Why V1.1 is safe:* it mostly gives up. It names nobody in about 90% of these cases.
- *The check does not help:* the model-fit check fired in 10.5% of attacks at 16 ONUs and in under 2% on larger networks, because the data fit the wrong explanation well.
- *The mimic* is always closed as a drop fault on its victim's fibre, after two tests. The other methods find it in 22% to 36%.
- Sequential isolation and timeslot correlation are worse still, with 76% to 83% false identifications.

### 17.5 Calibration

![Stated against observed probability](figures/calibration.png)

On core scenarios the calibration error is 0.013, 0.020 and 0.046, against 0.127, 0.106 and 0.079 for V1.0.1. The weak spot is the middle range at 64 ONUs: conclusions stated at 61% on average were right
30% of the time. Under attack the stated probabilities mean nothing: 99.9% stated, 5% to 30% right.

### 17.6 Same hard limits for everyone

With V1.2's stricter limits imposed on all methods, V1.2 stays ahead (78.4% and 66.0% correct at 16 and 64 ONUs; V1.0.1: 46.8% and 40.6%). Group testing cannot run at all, because it needs to switch off half the
network. This shows how it depends on that freedom, not how good it is with it. At 64 ONUs, V1.2 used slightly *more* disruption than the earlier versions here (68 against 51 to 59 ONU-seconds).

### 17.7 128 ONUs

| Method, 40 seeds per scenario | Correct (95% interval) | Wrong ONU named | Healthy ONU-s lost | Time |
|---|---|---|---|---|
| V1.2 | 51.2% (46–56) | 0.0% | 36 | 346 s |
| V1.0.1 | 41.2% (37–46) | 1.5% | 117 | 65 s |
| Group testing | 46.2% (41–51) | 11.2% | 2,020 | 137 s |
| Timeslot correlation | 21.5% (18–26) | 55.0% | 256 | 365 s |
| Sequential isolation | 21.5% (18–26) | 48.2% | 350 | 397 s |

**V1.2 does not scale to intermittent rogues at this size.** Its 51% comes almost entirely from stuck-on lasers, grant-tied rogues and cases without a rogue. It found
2% of periodic, 12% of random and 0% of bursty rogues. Group testing found 48% and 40% of the first two, significantly more (adjusted p < 0.05), by switching off half the network
at a time. Overall the two do not differ significantly in correct results (+5.0 points, adjusted p = 0.06). Within 10 minutes, watching teaches too little on 128 ONUs, and the safety limits rule out large groups.

### 17.8 What each part contributes (development seeds)

![Ablation](figures/ablation.png)

| Removed | Correct, 16 / 32 ONUs | Reading |
|---|---|---|
| nothing | 76.5% / 68.7% | |
| victim-location evidence | 36.5% / 41.4% | the most important part by far; at 16 ONUs disruption also doubles |
| burst model | 73.6% / 66.8% | false identifications rise from 0% to 1.4% (16) and from 0.2% to 0.9% (32) |
| slot moves | 74.6% / 68.0% | little effect |
| model-fit check | 77.9% / 70.8% | **the check costs accuracy** and prevented few errors |

We keep the check because it is the only part that reports "none of my explanations fit"; the data do not show that it pays for itself.

**Test types alone** (seven scenarios, development seeds): with watching only, no rogue can be confirmed, because confirmation needs an intervention. Slot moves or pauses raise the share of right leads
from 79% to about 92% at 16 ONUs, entirely or mostly through drop faults (12% to 100%). Once disabling is allowed, the other tests add nothing measurable to accuracy.

**Prior beliefs**: doubling the prior for fibre faults, tripling that for disobedient rogues or raising that for bursty ones moved accuracy by less than 1 point (16 ONUs).

### 17.9 Threshold alarm against learned alarms

![Alarm comparison](figures/alarms.png)

3,150 test scenarios. Task: raise an alarm when there is interference.

| | Precision | Recall (95% interval) | False alarms | F1 | PR-AUC | Mean delay |
|---|---|---|---|---|---|---|
| Threshold rule | 99.3% | 95.9% (94.9–96.6) | 1.7% | 0.975 | 0.995 | 30.5 windows |
| Logistic regression | 99.3% | 95.3% (94.3–96.1) | 1.6% | 0.973 | 0.997 | 24.5 windows |
| Isolation forest | 98.9% | 91.4% | 2.3% | 0.950 | 0.988 | 25.7 |
| One-class SVM | 99.0% | 86.0% | 2.1% | 0.920 | 0.994 | 24.6 |
| Random forest | 99.4% | 83.8% | 1.1% | 0.909 | 0.993 | 41.3 |

- Logistic regression and the threshold rule do not differ in accuracy (adjusted p = 0.86). The learned alarm is about 6 windows faster.
- No alarm tells a rogue from a fibre fault well: 25% to 37% of non-rogue cases also raise it. That is the job of the investigation.
- The threshold rule needs no training data and can be explained in one sentence. **It stays the default.** The learned alarm is an option when speed matters.

## 18. Dashboard

Start it with `streamlit run roguetrace/dashboard/lab.py`. It runs the real code on simulated networks; nothing is a mock-up.

| Tab | Shows |
|---|---|
| Live investigation | The network, each test, how beliefs changed, why the chosen test won and why others were rejected, and the hidden truth on request |
| Compare methods | Several methods on the same case |
| Alarms | Threshold and learned alarm on the same traffic |
| Evaluation results | The tables and plots of this report, by size and scenario group |
| Run experiments | New batches with chosen seeds; export as CSV or JSON |

![Live investigation](../dashboard-v12-live.png)

![Evaluation results](../dashboard-v12-results.png)

## 19. Limitations

1. **Simulation only.** The simulator works on whole windows. It has no optical power levels, ranging, burst timing, dynamic bandwidth allocation or protocol messages.
2. **The model matches the simulator.** In the core scenarios both share the same assumptions, which favours V1.2. The mismatch scenarios measure part of that advantage; a real network may differ in ways we did not think of.
3. **We wrote the baselines**, and the attackers. A vendor's method could be better than our baselines and a real attacker worse than ours.
4. **One fault at a time.**
5. **Disobedient rogues** cannot be confirmed remotely, and on large networks not even pointed to. The mathematics is in the [model document](../v1.2-model.md), section 7.
6. **Perfect attribution.** Every damaged burst is assumed to be credited to the right ONU.
7. **Priors, costs and limits are our choices**, not operator data. The mix of scenarios is equal by design, so the averages do not predict performance in the field.
8. **Numerical reproducibility.** The same machine repeats results exactly. Another processor or library version can resolve near-ties differently.

## 20. Security, safety and deployment

**Safety**

- Hard limits apply before scoring, so no amount of information can justify an unsafe test. Each limit has its own unit tests.
- Everything that was switched off is switched on again. If anything is unclear, the outcome is an escalation, not a verdict.

**Security**

- Assume an attacker can fool this version. **Never cut off a customer automatically on its verdict.** Ask for independent physical evidence first, such as received power, ranging or unplugging the fibre.
- Real logs of an investigation would identify customers and interruptions, and would need access control. The simulator holds no personal data.

**Before any real use**

1. Replay recorded traffic from a laboratory PON, without sending commands.
2. Measure the noise rate, detection probability and burst behaviour, and compare them with our assumptions.
3. Check with the equipment vendor which tests the OLT really supports. Slot moves in particular may be missing or have side effects.
4. Run in advisory mode, where a person approves each test.

None of these steps has been done.

## 21. Future work

1. **Defend against framing**: unpredictable test times, and hypotheses for rogues that react to tests. This is the most urgent gap.
2. **Physical evidence** such as received power per burst, the only way we see to confirm disobedient rogues.
3. **Two faults at once**, and unknown noise levels.
4. **Faster decisions**: overlapping tests, or a cost weight that depends on network size.
5. **A better model-fit check**, or none: the present one does not earn its cost.
6. **A laboratory test** on real equipment.

## 22. Conclusion

In simulation, on unseen scenarios with up to 64 ONUs, using *who was hit* as evidence and charging every test for the customers it interrupts gave more correct results than all other methods and four to nine times
less disruption than our earlier versions. False accusations fell clearly against V1 and V1.0.1; against V1.1 the difference is not significant.

The price is a longer investigation. The method is weak against rogues that ignore commands, finds few intermittent rogues on 128 ONUs, and is unsafe against rogues that deceive on purpose.
It is a research prototype whose next step is recorded data from a real laboratory network.

## 23. References

Checked on 27 December 2026 against the ITU-T website, Crossref records, patent registers, arXiv, PMLR or, where a publisher's page could not be opened, a library or author's record.

1. ITU-T, *Rogue optical network unit (ONU) considerations*, G-series Supplement 49, edition 2, 09/2020, [handle.itu.int/11.1002/1000/14545](https://handle.itu.int/11.1002/1000/14545).
2. ITU-T, [flyer on G Suppl. 49](https://www.itu.int/en/ITU-T/studygroups/2022-2024/15/Documents/flyers/Flyer_ITU-T_G.Suppl.49.pdf), 2022.
3. ITU-T, *Gigabit-capable passive optical networks (G-PON): Transmission convergence layer specification*, Recommendation G.984.3, edition of 01/2014 with Amendment 1 (03/2020) and Amendment 2 (11/2025), all in force, [itu.int/rec/T-REC-G.984.3](https://www.itu.int/rec/T-REC-G.984.3).
4. ITU-T, *10-Gigabit-capable passive optical networks (XG-PON): Transmission convergence (TC) layer specification*, Recommendation G.987.3, edition 3.0, 05/2025, [handle.itu.int/11.1002/1000/16337](https://handle.itu.int/11.1002/1000/16337). Annex F, *Extended rogue ONU mitigation capabilities*, page 118; the 01/2014 edition has an annex of the same title.
5. O. Haran, *GPON rogue-ONU detection based on error counts*, US patent 7,818,648 B2, PMC-Sierra Israel, granted 19 October 2010, [patents.justia.com/patent/7818648](https://patents.justia.com/patent/7818648).
6. *Method and apparatus for detecting rogue optical network unit in passive optical network*, European patent EP 2418871 B1, published 24 April 2019, [data.epo.org/gpi/EP2418871B1](https://data.epo.org/gpi/EP2418871B1). Same family as US 8,842,990 B2 (Ericsson).
7. K. Abdelli, C. Tropschug, H. Griesser, S. Pachnicke, *Fault Monitoring in Passive Optical Networks using Machine Learning Techniques*, [arXiv:2307.03945](https://arxiv.org/abs/2307.03945), 2023.
8. I. Rish, M. Brodie, S. Ma, N. Odintsova, A. Beygelzimer, G. Grabarnik, K. Hernandez, *Adaptive diagnosis in distributed systems*, IEEE Transactions on Neural Networks 16(5), 1088–1109, 2005, [doi:10.1109/TNN.2005.853423](https://doi.org/10.1109/TNN.2005.853423).
9. D. V. Lindley, *On a Measure of the Information Provided by an Experiment*, Annals of Mathematical Statistics 27(4), 986–1005, 1956, [doi:10.1214/aoms/1177728069](https://doi.org/10.1214/aoms/1177728069).
10. K. Chaloner, I. Verdinelli, *Bayesian Experimental Design: A Review*, Statistical Science 10(3), 273–304, 1995, [doi:10.1214/ss/1177009939](https://doi.org/10.1214/ss/1177009939).
11. T. Rainforth, A. Foster, D. R. Ivanova, F. Bickford Smith, *Modern Bayesian Experimental Design*, [arXiv:2302.14545](https://arxiv.org/abs/2302.14545), 2023.
12. M. Aldridge, O. Johnson, J. Scarlett, *Group Testing: An Information Theory Perspective*, [arXiv:1902.06002](https://arxiv.org/abs/1902.06002), 2019.
13. E. N. Gilbert, *Capacity of a Burst-Noise Channel*, Bell System Technical Journal 39(5), 1253–1265, 1960, [doi:10.1002/j.1538-7305.1960.tb03959.x](https://doi.org/10.1002/j.1538-7305.1960.tb03959.x).
14. L. R. Rabiner, *A tutorial on hidden Markov models and selected applications in speech recognition*, Proceedings of the IEEE 77(2), 257–286, 1989, [doi:10.1109/5.18626](https://doi.org/10.1109/5.18626).
15. A. P. Dawid, *Present position and potential developments: Some personal views: Statistical theory: The prequential approach*, with discussion, Journal of the Royal Statistical Society, Series A (General) 147(2), 278–292, 1984, [doi:10.2307/2981683](https://doi.org/10.2307/2981683).
16. F. T. Liu, K. M. Ting, Z.-H. Zhou, *Isolation Forest*, Eighth IEEE International Conference on Data Mining, 413–422, 2008, [doi:10.1109/ICDM.2008.17](https://doi.org/10.1109/ICDM.2008.17).
17. B. Schölkopf, J. C. Platt, J. Shawe-Taylor, A. J. Smola, R. C. Williamson, *Estimating the support of a high-dimensional distribution*, Neural Computation 13(7), 1443–1471, 2001, [doi:10.1162/089976601750264965](https://doi.org/10.1162/089976601750264965).
18. C. Guo, G. Pleiss, Y. Sun, K. Q. Weinberger, *On Calibration of Modern Neural Networks*, ICML, PMLR 70, 1321–1330, 2017, [proceedings.mlr.press/v70/guo17a](https://proceedings.mlr.press/v70/guo17a.html).
19. E. B. Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, Journal of the American Statistical Association 22(158), 209–212, 1927, [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953).
20. Q. McNemar, *Note on the sampling error of the difference between correlated proportions or percentages*, Psychometrika 12(2), 153–157, 1947, [doi:10.1007/BF02295996](https://doi.org/10.1007/BF02295996).
