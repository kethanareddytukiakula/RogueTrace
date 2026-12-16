"""V1.1 Stage 2: calibration metrics and simulation-based calibration (SBC)."""

import math

import numpy as np
import pytest

from roguetrace.calibration import (
    SBCConfig,
    brier,
    calibration_report,
    credible_set,
    ece,
    log_loss_bits,
    reliability_bins,
    run_sbc,
)
from roguetrace.evaluation import run_trial
from roguetrace.investigation import RogueTraceConfig, make_belief


def test_scoring_rules_on_known_values():
    assert log_loss_bits([0.5, 0.25]) == (1.5, 0)
    ll, floored = log_loss_bits([0.0, 1.0])
    assert floored == 1 and ll == pytest.approx(-math.log2(1e-12) / 2)
    assert brier([1.0, 0.0, 0.5], [True, False, True]) == pytest.approx(0.25 / 3)


def test_reliability_bins_count_and_expected_misses():
    conf = [0.95, 0.95, 0.995, 0.9995, 1.0]
    hit = [True, False, True, True, True]
    rows = reliability_bins(conf, hit)
    assert [r["n"] for r in rows] == [2, 1, 1, 1]
    assert rows[0]["observed"] == 0.5 and rows[0]["misses"] == 1
    assert rows[0]["expected_misses"] == pytest.approx(0.1)
    assert rows[-1]["bin"] == "[0.99999, 1.0]"  # 1.0 lands in the last, closed bin
    assert ece(rows) == pytest.approx((2 * 0.45 + 0.005 + 0.0005 + 0) / 5)


def test_calibration_report_splits_by_mechanism():
    recs = [run_trial(k, s, 16, "roguetrace") for k in ("random_intermittent", "fibre_fault") for s in range(4)]
    recs.append(run_trial("random_intermittent", 0, 16, "sequential"))  # ignored: not RogueTrace
    rep = calibration_report(recs, covered_kinds=("random_intermittent",))
    assert rep["overall"]["trials"] == 8
    assert rep["covered"]["trials"] == rep["not_covered"]["trials"] == 4
    assert set(rep["by_kind"]) == {"random_intermittent", "fibre_fault"}
    assert rep["overall"]["p_truth_trials"] == 8  # every trial, reported or not
    for r in recs[:-1]:
        assert 0.0 <= r["p_truth"] <= 1.0
        if r["verdict"] == "rogue" and r["result"] == "correct":
            assert r["p_truth"] == pytest.approx(r["confidence"])


def test_credible_set_is_smallest_reaching_level():
    d = np.array([0.1, 0.6, 0.25, 0.05])
    assert list(credible_set(d, 0.5)) == [1]
    assert list(credible_set(d, 0.8)) == [1, 2]
    assert list(credible_set(d, 1.0)) == [1, 2, 0, 3]


def _engine(n, **kw):
    return lambda: make_belief(n, RogueTraceConfig(**kw))


def test_sbc_v1_engine_is_calibrated_on_its_own_model():
    r = run_sbc(_engine(4), SBCConfig(n_onus=4, draws=2000, mode="random", seed=1))
    for c in list(r["coverage"].values()) + [r["top_suspect"]]:
        assert abs(c["z"]) < 4, r


def test_sbc_holds_with_adaptive_planner_and_tau_stopping():
    r = run_sbc(_engine(4), SBCConfig(n_onus=4, draws=600, mode="planner", max_tests=15, seed=2))
    assert r["mean_tests"] < 15
    for c in list(r["coverage"].values()) + [r["top_suspect"]]:
        assert abs(c["z"]) < 4, r


def test_sbc_detects_a_mismatched_model():
    # Data generated with q = 0.5 and eps = 0.15, engine assumes 0.9 and 0.05: SBC must fail clearly.
    r = run_sbc(_engine(4), SBCConfig(n_onus=4, draws=1000, seed=3), make_data_engine=_engine(4, q=0.5, eps=0.15))
    assert min(c["z"] for c in r["coverage"].values()) < -4


def test_sbc_is_reproducible_and_validates_inputs():
    cfg = SBCConfig(n_onus=4, draws=50, seed=4)
    assert run_sbc(_engine(4), cfg) == run_sbc(_engine(4), cfg)
    assert math.isnan(run_sbc(_engine(4), cfg)["top_suspect"]["z"])  # too few draws for a z-score
    with pytest.raises(ValueError):
        run_sbc(_engine(4), SBCConfig(mode="other"))
    with pytest.raises(ValueError):
        run_sbc(_engine(4), cfg, make_data_engine=_engine(4, d_values=(0.5,)))
