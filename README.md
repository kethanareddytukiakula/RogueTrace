# RogueTrace

**Bayesian rogue-ONU localisation for passive optical networks: name the device that disturbs its neighbours, interrupt as few customers as possible, and say so when the evidence is not enough.**

Version 1.2.0 · Python 3.11 or newer · research prototype

> **All reported results are simulated. No real OLT, ONU or production PON network was used.**
> RogueTrace is not production-ready, does not claim compliance with any standard, and has not been validated on telecom equipment.

[Technical report (PDF)](docs/report/RogueTrace_V1.2_Final_Technical_Report.pdf) · [Report source](docs/report/REPORT.md) · [Full result tables](results/v1.2/REPORT.md) · [Demo package](demo/README.md) · [Release notes](docs/RELEASE_NOTES_v1.2.0.md)

![Dashboard, live investigation](docs/dashboard-v12-live.png)

*The V1.2 dashboard during a simulated investigation. The true cause is hidden unless you switch it on.*

## Contents

[Problem](#the-problem) · [Objectives](#objectives-and-contribution) · [Features](#key-features) · [Architecture](#pon-architecture) · [Workflow](#how-an-investigation-works) · [Method](#bayesian-inference-and-adaptive-test-selection) · [Faults and attackers](#fault-and-attacker-models) · [Alarm](#machine-learning-anomaly-detection) · [Install](#install) · [Dashboard](#run-the-dashboard) · [Experiments](#run-the-experiments) · [Tests](#run-the-tests) · [Findings](#main-findings) · [Baselines](#comparison-with-the-baselines) · [Limitations](#known-limitations) · [Safety](#safety-and-real-world-use) · [Report and demo](#report-and-demo)

## The problem

On a passive optical network (PON) many customers share one fibre. Each customer device, an optical network unit (ONU), may
transmit only in its own time slot. A **rogue ONU** transmits outside its slot and damages the traffic of others.

Finding it is hard for three reasons:

- **The victim is not the culprit.** The damaged burst belongs to a well-behaved neighbour.
- **The fault can come and go.** Silence during a test may be the test working, or chance.
- **Testing costs service.** Switching ONUs off to see what happens interrupts healthy customers.

Fibre faults can look the same, so "find the rogue" must also mean "notice when there is none".

## Objectives and contribution

**Objective:** find the rogue ONU, or show that there is none, with few false accusations and little interruption.

What this project adds, in simulation:

1. A joint probability model over rogue ONUs, drop and feeder faults and "nothing wrong", using *who was hit* as evidence.
2. A planner that trades expected information against interruption, inside hard limits that no amount of information can override.
3. A rule that an ONU is named only after an intervention confirms it; otherwise the case goes to a person with a lead.
4. A paired evaluation against six other methods, including broken assumptions and attackers, and including where V1.2 is worse.

PON protocols, slot-order reasoning and dark-interval checks are prior work; the [report](docs/report/REPORT.md) cites the sources.

## Key features

- Burst-aware Bayesian engine with victim-location evidence
- Tests: watch, move slots, pause grants, disable, silent window
- Hard safety limits per test and per investigation, plus a disruption cost
- Drop, feeder, bursty, slot-tied and partly obedient fault hypotheses
- Model-fit check, confirmation step and escalation with a lead
- Threshold alarm by default, learned alarm as an option
- Dashboard with replay, reasons for every test, method comparison and export
- Reproducible studies with fixed seeds, confidence intervals and exact paired tests

## PON architecture

```mermaid
flowchart LR
    OLT[OLT at the operator] === F[Feeder fibre] === SP{{Passive splitter}}
    SP --- D1[Drop fibre 1] --- O1[ONU 1: own slot]
    SP --- D2[Drop fibre 2] --- O2[ONU 2: hit]
    SP --- D3[Drop fibre 3] --- O3[ONU 3: rogue, transmits in the slot of ONU 2]
    SP --- DN[Drop fibre N] --- ON[ONU N: own slot]
```

Downstream, everyone receives the same light. Upstream, ONUs share one wavelength and take turns as the OLT grants. The splitter
is passive, so the OLT sees *when* light arrives, not from which branch.

## How an investigation works

```mermaid
flowchart TD
    A[Ordinary traffic] --> B[Alarm: threshold rule, or learned model]
    B --> C[Start from prior probabilities]
    C --> D[List tests and remove those above a hard limit]
    D --> E[Run the test with the best information minus cost]
    E --> F[Update the probability of every explanation]
    F --> G{Enough evidence?}
    G -- not yet --> D
    G -- one ONU at 95% --> H[Confirm: switch it off, then on]
    H -- agrees --> I[Name the ONU]
    H -- disagrees --> D
    G -- no ONU at fault --> J[Close: fibre fault or nothing wrong]
    G -- cannot be decided --> K[Escalate to a person with a lead]
```

The true cause never reaches the method. It is used only for scoring.

## Bayesian inference and adaptive test selection

Every explanation, a cause combined with an activity pattern, has a probability. After each time window it is multiplied by how well it
predicted what was seen. Activity follows a two-state Markov chain, so ten quiet windows in one quiet spell do not count as ten separate proofs.
An ONU does not collide with itself, so each victim becomes less likely to be the culprit.

The next test maximises

```
score = expected reduction of uncertainty (bits)  -  λ × cost (time + interruption of healthy ONUs)
```

The expectation comes from 32 simulated futures per test. A group test may take at most 25% of the ONUs off the air, and never more than 16. The exception is a silent window, which stops everyone for 2 to 4 seconds.
Every test is limited to 128 ONU-seconds, and a whole investigation to 10 ONU-seconds per ONU. The mathematics is in [docs/v1.2-model.md](docs/v1.2-model.md).

## Fault and attacker models

| Group | Simulated cases |
|---|---|
| Rogue ONUs | continuous, periodic, random, bursty, tied to its own grant, partly obedient, ignores commands |
| Not a rogue | drop-fibre fault, feeder fault, no fault |
| Broken assumptions | extra noise, noisy link, bursty feeder fault, heavy-tailed bursts, uneven victims, light traffic, rogue plus drop fault |
| Attackers that watch the tests | quiet, framer (two kinds), mimic of a fibre fault, low and slow, scapegoat |

The attackers are a separate stress test and never enter the main numbers. That a rogue could see and use the control signals is our assumption.

## Machine-learning anomaly detection

The alarm only decides whether to investigate. It never names an ONU. We compared a threshold rule (6 bad windows in the last 20) with logistic regression,
a random forest, an isolation forest and a one-class SVM on 3,150 test scenarios. Logistic regression was as accurate as the threshold rule (F1 0.973 against 0.975, no significant
difference) and about 6 windows faster. **The threshold rule stays the default**, because it needs no training data and is easy to explain.

## Technology

| Purpose | Used |
|---|---|
| Core | Python, NumPy, SciPy |
| Dashboard | Streamlit, Plotly, pandas |
| Retraining the alarm | scikit-learn (the trained model needs only NumPy) |
| Figures and PDF | Matplotlib; pandoc, KaTeX, Mermaid and Playwright for the PDF |
| Tests | pytest; GitHub Actions on Ubuntu and Windows with Python 3.11 and 3.13 |

## Repository structure

```
roguetrace/
  adaptive/       V1.2: hypotheses, likelihood, engine, planner, safety limits, model-fit check
  sim/            simulator, scenarios (suite.py), attackers (probe_aware.py)
  detection.py    threshold alarm (default);  alarm.py: learned alarm
  study.py        paired trials;  study_report.py, stats.py: metrics and statistics
  dashboard/      lab.py: V1.2 dashboard;  app.py: V1 dashboard
  beliefs.py, planner.py, stopping.py, investigation.py, baselines.py, models.py: V1 to V1.1 and baselines
demo/             six prepared cases, five-minute script
tests/            test suite
tools/            studies, figures, PDF printer
results/          v1.0 and v1.0.1: frozen baselines;  v1.2: this version
docs/             report, model, release notes, readiness checklist, status, changelog
```

## Install

You need Git and Python 3.11 or newer.

**Windows (PowerShell)**

```powershell
git clone --branch main https://github.com/kethanareddytukiakula/roguetrace.git
cd roguetrace
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

If PowerShell refuses to run the activation script, allow scripts for this window only with
`Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again.

**Linux**

```bash
git clone --branch main https://github.com/kethanareddytukiakula/roguetrace.git
cd roguetrace
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`pip install -e .` installs the core alone, which is enough for the terminal demo. `requirements-lock.txt` lists the versions used for the published results.

## Run the dashboard

```
streamlit run roguetrace/dashboard/lab.py
```

It opens at http://localhost:8501 and runs the real code on simulated networks.

| Tab | What it shows |
|---|---|
| Live investigation | Network, probabilities, evidence, and why each test was chosen or rejected |
| Compare methods | All seven methods on the same case |
| Alarms | Threshold and learned alarm side by side |
| Evaluation results | The committed study, by size and scenario group |
| Run experiments | New batches; export as CSV or JSON |

![Dashboard, evaluation results](docs/dashboard-v12-results.png)

## Run the experiments

A single investigation, in Python:

```python
from roguetrace.sim.suite import suite_scenario
from roguetrace.study import run_scenario

outcome, record, _ = run_scenario(suite_scenario("bursty", seed=900001, n_onus=16), "roguetrace_v12")
print(outcome.verdict, outcome.onu, outcome.reason, outcome.location_hint)
print(record["rogue_onu"], record["result"])   # the hidden truth, for checking only
```

The published study:

```
python tools/v12_evaluate.py report        # rebuild the tables from the committed trials, seconds
python tools/v12_alarm.py                  # alarm study, under a minute
python tools/v12_figures.py                # figures of the report
```

These write to `results/v1.2/` and `docs/report/figures/`. With the versions we tested they reproduce the committed files exactly, so `git status` stays clean.

```
python tools/v12_evaluate.py run --part main
```

This runs the trials themselves, and takes hours from an empty file. It resumes from `results/v1.2/trials-main.csv`, so with the committed file it finds nothing to do. To run them again, work in a copy of
the repository and move that file away first. `--seeds 1` gives a short run; the other parts are `large` (128 ONUs) and `shared` (same limits for every method).

`python tools/v12_dev.py lambda --seeds 40` repeats a development sweep (also `limits`, `ablation`, `prior`, `mismatch`, `actions`). It **overwrites** the matching files in `results/v1.2/dev/`, so use a copy here too.

`results/v1.0` and `results/v1.0.1` are frozen and must not be regenerated.

The same seed gives the same scenario and random draws for every method. The planner uses floating-point arithmetic, so another processor or NumPy build can decide a near-tie differently.

## Run the tests

```
pytest
```

About 3 to 5 minutes. Eight cases are skipped on purpose, because obeying commands has no meaning for those fault types. Two tests that expect exact V1.0 rows depend on rounding and can fail on
some machines, mainly on Windows. The frozen V1.0 has this property, it is [documented](results/v1.0/README.md), and GitHub runs the two tests as information only.

## Main findings

Simulated, 100 unseen seeds for each of ten core scenarios, so 1,000 trials per size. V1.0.1 is the frozen earlier version.

| V1.2 (V1.0.1) | 16 ONUs | 32 ONUs | 64 ONUs |
|---|---|---|---|
| Correct | **78.3%** (53.5%) | **75.8%** (53.4%) | **65.7%** (53.0%) |
| Right decision | **71.1%** (36.6%) | **66.7%** (38.0%) | **55.6%** (34.6%) |
| False identification | **0.1%** (5.4%) | **0.0%** (6.3%) | **0.1%** (4.4%) |
| Inconclusive | **21.6%** (41.1%) | **24.2%** (40.3%) | **34.2%** (42.6%) |
| Healthy ONU-seconds lost | **27** (205) | **66** (288) | **67** (313) |
| Seconds to finish | 274 (**124**) | 322 (**122**) | 367 (**105**) |

The rows measure different things and must not be mixed:

- **Correct**: the true rogue is named, or nobody is named when no ONU is at fault. This flatters careful methods, because three of the ten scenarios have no rogue.
- **Right decision**: stricter, the case is also closed with the right cause.
- **False identification**: a wrong ONU is named.
- **Inconclusive**: a rogue exists and nobody is named.
- A **lead** is a hint for a person. It counts in none of these rows.

![Correct, inconclusive and false results](docs/report/figures/outcomes.png)

## Comparison with the baselines

Same trials as above. Each cell gives 16 / 32 / 64 ONUs.

| Method | Correct % | False identification % | Healthy ONU-s lost | Seconds |
|---|---|---|---|---|
| **RogueTrace V1.2** | 78.3 / 75.8 / 65.7 | 0.1 / 0.0 / 0.1 | 27 / 66 / 67 | 274 / 322 / 367 |
| RogueTrace V1.1 | 49.6 / 52.3 / 53.8 | 1.1 / 0.1 / 0.3 | 237 / 466 / 617 | 128 / 136 / 138 |
| RogueTrace V1.0.1 | 53.5 / 53.4 / 53.0 | 5.4 / 6.3 / 4.4 | 205 / 288 / 313 | 124 / 122 / 105 |
| RogueTrace V1 | 54.6 / 53.5 / 52.9 | 4.9 / 6.2 / 4.3 | 206 / 288 / 312 | 125 / 122 / 106 |
| Sequential isolation | 42.8 / 40.8 / 29.5 | 39.3 / 45.9 / 45.6 | 176 / 280 / 326 | 231 / 337 / 376 |
| Group testing | 50.4 / 51.0 / 50.7 | 11.2 / 11.5 / 10.7 | 233 / 487 / 996 | 90 / 105 / 121 |
| Timeslot correlation | 41.9 / 41.0 / 31.2 | 41.7 / 46.0 / 50.5 | 137 / 194 / 247 | 254 / 308 / 358 |

V1.2 was correct significantly more often than every other method at each size (adjusted p < 0.001). Its false-identification rate is *not* significantly lower than that of V1.1.
The baselines are our own versions of generic ideas, not vendor products.

## Known limitations

- **Attackers that watch the tests fool it.** V1.2 named a wrong ONU in 35%, 56% and 57% of attack cases at 16, 32 and 64 ONUs; V1.0.1 in 11%, 15% and 11%, V1.1 in none. By framing, a rogue can make an innocent customer look guilty with near-certain stated probability.
- **Rogues that ignore commands** are almost never named: 2%, 1% and 0% in the main study. A command cannot confirm them.
- **128 ONUs:** 51% correct, almost entirely from stuck-on or slot-tied rogues and cases without a rogue. It finds nearly no intermittent rogues.
- **Slower:** 2.2 to 3.5 times as long as V1.0.1.
- **One fault at a time.** With two, 10% to 21% are solved.
- **The simulator shares the model's assumptions** in the core scenarios, which favours V1.2. It has no optical power, ranging, dynamic bandwidth allocation or protocol messages.
- **Slot moves and the model-fit check** add little; the check even costs some accuracy.

## Safety and real-world use

- **Never cut off a customer automatically on its verdict.** Ask for independent physical evidence first, such as received power, ranging or unplugging the fibre.
- Costs, limits and prior probabilities are laboratory choices, not operator data.
- Whether a real OLT offers each test, and with what side effects, has to be checked with its vendor.
- Before any real use: replay recorded laboratory traffic, measure the assumed rates, then run in advisory mode where a person approves each test. None of this has been done.

## Report and demo

- **Report:** [PDF](docs/report/RogueTrace_V1.2_Final_Technical_Report.pdf), written in [REPORT.md](docs/report/REPORT.md). To print it again, install pandoc, run `npm i playwright mermaid katex` in any folder, then run
  `node tools/report_pdf.js <that folder>/node_modules out.pdf`.
- **Demo:** [demo/README.md](demo/README.md) describes six cases, [demo/SCRIPT.md](demo/SCRIPT.md) is a five-minute talk.

```
python demo/run_demo.py --check             # all cases still give the documented outcome
python demo/run_demo.py --case 1            # one investigation, truth hidden
python demo/run_demo.py --case 1 --reveal   # the same, then the evaluation view
```

- **Project records:** [changelog](docs/CHANGELOG.md), [execution status](docs/EXECUTION_STATUS.md), [release readiness](docs/FINAL_RELEASE_READINESS.md), [V1 documentation](docs/v1-readme.md).
