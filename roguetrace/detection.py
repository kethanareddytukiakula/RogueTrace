"""Alarm stage: notice that upstream interference is happening.

The proposal treats detection as the trigger ("interference is detected in
the simulator", section 7 step 1) and does not specify a detector. V1 uses a
plain count rule, not machine learning (ML alarm detection is future work):

    raise an alarm when at least ``m`` of the last ``W`` passively observed
    windows are errored,

with ``m`` the smallest count whose chance under background noise alone
(Binomial(W, eps)) is at most ``alpha``. This is an ASSUMPTION, chosen to be
simple and explainable.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from scipy.stats import binom

from .sim import PassiveObserve, PonSimulator


def noise_threshold(k: int, eps: float, alpha: float) -> int:
    """Smallest m with P(Binomial(k, eps) >= m) <= alpha (at least 1)."""
    if k < 1 or not 0.0 <= eps <= 1.0 or not 0.0 < alpha < 1.0:
        raise ValueError("need k >= 1, eps in [0, 1], alpha in (0, 1)")
    for m in range(1, k + 1):
        if binom.sf(m - 1, k, eps) <= alpha:
            return m
    return k + 1  # cannot be told apart from noise in k windows


@dataclass(frozen=True)
class DetectorConfig:
    window: int = 20      # W, sliding window length (GUESS)
    alpha: float = 1e-3   # false-alarm chance per check under noise (GUESS)
    horizon: int = 200    # give up after this many windows without an alarm (GUESS)


@dataclass(frozen=True)
class DetectionResult:
    alarm: bool
    windows_observed: int
    time_s: float
    threshold: int
    errored_in_window: int


def run_detector(sim: PonSimulator, eps: float, cfg: DetectorConfig = DetectorConfig()) -> DetectionResult:
    """Observe one window at a time until the alarm fires or the horizon passes."""
    m = noise_threshold(cfg.window, eps, cfg.alpha)
    recent: deque[bool] = deque(maxlen=cfg.window)
    for w in range(1, cfg.horizon + 1):
        recent.append(sim.run(PassiveObserve(1)).any_errored)
        if sum(recent) >= m:
            return DetectionResult(True, w, w * sim.scenario.window_s, m, sum(recent))
    return DetectionResult(False, cfg.horizon, cfg.horizon * sim.scenario.window_s, m, sum(recent))
