# RogueTrace V1 and V1.1 (earlier documentation)

Kept as written for V1. The current README is [here](../README.md).

RogueTrace finds a rogue ONU (an Optical Network Unit that transmits when it
should not) on a Passive Optical Network. Once interference has been noticed,
it treats the search as a series of small experiments: it keeps a probability
for every explanation, runs the test expected to teach the most for the least
disruption, and reports an ONU only when the evidence is strong and a
confirmation test agrees. Otherwise it says it cannot decide and escalates.

This repository is the **V1 implementation** of the Nokia Ideathon 2026
proposal: a software simulation of one OLT port and one PON with at most one
rogue ONU. The "AI" is probabilistic reasoning and Bayesian experimental
design, not a neural network.

> **V1.1 in progress** (see [docs/v1.1-plan.md](v1.1-plan.md)). Three
> models can be chosen with `RogueTraceConfig(model=...)` or `--model`:
>
> | Model | What it is | Results |
> |---|---|---|
> | `v1` | V1.0 exactly as merged in PR 1 (tag `v1.0.0`). Breaks score ties by last-bit rounding, so a few test sequences differ between machines | `results/v1.0/` (frozen) |
> | `v1.0.1` | V1 with explicit tie-breaking (values within 1e-12 tie, lowest index wins). Same model otherwise; reproducible across numerical environments | `results/v1.0.1/` (fixed baseline for V1.1) |
> | `v1.1` | Work in progress. Stage 3: drop-fibre, feeder and grant-tied hypotheses, pause-grant and silent-window tests ([report](v1.1-stage3-report.md)) | `results/runs/v1.1/`, validation seeds in `results/runs/v1.1-validation/` |
>
> `results/v1.0.1/README.md` explains why 459 RogueTrace rows (408 of 2,100
> main-study plus 51 of 300 model-mismatch rows) differ from V1.0.
> `python -m roguetrace.compare <run A> <run B>` writes a paired comparison.

## Install

Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e ".[dev]"                 # core + pytest + dashboard dependencies
pytest                                  # full test suite
```

`pip install -e .` installs only the core (NumPy, SciPy). `pip install -e ".[dashboard]"`
adds Streamlit, Plotly and pandas for the dashboard.

## Quick start

```python
from roguetrace.sim import PonSimulator, generate_scenario
from roguetrace.detection import run_detector
from roguetrace.environment import SimEnvironment
from roguetrace.investigation import run_roguetrace

scenario = generate_scenario("random_intermittent", seed=100000, n_onus=16)
sim = PonSimulator(scenario, run_seed=100000)
alarm = run_detector(sim, eps=0.05)               # 1. interference detected
outcome = run_roguetrace(SimEnvironment(sim))     # 2-6. investigate
print(alarm.alarm, outcome.verdict, outcome.onu, outcome.reason, outcome.n_tests)
print(scenario.rogue_onu)                         # hidden truth, for checking only
```

Run the experiments (about 5 minutes on 4 cores) and open the dashboard:

```bash
python -m roguetrace.experiments --model v1 --processes 4   # writes results/runs/v1
streamlit run roguetrace/dashboard/app.py
```

The dashboard opens at http://localhost:8501.

## Architecture

```
 scenario generator ──► PON simulator ◄── test action ──┐
   (hidden truth)       (window level)                  │
                             │ observations only        │
                             ▼                          │
                      alarm stage ──► method ───────────┘
                                       │   RogueTrace: belief engine → planner → stopping policy
                                       │   baselines:  sequential / group testing / timeslot correlation
                                       ▼
                 shared safety filter + budgets (environment.py)
                                       │
                                       ▼
                  outcome + step log ──► evaluation / dashboard
