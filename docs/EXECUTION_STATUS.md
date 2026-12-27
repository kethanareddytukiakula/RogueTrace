# Execution status

Newest entry first. All results are simulated.

## 2026-12-27, finalization of V1.2
- **Completed**: PR 6 is merged. Audit, tests and GitHub run on `main`, references, final PDF, README, demo package, release notes.
- **Status of every item**: [FINAL_RELEASE_READINESS.md](FINAL_RELEASE_READINESS.md).
- **Outstanding for the owner**: merge the finalization pull request, push the tags `v1.0.0` and `v1.2.0`, publish the release.
- **Unchanged**: method, settings and all files under `results/`.

## 2026-12-26, milestone 4: final evaluation, report and documentation
- **Completed**: validation runs (main, same limits for all, 128 ONUs), development sweeps, technical report, figures, screenshots, README.
- **Files**: `results/v1.2/`, `docs/report/`, `README.md`, `roguetrace/study_report.py`, `roguetrace/dashboard/lab.py`.
- **Tests run**: full suite, in three parallel parts: 380 passed, 8 skipped (compliance cases that do not apply to a fault type).
  On GitHub: the same on Ubuntu (Python 3.11, 3.13) and Windows (3.13). Windows with 3.11 fails one V1.0 test that depends on rounding; the owner chose to run it as information only. A normal `pytest` still runs it.
- **Results** (core, 16 / 32 / 64 ONUs): correct 78.3 / 75.8 / 65.7%, false identification 0.1 / 0.0 / 0.1%, healthy ONU-seconds lost 27 / 66 / 67.
  V1.0.1: 53.5 / 53.4 / 53.0%, 5.4 / 6.3 / 4.4%, 205 / 288 / 313.
- **Nothing was tuned on the validation seeds.** They are now used up: any further tuning needs a new range for its final test.
- **Outstanding**
  - Attackers that watch the tests make V1.2 name a wrong ONU in 35 to 57% of cases. V1.0.1: 11 to 15%.
  - Rogues that ignore commands are confirmed in at most 2% of cases.
  - On 128 ONUs it is correct in 51% of cases and finds almost no intermittent rogues.
  - Slot moves add little, and the model-fit check costs some accuracy.
  - V1.2 takes 2.2 to 3.5 times as long.
  - The tag `v1.0.0` must be pushed by the owner. The default branch on GitHub is not `main`.
- **Next**: owner reviews the pull request. Nothing is merged without that.

## 2026-12-26, milestone 3: configuration frozen before validation
- **Rule, written before the sweep was read**: among cost weights with at most 1% false IDs and accuracy within 2 points of
  the best (mean of 16 and 64 ONUs), take the one with the least disruption.
- **Result** (`results/v1.2/dev/lambda.md`, 4,800 trials, seeds 200300 to 200339): no false ID at any weight.

  | λ | 0 | 0.25 | 0.5 | 1 | 2 | 4 |
  |---|---|---|---|---|---|---|
  | Correct %, mean of both sizes | 66.6 | 70.4 | **73.2** | 72.0 | 70.9 | 68.8 |
  | Healthy ONU-s, mean of both sizes | 199 | 159 | 110 | **47** | 23 | 11 |

- **Decision**: λ = 1 (already the default, so no code change). At 64 ONUs λ = 0.5 is 4.3 points more accurate at 2.7 times the
  disruption; an operator who prefers that can choose it.
- **Hard limits** are policy, not tuning: they stay at 25% of ONUs, 16 ONUs, 128 ONU-s per test and 10 ONU-s per ONU,
  whatever the sensitivity sweeps show. The ablation, limits, prior, mismatch and test-type runs are reported, not used for selection.
- **Next**: final evaluation on seeds 300000 onwards with this commit.

## 2026-12-26, milestone 2: dashboard and evaluation tools
- **Completed**: V1.2 dashboard, evaluation runner, report generator.
- **Files**: `roguetrace/dashboard/lab.py`, `lab_data.py`, `roguetrace/study_report.py`, `tools/v12_evaluate.py`, their tests.
- **Tests run**: `tests/test_dashboard_lab.py`, `tests/test_study_report.py`: 14 passed.
- **Outstanding**: development sweeps still running; the results tab is empty until the final evaluation is done.
- **Next**: read the λ sweep, fix the configuration, then run the validation seeds.

## 2026-12-26, milestone 1: V1.2 method and learned alarm
- **Completed**: stages 0 to 7 of the roadmap as code, with tests.
- **Files**: `roguetrace/adaptive/`, `roguetrace/sim/` (additions), `roguetrace/alarm.py`, `study.py`, `stats.py`, `tools/`.
- **Tests run**: full suite in three parallel parts: 365 passed, 8 skipped (compliance cases that do not apply to a fault type).
- **Results**: at the threshold rule's own false-alarm count, the logistic alarm is no more accurate (F1 0.973 against
  0.975, adjusted p = 0.86) but fires about 6 windows sooner. The threshold rule stays the default.
- **Outstanding**: non-obedient rogues cannot be confirmed by design; framing attackers can cause false identifications.
- **Next**: tune on development seeds.
