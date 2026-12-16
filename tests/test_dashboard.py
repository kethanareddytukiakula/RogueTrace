"""Module 6: dashboard data layer and a headless run of the Streamlit app."""

from pathlib import Path

import pytest

from roguetrace import experiments
from roguetrace.dashboard.data import belief_at, load_summary, onu_status, ranked_candidates, run_case


def test_run_case_matches_the_evaluation_trial():
    from roguetrace.evaluation import run_trial

    case = run_case("random_intermittent", 3, 16, "roguetrace")
    rec = run_trial("random_intermittent", 3, 16, "roguetrace")
    assert (case.outcome.verdict, case.outcome.onu, case.outcome.n_tests) == (rec["verdict"], rec["named_onu"], rec["n_tests"])


def test_replayed_beliefs_match_the_logged_history():
    case = run_case("bursty", 2, 16, "roguetrace")
    for step in (0, 1, case.outcome.n_tests):
        b = belief_at(case, step)
        assert b.culprit_distribution() == pytest.approx(case.outcome.belief_history[step])


def test_planner_view_and_onu_status():
    case = run_case("continuous", 1, 8, "roguetrace")
    cands = ranked_candidates(case, 0)
    assert cands and cands[0].score >= cands[-1].score
    first = case.outcome.steps[0]
    assert cands[0].action.windows == first.windows
    rows = onu_status(case, 1)
    assert len(rows) == 8 and abs(sum(r["P(rogue)"] for r in rows) + case.outcome.belief_history[1][-1] - 1) < 1e-9
    assert {r["ONU"] for r in rows if r["Status"] == "disabled"} == set(first.group)


@pytest.fixture(scope="module")
def results_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("results")
    experiments.main(["--out", str(out), "--quick", "--processes", "1"])
    return out


def test_app_runs_headless_on_real_outputs(results_dir, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("ROGUETRACE_RESULTS", str(results_dir))
    assert load_summary() is not None
    app = Path(__file__).resolve().parents[1] / "roguetrace" / "dashboard" / "app.py"
    at = AppTest.from_file(str(app), default_timeout=120).run()
    assert not at.exception, at.exception
    assert any("Rogue ONU investigation" in h.value for h in at.header)
    assert any("Experiment results" in h.value for h in at.header)
    assert not any("mock" in m.value.lower() for m in at.markdown)
    # switch method and scenario and rerun
    at.sidebar.selectbox[1].set_value("sequential").run()
    assert not at.exception
    at.sidebar.selectbox[0].set_value("no_rogue").run()
    assert not at.exception