```

Every method runs through the same environment (same scenarios, same random
draws, same permitted actions and budgets), as the proposal's fairness rule
requires. Methods only ever see observations; the hidden truth is read only
for scoring.

| Module | Code | What it does |
|---|---|---|
| 1. Belief engine | `roguetrace/beliefs.py` | Hypotheses (ONU × activity rate d × obeys / ignores, plus "no rogue"), the proposal's disable-test likelihood, binomial counts, log-space Bayes update, validated inputs. [Details](belief-engine.md) |
| 2. Scenario generator | `roguetrace/sim/scenario.py`, `activity.py` | Seeded scenarios: continuous, periodic, random intermittent, bursty, non-obedient rogues; fibre faults (feeder, drop); no rogue (normal network). [Details](simulator.md) |
| 3. PON simulator | `roguetrace/sim/simulator.py`, `actions.py`, `control.py` | One PON, window-level observations, all five proposal actions: observe, silent window, slot move, pause grants, disable group. |
| Alarm stage | `roguetrace/detection.py` | "Interference is detected": raise an alarm when the errored-window count in the last 20 windows is beyond what noise explains. Not ML. |
| Environment | `roguetrace/environment.py` | Safety filter and budgets shared by every method. |
| 4. Baselines | `roguetrace/baselines.py` | Fixed-order sequential isolation with confirmation; group testing (binary splitting) with repeated windows; timeslot-correlation heuristic. |
| 5. Planner and stopping | `roguetrace/planner.py`, `stopping.py`, `investigation.py` | Greedy score = H(now) − E[H(after)] − λ·cost; τ = 0.95 plus confirmation; escalation. |
| Evaluation | `roguetrace/evaluation.py`, `experiments.py` | Tuning vs reporting seeds, 16 / 32 / 64 ONUs, proposal metrics with 95% intervals, calibration, model mismatch. |
| 6. Dashboard | `roguetrace/dashboard/` | Streamlit app on real simulator runs and saved results. |

## How RogueTrace investigates (proposal section 7)

1. Interference is detected in the simulator (alarm stage).
2. Beliefs are set to the prior.
3. The planner proposes a test and the safety filter checks it.
4. The simulator runs it and returns observations.
5. Beliefs are updated and logged.
6. The stopping policy reports, escalates or repeats.

**Planner.** Entropy over "who is responsible" (each ONU, or no rogue). For
each candidate test the planner computes the expected entropy after seeing the
result and subtracts λ × cost, where cost = 0.005 × duration (s) + 0.002 ×
expected healthy ONU-seconds interrupted. Candidates: each single suspect, the
two contiguous halves of the ranked suspect list, and passive observation, at
4, 8 or 16 windows. `PlannerConfig(score="ratio")` ranks by gain ÷ cost
instead.

**Stopping.** A suspect whose probability reaches τ = 0.95 gets a
confirmation test: disable it alone (interference should stop), then
re-enable it and watch (interference should return). It is reported only if
it is still above τ afterwards and the confirmation windows favour it by a
Bayes factor of at least 3. RogueTrace escalates when P(no rogue) ≥ 0.9
(verdict "no rogue"), P(does not obey) ≥ 0.8, beliefs stall for 8 tests, two
confirmations fail, or a budget runs out (verdict "inconclusive").

**Baselines** decide with a fixed rule: "interference present" means at least
*m* errored windows out of *k*, with *m* the smallest count that noise alone
reaches with probability ≤ α. Their *k* and α, and RogueTrace's λ and stall
length, were tuned on tuning seeds.

## Results

From `results/REPORT.md` (generated by `python -m roguetrace.experiments`;
raw rows in `results/trials.csv`). 8,400 reporting trials: 7 scenario kinds ×
3 PON sizes × 4 methods × 100 seeds (seeds 100000–100099). Tuning used seeds
0–29 at 16 ONUs. Rates in %, 95% Wilson intervals in brackets.

| N | Method | Accuracy | False ID | Inconclusive | Tests | Time to decision (s) | Healthy disrupted ONU-s |
|---|---|---|---|---|---|---|---|
| 16 | RogueTrace | 59.1 (55–63) | **4.1** (3–6) | 36.7 | 10.1 | 117 | 187 |
| 16 | Sequential isolation | 52.9 (49–57) | 34.0 (31–38) | 13.1 | 14.8 | 236 | 176 |
| 16 | Group testing | 57.6 (54–61) | 10.4 (8–13) | 32.0 | 5.7 | 91 | 231 |
| 16 | Timeslot correlation | 52.9 (49–57) | 34.6 (31–38) | 12.6 | 20.7 | 248 | 126 |
| 32 | RogueTrace | 62.3 (59–66) | **4.3** (3–6) | 33.4 | 11.2 | 117 | 266 |
| 32 | Sequential isolation | 49.3 (46–53) | 36.7 (33–40) | 14.0 | 22.0 | 352 | 288 |
| 32 | Group testing | 58.1 (54–62) | 9.4 (7–12) | 32.4 | 6.7 | 107 | 484 |
| 32 | Timeslot correlation | 48.9 (45–53) | 40.1 (37–44) | 11.0 | 25.9 | 311 | 189 |
| 64 | RogueTrace | 55.9 (52–59) | **4.4** (3–6) | 39.7 | 10.9 | 101 | 282 |
| 64 | Sequential isolation | 32.9 (29–36) | 41.3 (38–45) | 25.9 | 24.9 | 398 | 340 |
| 64 | Group testing | 55.6 (52–59) | 10.0 (8–12) | 34.4 | 7.7 | 123 | 994 |
| 64 | Timeslot correlation | 40.9 (37–45) | 42.7 (39–46) | 16.4 | 30.0 | 360 | 240 |

What the numbers say, honestly:

- **False identification is where RogueTrace clearly wins**: about 4% at every
  size, against 9–10% for group testing and 34–43% for sequential isolation
  and timeslot correlation. It pays for this with more inconclusive outcomes.
- **Accuracy** is similar to group testing at every size and higher than the
  one-at-a-time baselines, with the gap growing at 64 ONUs.
- **The proposal's hypothesis is only partly supported.** On intermittent
  rogues RogueTrace has the lowest false-identification rate, but group
  testing needs fewer tests (5.8–7.7 vs 11.7–12.3) and the one-at-a-time
  baselines disrupt fewer healthy ONU-seconds, at much higher false-ID rates.
  RogueTrace disrupts far less than group testing at 32 and 64 ONUs.
- **Alarm stage**: 95% of fault scenarios raise an alarm within about 30 s;
  1–2% false alarms on clean networks.
- **Calibration**: RogueTrace is overconfident. Reports stated at ≥ 0.999
  were right 91% of the time (Brier 0.114). Of its 90 wrong reports, 58 are
  drop fibre faults where it named the ONU behind the faulty drop (disabling
  that ONU really does clear the errors) and 31 are bursty rogues (which break
  the independent-window assumption).
- **Model mismatch** (simulator ε = 0.1, q = 0.7; methods assume 0.05 and
  0.9): RogueTrace keeps false IDs at 0–2% but accuracy drops (32% on random
  intermittent, 14% on bursty); sequential isolation and timeslot correlation
  reach 31–70% false IDs, group testing 7–17%.
- **Non-obedient rogues** are never named by RogueTrace (it escalates, as the
  proposal intends); baselines name the right ONU in at most 4% and a wrong
  one in up to 51%.

## Dashboard

```bash
pip install -e ".[dashboard]"
python -m roguetrace.experiments --out results   # once, for the results tab (already committed)
streamlit run roguetrace/dashboard/app.py
```

![Investigation view](dashboard-investigation.png)

- **Investigation**: pick N, scenario kind, seed and method in the sidebar.
  The app runs the real alarm stage and method on the simulator. Shows the
  verdict, network overview (ONU status, out-of-service ONUs, P(rogue)),
  Bayesian beliefs over time, every ONU's probability by test, the
  investigation history, and the planner's ranked candidate tests (expected
  gain, cost, score) before each test. A replay slider steps through the
  investigation. "Reveal ground truth" shows the hidden rogue.
- **Compare methods**: all four methods on the same scenario and draws.
- **Experiment results**: accuracy, false ID, inconclusive, tests,
  disruption, per-kind breakdown, alarm stage, calibration and model mismatch,
  read from `results/`. Set `ROGUETRACE_RESULTS` to read another folder.

## Assumptions (not from the proposal)

Every one is marked `GUESS` or `ASSUMPTION` in the code.

- Belief engine: d grid {0.1, 0.3, 0.5, 0.9}; P(no rogue) = 0.05 and
  P(obeys) = 0.9 before any test; ε = 0.05, q = 0.9 (the proposal's example values).
- Simulator: 1-second windows, scenario parameter ranges, emission modes and
  their damage rules, no re-ranging delay (see [docs/simulator.md](simulator.md)).
- Alarm: 20-window sliding count, false-alarm level 0.001 per check, 200-window horizon.
- Safety filter: at most half of the ONUs out of service in one test (silent
  windows excepted). Budgets: 30 + N tests, 600 s, 20 × N disrupted ONU-seconds.
- Planner: cost weights, test lengths {4, 8, 16}, suspect list (ONUs ≥ 0.1%
  and ≥ 25% of the top suspect).
- Stopping: confirmation design, Bayes factor ≥ 3, no-rogue 0.9, disobedient
  0.8, stall rule (8 tests without +0.02 confidence or −0.1 bit entropy), two
  failed confirmations.
- Evaluation: identification runs in every trial, even when the alarm did not
  fire; tuning objective = accuracy − 3 × false-ID rate − 0.001 × tests.

## Known limitations

- **Slot moves, silent windows and pause grants are simulated but not used by
  the planner.** The proposal gives a likelihood only for disable tests and
  says slot-based tests need their own likelihood tables generated in the
  simulator. V1 planner candidates are disable tests and observation; slot
  moves are used by the timeslot-correlation baseline.
- The belief model assumes independent windows and known ε and q. Bursty,
  periodic and mismatched scenarios break this and lower accuracy.
- A drop fibre fault looks exactly like an obedient rogue to disable tests,
  so about 20% of fibre-fault scenarios end with that ONU named (every
  RogueTrace false ID on fibre faults was of this kind).
- Reported confidence is too high (see calibration above).
- Results hold only inside the simulator. No OLT, ONU or field data was used,
  and whether a real OLT can safely perform each action still needs a PON expert.
- Window-level simulation only: no frame timing, ranging or burst overhead.
- At most one rogue; multiple rogues are out of V1 scope.

## Future work (outside V1)

- **Probe-aware attackers**: rogues that watch the broadcast control signals
  and go quiet during tests or frame another ONU. The simulator's
  `WindowContext` is the extension point; an experimental patch and a planned
  "RT vs RT-PA" comparison will come after V1 is reviewed.
- **ML-based alarm detection** in place of the threshold rule.
- **Frame-level SimPy simulation** with grants, ranging and burst timing.
- Likelihood tables for slot moves, silent windows and pause grants, built
  from the simulator, so the planner can use them.
- Better calibration (for example a "drop fault" hypothesis and a bursty
  activity model), multi-step lookahead, and sensitivity analysis.

## Layout

```
roguetrace/
  beliefs.py         Module 1: belief engine
  sim/               Modules 2-3: activity patterns, scenarios, actions, control state, simulator
  detection.py       alarm stage
  environment.py     safety filter, budgets, step log
  baselines.py       Module 4
  planner.py         Module 5: greedy planner and cost model
  stopping.py        Module 5: tau, confirmation, escalation
  investigation.py   Module 5: the investigation loop
  outcome.py         common result type
  evaluation.py      trials, scoring, statistics, tuning
  experiments.py     the full experiment run -> results/
  dashboard/         Module 6: data.py (no Streamlit) and app.py
tests/               unit and integration tests (tests/sim for the simulator)
results/             REPORT.md, summary.json, trials.csv from the last full run
docs/                belief-engine.md, simulator.md
```
