"""V1.1 Stage 1: explicit model versions, and v1 preserved."""

import pytest

from roguetrace import experiments
from roguetrace.evaluation import MethodConfigs, run_trial
from roguetrace.investigation import RogueTraceConfig
from roguetrace.models import MODELS, get_model


def test_known_models_and_unknown_rejected():
    assert set(MODELS) == {"v1", "v1.1"}
    assert RogueTraceConfig().model == "v1"
    with pytest.raises(ValueError):
        RogueTraceConfig(model="v2")
    with pytest.raises(ValueError):
        get_model("V1")


@pytest.mark.parametrize("kind", ["random_intermittent", "bursty", "fibre_fault", "no_rogue"])
def test_v11_decides_exactly_like_v1_until_stage_3(kind):
    # Stages 1-2 only measure; a v1.1 run must not differ from v1 in any decision or number.
    a = run_trial(kind, 11, 16, "roguetrace", MethodConfigs(roguetrace=RogueTraceConfig(model="v1")))
    b = run_trial(kind, 11, 16, "roguetrace", MethodConfigs(roguetrace=RogueTraceConfig(model="v1.1")))
    assert a.pop("model") == "v1" and b.pop("model") == "v1.1"
    assert a == b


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
    report = (tmp_path / "REPORT.md").read_text()
    assert "Calibration by fault mechanism" in report and "Simulation-based calibration" in report
