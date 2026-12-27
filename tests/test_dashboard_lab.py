"""V1.2 dashboard: data layer and a headless run of the app."""

import csv
import io
import json
from pathlib import Path

import pytest

from roguetrace.dashboard import lab_data as lab
from roguetrace.study import DEV_SEEDS, V12, VALIDATION_SEEDS, run_cell

APP = Path(__file__).resolve().parents[1] / "roguetrace" / "dashboard" / "lab.py"


@pytest.fixture(scope="module")
def case():
    return lab.run_lab_case(lab.named_scenario("random_intermittent", 16, lab.DEMO_SEED))


def test_live_case_equals_the_evaluation_trial(case):
    rec = run_cell(("random_intermittent", lab.DEMO_SEED, 16, V12))
    assert case.record == rec


def test_demo_seeds_are_outside_every_study_range():
    assert lab.DEMO_SEED not in DEV_SEEDS and lab.DEMO_SEED not in VALIDATION_SEEDS and lab.DEMO_SEED > 430_000


def test_diagnosis_readouts(case):
    top = lab.causes(case, case.outcome.n_tests, top=100)
    assert sum(r["probability"] for r in top) == pytest.approx(1.0)
    ch = lab.belief_change(case, 1)
    assert all(r["after"] - r["before"] == pytest.approx(r["change"]) for r in ch)
    states = lab.onu_states(case, 1)
    assert {r["ONU"] for r in states if r["Status"] != "in service"} <= set(case.outcome.steps[0].group)


def test_every_stopping_reason_has_a_plain_explanation():
    from roguetrace.adaptive.investigation import MODEL_MISMATCH
    from roguetrace.stopping import Reason

    assert {r.value for r in Reason} | {MODEL_MISMATCH} == set(lab.REASONS)


def test_every_planned_test_explains_every_candidate(case):
    for s in case.outcome.steps:
        cands = s.extra.get("candidates")
        if s.purpose != "test":
            assert not cands
            continue
        rows = lab.explain_candidates(cands, 1.0)
        assert rows[0]["Test"] == s.label and rows[0]["Reason"].startswith("CHOSEN")
        assert all(r["Reason"] for r in rows)
        assert all(r["Reason"].startswith("Not allowed") == (r["Score"] is None or bool(c["refused"])) for r, c in zip(rows, cands))


def test_custom_scenarios_have_the_requested_properties():
    for fault, what in lab.FAULT_TYPES.items():
        sc = lab.custom_scenario(fault, 3, "bursty", 0.25, 6.0, 0.5, 16, 1)
        assert (sc.rogue_onu == 3) == fault.startswith("Rogue")
        assert bool(sc.faults) == fault.startswith("Fault")
    for kind in ("random", "bursty", "periodic"):
        assert lab.make_activity(kind, 0.25, 6.0).duty == pytest.approx(0.25, abs=0.01)


def test_operator_limits_reach_the_planner():
    cfg = lab.study_config(lam=2.0, group_fraction=0.1, per_test=16.0, per_onu=2.0, max_time_s=120.0)
    out = lab.run_lab_case(lab.named_scenario("feeder_fault", 32, lab.DEMO_SEED), V12, cfg).outcome
    assert out.disrupted_onu_s <= 2.0 * 32 and out.time_s <= 120.0
    assert all(s.disrupted_onu_s <= 16.0 for s in out.steps)
    assert all(len(s.group) <= 3 for s in out.steps)


def test_alarm_traces_agree_with_the_online_alarms():
    from roguetrace.alarm import run_ml_detector
    from roguetrace.detection import run_detector
    from roguetrace.sim import PonSimulator

    sc = lab.named_scenario("bursty", 16, lab.DEMO_SEED + 1)
    tr = lab.alarm_traces(sc)
    ml = run_ml_detector(PonSimulator(sc, run_seed=sc.seed))
    th = run_detector(PonSimulator(sc, run_seed=sc.seed), 0.05)
    assert tr["ml_alarm_at"] == (ml.windows_observed if ml.alarm else None)
    assert tr["threshold_alarm_at"] == (max(th.windows_observed, 5) if th.alarm else None)


def test_exports_are_labelled_as_simulated():
    rows = list(lab.run_batch(["no_rogue"], [16], ["group_testing"], lab.DEMO_SEED, 2))
    parsed = list(csv.DictReader(io.StringIO(lab.to_csv(rows))))
    assert len(parsed) == 2 and {r["data"] for r in parsed} == {"simulated"}
    j = json.loads(lab.to_json(rows, {"seeds": 2}))
    assert j["data"] == "simulated" and j["setup"] == {"seeds": 2} and len(j["trials"]) == 2
    with pytest.raises(ValueError):
        next(lab.run_batch([], [16], ["group_testing"], 0, 1))


def test_app_runs_headless():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception, at.exception
    assert [h.value for h in at.header] == ["Live investigation", "Every method on this scenario", "Threshold alarm and learned alarm", "Evaluation results", "Run experiments"]
    assert any("Simulated data" in c.value for c in at.sidebar.caption)
    boxes = {b.label: b for b in at.sidebar.selectbox}
    boxes["Fault scenario"].set_value("attack_framer").run()
    assert not at.exception, at.exception
    {b.label: b for b in at.sidebar.selectbox}["Method"].set_value("sequential").run()
    assert not at.exception, at.exception
    at.sidebar.radio[0].set_value("Build my own").run()
    assert not at.exception, at.exception
    at.sidebar.toggle[0].set_value(True).run()
    assert not at.exception, at.exception
