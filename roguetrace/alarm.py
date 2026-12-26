"""Alarm stage, V1.2: a machine-learning alarm next to the V1 threshold alarm.

An alarm answers one question: *does the recent traffic look wrong enough to
start an investigation?* It never names an ONU. Finding the cause is the job
of the Bayesian engine and the test planner.

Input is ordinary traffic only (no diagnostic test is run). Each window gives
the set of ONUs whose bursts arrived errored and whether light was seen while
the fibre should have been idle. :func:`window_features` turns the last
``WINDOW`` windows into numbers that do not depend on the size of the PON.
The simulator has no FEC or BIP counters and no burst timing, so no feature
pretends to use them.

The shipped model is a logistic regression stored as plain JSON
(``roguetrace/data/alarm_model.json``), so running it needs neither
scikit-learn nor unpickling. ``tools/v12_alarm.py`` trains it, compares it
with Isolation Forest, a one-class SVM and a random forest, and writes
``results/v1.2/alarm/``.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Sequence

import numpy as np

from .detection import DetectionResult, DetectorConfig, noise_threshold, run_detector
from .sim import PassiveObserve, PonSimulator

WINDOW = 20       # same look-back as the threshold alarm
MIN_WINDOWS = 5   # no alarm before this many windows
FEATURES = (
    "error_rate",         # share of windows with any interference
    "recent_error_rate",  # the same over the newer half
    "idle_light_rate",    # share of windows with light on an idle fibre
    "multi_victim_rate",  # share of windows in which two or more bursts were hit
    "victims_per_bad_window",   # as a share of the PON
    "top_victim_share",   # share of all hits taken by the most-hit ONU
    "victim_spread",      # entropy of hits over ONUs, 0 = one ONU, 1 = as even as possible
    "longest_bad_run",    # longest run of consecutive bad windows, as a share
    "repeat_rate",        # share of bad windows that directly follow a bad window
)
MODEL_PATH = Path(__file__).resolve().parent / "data" / "alarm_model.json"


def window_features(victims: np.ndarray, light: np.ndarray) -> np.ndarray:
    """Features of one look-back. ``victims``: bool [T, N]; ``light``: bool [T]."""
    t, n = victims.shape
    count = victims.sum(1)
    bad = (count > 0) | light
    k = int(bad.sum())
    hits = victims.sum(0).astype(float)
    total = hits.sum()
    spread = 0.0
    if total > 1:
        p = hits[hits > 0] / total
        spread = float(-(p * np.log(p)).sum() / np.log(min(total, n)))
    run = best = 0
    for b in bad:
        run = run + 1 if b else 0
        best = max(best, run)
    return np.array([
        k / t,
        bad[t // 2:].mean(),
        light.mean(),
        (count >= 2).mean(),
        count[bad].mean() / n if k else 0.0,
        hits.max() / total if total else 0.0,
        spread,
        best / t,
        float((bad[1:] & bad[:-1]).sum()) / k if k else 0.0,
    ])


def passive_stream(sim: PonSimulator, horizon: int) -> tuple[np.ndarray, np.ndarray]:
    """Watch ``horizon`` windows of ordinary traffic: (victims [T, N], light [T])."""
    obs = sim.run(PassiveObserve(horizon)).observations
    victims = np.zeros((horizon, sim.n_onus), bool)
    for t, o in enumerate(obs):
        victims[t, [v - 1 for v in o.errored_onus]] = True
    return victims, np.array([o.idle_light for o in obs])


def stream_features(victims: np.ndarray, light: np.ndarray, window: int = WINDOW) -> np.ndarray:
    """Features at the end of windows MIN_WINDOWS..T. Shape [T - MIN_WINDOWS + 1, features]."""
    return np.array([window_features(victims[max(0, t - window): t], light[max(0, t - window): t])
                     for t in range(MIN_WINDOWS, len(light) + 1)])


@dataclass(frozen=True)
class LinearAlarm:
    """Logistic regression on standardised features. Alarm when P >= threshold."""

    mean: tuple[float, ...]
    scale: tuple[float, ...]
    coef: tuple[float, ...]
    intercept: float
    threshold: float
    info: str = ""

    def __post_init__(self) -> None:
        if not len(self.mean) == len(self.scale) == len(self.coef) == len(FEATURES):
            raise ValueError("model does not match the feature list")

    def probability(self, features: np.ndarray) -> np.ndarray:
        z = (np.atleast_2d(features) - np.array(self.mean)) / np.array(self.scale) @ np.array(self.coef) + self.intercept
        return 1.0 / (1.0 + np.exp(-np.clip(z, -500, 500)))

    def contributions(self, features: np.ndarray) -> dict[str, float]:
        """How much each feature adds to the log-odds: the explanation of an alarm."""
        c = (np.asarray(features) - np.array(self.mean)) / np.array(self.scale) * np.array(self.coef)
        return dict(zip(FEATURES, map(float, c)))

    def to_json(self) -> str:
        return json.dumps({"features": FEATURES, **{k: getattr(self, k) for k in ("mean", "scale", "coef", "intercept", "threshold", "info")}}, indent=1)

    @classmethod
    def from_json(cls, text: str) -> "LinearAlarm":
        d = json.loads(text)
        if tuple(d.pop("features")) != FEATURES:
            raise ValueError("model was trained on a different feature list")
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in d.items()})


@lru_cache(maxsize=1)
def load_alarm_model() -> LinearAlarm:
    return LinearAlarm.from_json(MODEL_PATH.read_text(encoding="utf-8"))


def run_ml_detector(sim: PonSimulator, model: LinearAlarm | None = None, horizon: int = 200) -> DetectionResult:
    """Same contract as :func:`roguetrace.detection.run_detector`, with the learned model."""
    model = model or load_alarm_model()
    recent: deque[tuple[np.ndarray, bool]] = deque(maxlen=WINDOW)
    bad = 0
    for w in range(1, horizon + 1):
        v, light = passive_stream(sim, 1)
        recent.append((v[0], bool(light[0])))
        bad = sum(bool(a.any()) or b for a, b in recent)
        if w >= MIN_WINDOWS:
            x = window_features(np.array([a for a, _ in recent]), np.array([b for _, b in recent]))
            if model.probability(x)[0] >= model.threshold:
                return DetectionResult(True, w, w * sim.scenario.window_s, 0, bad)
    return DetectionResult(False, horizon, horizon * sim.scenario.window_s, 0, bad)


def threshold_scores(victims: np.ndarray, light: np.ndarray, window: int = WINDOW) -> np.ndarray:
    """The threshold alarm's statistic (bad windows in the look-back) at the same instants as stream_features."""
    bad = victims.any(1) | light
    return np.array([bad[max(0, t - window): t].sum() for t in range(MIN_WINDOWS, len(bad) + 1)], dtype=float)


ALARMS = {"threshold": run_detector, "ml": lambda sim, eps=0.05, cfg=DetectorConfig(): run_ml_detector(sim, horizon=cfg.horizon)}
