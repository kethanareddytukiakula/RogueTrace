"""The learned alarm: features, model file, and the claims made about it."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

from roguetrace.alarm import (ALARMS, FEATURES, MIN_WINDOWS, LinearAlarm, load_alarm_model, passive_stream, run_ml_detector,
                              stream_features, threshold_scores, window_features)
from roguetrace.detection import run_detector
from roguetrace.sim import PonSimulator
from roguetrace.sim.suite import suite_scenario

ROOT = Path(__file__).resolve().parents[1]


def as_dict(victims, light):
    return dict(zip(FEATURES, window_features(np.array(victims, bool), np.array(light, bool))))


def test_features_by_hand():
    v = np.zeros((10, 4), bool)
    v[2, 1] = v[3, 1] = v[3, 2] = True
    light = np.zeros(10, bool)
    light[8] = True
    f = as_dict(v, light)
    assert f["error_rate"] == pytest.approx(0.3)
    assert f["recent_error_rate"] == pytest.approx(0.2)
    assert f["idle_light_rate"] == pytest.approx(0.1) and f["multi_victim_rate"] == pytest.approx(0.1)
    assert f["victims_per_bad_window"] == pytest.approx((1 + 2 + 0) / 3 / 4)
    assert f["top_victim_share"] == pytest.approx(2 / 3)
    assert f["longest_bad_run"] == pytest.approx(0.2) and f["repeat_rate"] == pytest.approx(1 / 3)


def test_quiet_network_has_all_zero_features():
    assert not window_features(np.zeros((20, 16), bool), np.zeros(20, bool)).any()


def test_features_do_not_depend_on_onu_numbering():
    rng = np.random.default_rng(0)
    v, light = rng.random((20, 16)) < 0.1, rng.random(20) < 0.1
    assert window_features(v, light) == pytest.approx(window_features(v[:, rng.permutation(16)], light))


def test_streams_use_only_the_past():
    v, light = passive_stream(PonSimulator(suite_scenario("bursty", 400_001, 16), run_seed=1), 60)
    full, part = stream_features(v, light), stream_features(v[:30], light[:30])
    assert full[: len(part)] == pytest.approx(part)
    assert len(full) == len(threshold_scores(v, light)) == 60 - MIN_WINDOWS + 1


def test_model_roundtrip_and_feature_check():
    m = load_alarm_model()
    assert LinearAlarm.from_json(m.to_json()) == m
    x = np.zeros(len(FEATURES))
    assert 0 <= m.probability(x)[0] < m.threshold  # silence is not an alarm
    log_odds = m.intercept + sum(m.contributions(x).values())
    assert m.probability(x)[0] == pytest.approx(1 / (1 + np.exp(-log_odds)))
    with pytest.raises(ValueError):
        LinearAlarm.from_json(m.to_json().replace("error_rate", "x", 1))


def test_online_detector_equals_the_offline_score():
    m = load_alarm_model()
    for kind in ("grant_tied", "no_rogue"):
        sc = suite_scenario(kind, 400_002, 16)
        r = run_ml_detector(PonSimulator(sc, run_seed=5))
        over = m.probability(stream_features(*passive_stream(PonSimulator(sc, run_seed=5), 200))) >= m.threshold
        assert r.alarm == over.any()
        if r.alarm:
            assert r.windows_observed == over.argmax() + MIN_WINDOWS


def test_the_threshold_alarm_stays_the_default():
    from roguetrace import study
    assert study.run_detector is run_detector and ALARMS["threshold"] is run_detector


def test_training_and_test_seeds_are_disjoint_and_away_from_the_study():
    src = (ROOT / "tools" / "v12_alarm.py").read_text(encoding="utf-8")
    splits = eval(re.search(r"SPLITS = (\{.*?\})", src).group(1))
    starts = sorted(splits.values())
    assert min(b - a for a, b in zip(starts, starts[1:])) >= 10_000 and starts[0] >= 400_000


def test_saved_report_compares_at_a_matched_false_alarm_count():
    s = json.loads((ROOT / "results/v1.2/alarm/summary.json").read_text(encoding="utf-8"))
    for task in ("interference", "rogue"):
        for r in s["tasks"][task].values():
            assert r["fpr"] == pytest.approx(r["fp"] / (r["fp"] + r["tn"]))
            assert r["recall"] == pytest.approx(r["tp"] / (r["tp"] + r["fn"]))
