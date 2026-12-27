"""Integration: trials, scoring, statistics and the experiment script."""

import json

import pytest

from roguetrace import experiments
from roguetrace.evaluation import (
    METHODS,
    REPORTING_SEEDS,
    TUNING_SEEDS,
    calibration,
    mean_ci,
    run_trial,
    score,
    summarise,
    tune,
    wilson,
)
from roguetrace.outcome import Outcome


def outcome(verdict, onu):
    return Outcome("x", verdict, onu, "", 0, 0, 0, 0)


def test_scoring_rules():
    assert score(outcome("rogue", 3), 3) == "correct"
    assert score(outcome("rogue", 2), 3) == "false_id"
    assert score(outcome("no_rogue", None), 3) == "inconclusive"
    assert score(outcome("rogue", 2), None) == "false_id"
    assert score(outcome("inconclusive", None), None) == "correct"


def test_seed_ranges_are_disjoint():
    assert not set(TUNING_SEEDS) & set(REPORTING_SEEDS)
    with pytest.raises(ValueError):
        tune("sequential", {}, [REPORTING_SEEDS[0]])


@pytest.mark.parametrize("method", METHODS)
def test_trial_record_is_reproducible(method):
    a = run_trial("bursty", 5, 16, method)
    b = run_trial("bursty", 5, 16, method)
    assert a == b
    assert a["result"] in ("correct", "false_id", "inconclusive")
    assert a["alarm"] in (True, False)


def test_methods_share_the_scenario_and_alarm():
    recs = [run_trial("random_intermittent", 7, 16, m) for m in METHODS]
    assert len({(r["rogue_onu"], r["alarm"], r["detection_time_s"]) for r in recs}) == 1


def test_statistics_helpers():
    lo, hi = wilson(5, 10)
    assert lo < 0.5 < hi
    assert mean_ci([1, 2, 3])[0] == 2
    recs = [run_trial("continuous", s, 16, "roguetrace") for s in range(3)]
    s = summarise(recs)
    assert s["trials"] == 3 and s["correct_rate"] + s["false_id_rate"] + s["inconclusive_rate"] == pytest.approx(1)
    cal = calibration(recs)
    assert cal["reports"] == sum(r["verdict"] == "rogue" for r in recs)


def test_quick_experiment_writes_report(tmp_path):
    assert experiments.main(["--out", str(tmp_path), "--quick", "--processes", "1"]) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["meta"]["report_trials"] == 3 * 7 * 3 * 4
    assert set(summary["summary"]["overall"]) == {"16", "32", "64"}
    report = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "64 ONUs" in report and "Model mismatch" in report
    rows = (tmp_path / "trials.csv").read_text().splitlines()
    assert len(rows) == 1 + 3 * 7 * 3 * 4 + 3 * 3 * 4
