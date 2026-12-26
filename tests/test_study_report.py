"""Metrics and report of the V1.2 study, on a small real run (development seeds)."""

import csv

import pytest

from roguetrace.study import DEV_SEEDS, STUDY_METHODS, V12, VALIDATION_SEEDS, run_cell
from roguetrace.study_report import build_summary, compare, load_rows, metrics, render_report


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    recs = [run_cell((k, s, 16, m)) for k in ("continuous", "drop_fault", "no_rogue", "noisy_rogue", "attack_quiet") for s in DEV_SEEDS[:2] for m in STUDY_METHODS]
    path = tmp_path_factory.mktemp("s") / "t.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(recs[0]))
        w.writeheader()
        w.writerows(recs)
    loaded = load_rows(path)
    assert [{**r} for r in loaded] == [{**r} for r in recs]  # nothing lost through the file
    return loaded


def fake(result, verdict, rogue, right, **kw):
    base = dict(result=result, verdict=verdict, rogue_onu=rogue, decision_correct=right, top_p=None, lead_correct=None, mismatch_flag=False, brier=None,
                n_tests=1, time_s=1, healthy_onu_s=1, worst_test_onu_s=1, healthy_onus_affected=1)
    return {**base, **kw}


def test_metrics_by_hand():
    m = metrics([fake("correct", "rogue", 3, True), fake("false_id", "rogue", 3, False), fake("inconclusive", "no_rogue", 3, False),
                 fake("correct", "inconclusive", None, None), fake("false_id", "rogue", None, False)])
    assert m["correct"]["k"] == 2 and m["right_decision"]["k"] == 1  # an escalated fibre fault is no right decision
    assert m["identified"]["rate"] == pytest.approx(1 / 3) and m["missed_as_no_rogue"]["rate"] == pytest.approx(1 / 3)
    assert m["falsely_accused"]["rate"] == 0.5 and m["precision"]["rate"] == pytest.approx(1 / 3)


def test_rates_add_up_and_report_renders(rows):
    s = build_summary({"main": rows})
    for sizes in s["parts"]["main"]["groups"].values():
        for m in sizes["16"].values():
            assert m["correct"]["k"] + m["false_id"]["k"] + m["inconclusive"]["k"] == m["n"]
    assert set(s["parts"]["main"]["groups"]) == {"core", "mismatch", "attack"}  # attackers are never mixed into the main numbers
    text = render_report(s)
    assert "Simulated data only" in text and "nan" not in text


def test_comparison_needs_identical_scenarios(rows):
    assert compare(rows, "sequential")["n"] == 10
    with pytest.raises(ValueError):
        compare([r for r in rows if not (r["method"] == V12 and r["kind"] == "continuous")], "sequential")


def test_seed_ranges_are_disjoint():
    assert not set(DEV_SEEDS) & set(VALIDATION_SEEDS)
    assert min(DEV_SEEDS) > 100_999


def test_weaknesses_find_both_kinds_of_defeat():
    from roguetrace.study_report import weaknesses

    def row(method, seed, result):
        return fake(result, "rogue", 3, result == "correct", method=method, seed=seed, kind="k", n_onus=16)

    rows = [row(m, s, r) for s in range(20) for m, r in ((V12, "false_id"), ("sequential", "correct"), ("group_testing", "false_id"))]
    assert [w["other"] for w in weaknesses(rows)] == ["sequential"]
    assert [w["other"] for w in weaknesses(rows, "false_id")] == ["sequential"]
