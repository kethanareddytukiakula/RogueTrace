"""V1.1 Stage 1: explicit model versions, and v1 preserved."""

import numpy as np
import pytest

from roguetrace import experiments
from roguetrace.evaluation import MethodConfigs, run_trial
from roguetrace.investigation import RogueTraceConfig
from roguetrace.models import MODELS, get_model


def test_known_models_and_unknown_rejected():
    assert set(MODELS) == {"v1", "v1.0.1", "v1.1"}
    assert RogueTraceConfig().model == "v1"
    with pytest.raises(ValueError):
        RogueTraceConfig(model="v2")
    with pytest.raises(ValueError):
        get_model("V1")


@pytest.mark.parametrize("disabled", [(), (1,), (1, 2, 3, 4, 5, 6, 7, 8), (16,)])
def test_v11_keeps_the_v101_likelihood_for_v1_hypotheses(disabled):
    # Stage 3 adds hypotheses and tests; for the V1 hypotheses under disable/observe tests
    # the likelihood and the relative prior must stay exactly those of v1.0.1.
    from roguetrace.investigation import make_belief

    v101 = make_belief(16, RogueTraceConfig(model="v1.0.1"))
    v11 = make_belief(16, RogueTraceConfig(model="v1.1"))
    idx = [v11.hypotheses.index(h) for h in v101.hypotheses]
    assert (v11.window_probabilities(disabled)[idx] == v101.window_probabilities(disabled)).all()
    p_old, p_new = v101.probs, v11.probs[idx]
    rogue = [i for i, h in enumerate(v101.hypotheses) if h.obeys and not h.is_no_rogue]
    assert np.allclose(p_new[rogue] / p_new[rogue].sum(), p_old[rogue] / p_old[rogue].sum(), rtol=1e-12)


def test_v101_changes_only_tie_breaking():
    from roguetrace.investigation import make_belief

    v1 = make_belief(16, RogueTraceConfig(model="v1"))
    v101 = make_belief(16, RogueTraceConfig(model="v1.0.1"))
    assert v1.hypotheses == v101.hypotheses
    assert (v1.log_probs == v101.log_probs).all()
    assert (v1.window_probabilities({1, 2}) == v101.window_probabilities({1, 2})).all()
    assert v1.tie_tol == 0.0 and v101.tie_tol == get_model("v1.0.1").tie_tol == 1e-12


def test_baseline_records_carry_no_model():
    assert run_trial("continuous", 1, 16, "sequential")["model"] is None


def test_experiments_refuse_to_write_frozen_results():
    with pytest.raises(SystemExit):
        experiments.main(["--out", str(experiments.FROZEN_RESULTS), "--quick", "--processes", "1"])
    with pytest.raises(SystemExit):
        experiments.main(["--out", str(experiments.FROZEN_RESULTS / "sub"), "--quick", "--processes", "1"])


def test_experiments_record_model(tmp_path):
    import json

    assert experiments.main(["--out", str(tmp_path), "--quick", "--processes", "1", "--model", "v1.1"]) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["meta"]["model"] == "v1.1"
    assert summary["meta"]["tuned_configs"]["roguetrace"]["roguetrace"]["model"] == "v1.1"
    assert "calibration_v11" in summary["summary"] and "sbc" in summary["summary"]
    report = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "Calibration by fault mechanism" in report and "Simulation-based calibration" in report
