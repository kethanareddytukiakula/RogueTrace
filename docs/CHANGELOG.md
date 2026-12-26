# Changelog

## 1.2.0 (unreleased, `feature/roguetrace-complete-v1.2`)

### Added
- `roguetrace.adaptive`: the V1.2 method. Burst-aware activity model, victim-location evidence, partial
  compliance, slot moves, look-ahead planner, hard safety limits, disruption cost, model-fit check,
  confirmation by intervention.
- `roguetrace.sim.suite`: 10 core, 7 model-mismatch and 6 attacker scenarios.
- `roguetrace.sim.probe_aware`: attackers that watch the tests. Not used by the default generator.
- `roguetrace.alarm`: learned alarm next to the threshold rule. The threshold rule stays the default.
- `roguetrace.study`, `study_report`, `stats`: paired evaluation of all methods, with intervals and exact tests.
- `roguetrace/dashboard/lab.py`: the V1.2 dashboard. The V1 dashboard is unchanged.
- Technical report `docs/report/REPORT.md` with figures; `tools/report_pdf.js` prints it.
- Test workflow for Ubuntu and Windows.
- `tools/v12_dev.py`, `v12_alarm.py`, `v12_evaluate.py`, `v12_figures.py`; results in `results/v1.2/`.
- Optional dependencies `ml` and `report`.

### Changed
- The simulator has new optional fields (partial compliance, traffic load, uneven victims, scapegoat) and a
  heavy-tailed burst pattern. With default values every earlier scenario and result is reproduced exactly.
- `Outcome` has three new optional fields.

### Fixed
- `roguetrace.compare` wrote Windows path separators into its report, and text files were written in the system's own encoding. Reports are now identical on Windows and Linux.

### Unchanged on purpose
- Models `v1`, `v1.0.1`, `v1.1`, their results and their tests.

## 1.1 (PR 2 to PR 5)
Calibration tools, the `v1.0.1` baseline with explicit tie-breaking, and drop, feeder and grant-tied hypotheses with pause and silent tests.

## 1.0.0 (PR 1)
The Ideathon proposal: belief engine, simulator, planner, baselines, evaluation and dashboard.
