# RogueTrace

RogueTrace finds a **rogue ONU** on a passive optical network: a customer device that transmits when it should not and
damages other customers' traffic. It keeps a probability for every explanation, picks the test that teaches
the most for the least interruption, and names a device only after a confirmation test agrees. If it cannot tell,
it says so and hands over its best lead.

> **Everything here is a simulation.** No real network, OLT or ONU was used. Nothing here shows that the system is
> ready for production or complies with a standard.

- [Technical report](docs/report/REPORT.md) · [Results](results/v1.2/REPORT.md) · [Model and mathematics](docs/v1.2-model.md)
- [Changelog](docs/CHANGELOG.md) · [Execution status](docs/EXECUTION_STATUS.md) · [V1 documentation](docs/v1-readme.md)

<!--HEADLINE-->

## Install

Python 3.11 or newer. The commands differ only in how the environment is activated.

**Linux and macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

`pip install -e .` installs the core alone (NumPy, SciPy). Extras: `dashboard`, `ml` (only to retrain the alarm),
`report` (figures), `dev` (all of them, plus pytest). `requirements-lock.txt` lists the exact versions used for the
published results.

## Run

```bash
streamlit run roguetrace/dashboard/lab.py      # the dashboard, http://localhost:8501
pytest                                         # all tests, about 3 to 5 minutes
```

One investigation from Python:

```python
from roguetrace.sim.suite import suite_scenario
from roguetrace.study import run_scenario

outcome, record, _ = run_scenario(suite_scenario("bursty", seed=900001, n_onus=16), "roguetrace_v12")
print(outcome.verdict, outcome.onu, outcome.reason, outcome.location_hint)
print(record["rogue_onu"], record["result"])   # the hidden truth, for checking only
```

## Reproduce the results

```bash
python tools/v12_alarm.py                          # alarm study, under a minute
python tools/v12_dev.py lambda --seeds 40          # development sweeps: lambda, limits, ablation, prior, mismatch
python tools/v12_evaluate.py run --part main       # final evaluation; also: large, shared. Hours; resumes if stopped
python tools/v12_evaluate.py report                # summary.json and REPORT.md
python tools/v12_figures.py                        # figures of the report
```

The same seed gives the same scenario and the same random draws for every method. V1.2's look-ahead uses floating-point
arithmetic, so another processor or NumPy build can take a different path in near-ties.

## Layout

```
roguetrace/
  sim/            simulator, scenarios (suite.py), attackers (probe_aware.py)
  adaptive/       V1.2: hypotheses, likelihood, belief engine, planner, safety limits, model-fit check
  alarm.py        learned alarm;  detection.py: threshold alarm (default)
  study.py        paired trials of all methods;  study_report.py, stats.py: metrics and tests
  dashboard/      lab.py: V1.2 dashboard;  app.py: V1 dashboard
  beliefs.py, planner.py, stopping.py, investigation.py, baselines.py, models.py: V1 to V1.1 and baselines
tools/            v12_*.py: studies and figures
results/          v1.0, v1.0.1: frozen;  v1.2: this version
docs/             report, model, roadmap, status, changelog
```

## Limits worth knowing

- A rogue that ignores disable commands can be pointed to, but not confirmed, from a distance.
- An attacker that watches the tests can make an innocent device look guilty.
- At most one fault at a time is modelled.
- Costs, limits and prior probabilities are choices for a laboratory study, not operator data.
