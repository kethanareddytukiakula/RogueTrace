# Final roadmap (V1.2)

Branch `feature/roguetrace-complete-v1.2`, from `main` at `fbbf35c`. One final pull request. It is not merged without the owner's approval.

| # | Stage | What it adds | Where | Done when |
|---|---|---|---|---|
| 0 | Audit and protection | Frozen results stay byte-identical | `results/v1.0`, `results/v1.0.1`, their tests | Hash tests pass unchanged |
| 1 | Disruption as an objective | score = information - λ x cost, plus hard limits | `adaptive/safety.py`, `planner.py` | λ and limit sweeps on development seeds; setting justified |
| 2 | Stage 4: bursts | Two-state Markov activity, model-fit check | `adaptive/engine.py`, `mismatch.py` | Likelihood checked by Monte Carlo; intermittent, periodic and bursty tested apart |
| 3 | Stage 5: victim location | Likelihood of *who* was hit | `adaptive/likelihood.py` | Unit tests, 16 to 128 ONUs, written derivation |
| 4 | Stage 6: slot moves | Reordering and guard gaps as tests | `adaptive/planner.py` | Ablation against the other actions |
| 5 | Non-obedient rogues | Compliance levels; escalate with a lead | `adaptive/hypotheses.py`, `investigation.py` | Identifiability limits documented |
| 6 | Probe-aware attackers | Separate stress-test module | `sim/probe_aware.py` | Reported apart from the main result |
| 7 | Learned alarm | Compared with the threshold rule | `alarm.py`, `tools/v12_alarm.py` | Leak-free test; default only if better |
| 8 | Stage 7: evaluation | 7 methods, 23 scenarios, 16 to 128 ONUs | `study.py`, `tools/v12_evaluate.py` | Untouched validation seeds, intervals, paired tests |
| 9 | Dashboard | Live demo, results, experiments | `dashboard/lab.py` | Headless test, screenshots checked |
| 10 | Technical report | 23 sections, diagrams, plots | `docs/report/` | Every number traced to a result file |
| 11 | Final pull request | - | GitHub | Full test suite passes |

## Seeds

| Range | Use |
|---|---|
| 0 to 999 | V1 tuning |
| 100000 to 100999 | V1 and V1.1 reporting |
| 200000 to 200999 | V1.2 development: tuning, sweeps, ablations |
| 300000 to 300999 | V1.2 validation: final evaluation only |
| 400000, 410000, 420000 onwards | learned alarm: training, development, test |
| 900000 onwards | dashboard demonstrations |

## Rules kept throughout

- Frozen results are never overwritten; expected hashes are never edited.
- Tests are not weakened or skipped to pass.
- V1.2 settings are fixed before the first validation seed runs.
- Attackers never enter the headline numbers.
- Every result is labelled as simulated.
