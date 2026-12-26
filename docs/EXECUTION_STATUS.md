# Execution status

Newest entry first. All results are simulated.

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
