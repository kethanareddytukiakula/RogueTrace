"""Model-mismatch check: does the data look like something the model could produce?

A posterior always sums to one, even when every hypothesis is wrong, so high
confidence alone says nothing about whether the model fits. Before each window
the engine has a full predictive distribution for the outcome. The check
compares how surprising the real outcome was with how surprising the model
expected it to be (Dawid's prequential approach):

    s_t = log P(O_t | past),   Z = sum(s_t - E[s_t]) / sqrt(sum Var[s_t]).

If the model is right, the terms are martingale differences and Z is close to
standard normal; strongly negative Z means outcomes the model considers
unlikely keep happening. E and Var are estimated from ``samples`` outcomes
drawn from the predictive distribution itself, so no extra model is needed.

Z is tracked over the whole investigation and over the last ``recent``
windows, so that a change of behaviour late on is not averaged away. The
alert threshold is set on development seeds (see docs); it is not a
theoretical significance level, because both statistics are checked after
every test.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from ..sim import Action, WindowObservation
from .engine import AdaptiveBelief
from .likelihood import WindowSetup, window_setup


@dataclass(frozen=True)
class MismatchConfig:
    enabled: bool = True
    samples: int = 48
    recent: int = 32
    threshold: float = -4.0
    min_windows: int = 16
    seed: int = 20261227


class MismatchMonitor:
    def __init__(self, cfg: MismatchConfig | None = None) -> None:
        self.cfg = cfg or MismatchConfig()
        self.excess = 0.0
        self.variance = 0.0
        self.windows = 0
        self.last: deque[tuple[float, float]] = deque(maxlen=self.cfg.recent)
        self.worst = 0.0

    def expected(self, belief: AdaptiveBelief, setup: WindowSetup) -> tuple[float, float]:
        """Mean and variance of the log predictive probability under the model itself."""
        md, sp, s = belief.model, belief.space, self.cfg.samples
        rng = np.random.default_rng([self.cfg.seed, self.windows])
        w = belief.instance_probs()
        on = (belief.weights * belief.active).sum(1)
        cum = np.cumsum(w)
        inst = np.minimum(np.searchsorted(cum, rng.random(s) * cum[-1], side="right"), len(w) - 1)
        p_vis = on[inst] / np.maximum(w[inst], 1e-300) * md.visibility(setup)[inst]
        victims, light = md.sample(setup, inst, rng.random(s) < p_vis, rng)
        e1, e0 = belief._emissions(setup, victims, light)
        logp = np.log(e1 @ on + e0 * (w - on).sum())
        return float(logp.mean()), float(logp.var(ddof=1))

    def update(self, belief: AdaptiveBelief, action: Action, observations: tuple[WindowObservation, ...]) -> None:
        """Fold ``observations`` into both the belief and the check."""
        for obs in observations:
            setup = window_setup(action, belief.space.n_onus, obs.granted)
            mean, var = self.expected(belief, setup) if self.cfg.enabled else (0.0, 0.0)
            score = belief.observe_window(setup, *belief.outcome_arrays(obs))
            if self.cfg.enabled:
                self.excess += score - mean
                self.variance += var
                self.last.append((score - mean, var))
            self.windows += 1
        self.worst = min(self.worst, self.z)

    @property
    def z(self) -> float:
        """The more negative of the overall and the recent statistic."""
        if self.windows < self.cfg.min_windows or not self.cfg.enabled:
            return 0.0
        e, v = np.sum(np.array(self.last), axis=0)
        return float(min(self.excess / max(self.variance, 1e-9) ** 0.5, e / max(float(v), 1e-9) ** 0.5))

    @property
    def flagged(self) -> bool:
        return self.z < self.cfg.threshold
