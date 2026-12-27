"""Paired statistics for method comparisons on identical scenarios."""

from __future__ import annotations

from typing import Sequence

import numpy as np
from scipy.stats import binomtest


def mcnemar(a: Sequence[bool], b: Sequence[bool]) -> tuple[int, int, float]:
    """Exact McNemar test for paired yes/no outcomes.

    Returns (only a, only b, two-sided p). Trials on which both agree carry no
    information about which method is better, so only the others are tested.
    """
    x, y = np.asarray(a, bool), np.asarray(b, bool)
    if x.shape != y.shape:
        raise ValueError("paired samples must have the same length")
    only_a, only_b = int((x & ~y).sum()), int((~x & y).sum())
    n = only_a + only_b
    return only_a, only_b, 1.0 if n == 0 else float(binomtest(only_a, n, 0.5).pvalue)


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm's step-down adjustment. Reject where the adjusted value is <= alpha."""
    p = np.asarray(p_values, float)
    order = np.argsort(p, kind="stable")
    adjusted = np.empty(len(p))
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        adjusted[i] = min(1.0, running)
    return adjusted.tolist()


def paired_bootstrap(a: Sequence[float], b: Sequence[float], strata: Sequence | None = None, reps: int = 5000,
                     seed: int = 0, level: float = 0.95) -> tuple[float, float, float]:
    """Mean of a - b with a percentile interval, resampling whole trials
    (within each stratum, so the scenario mix stays fixed)."""
    d = np.asarray(a, float) - np.asarray(b, float)
    if d.ndim != 1 or len(d) == 0:
        raise ValueError("need two non-empty samples of equal length")
    groups = [np.arange(len(d))] if strata is None else [np.flatnonzero(np.asarray(strata) == s) for s in sorted(set(strata))]
    rng = np.random.default_rng(seed)
    totals = np.zeros(reps)
    for g in groups:
        totals += d[g][rng.integers(0, len(g), (reps, len(g)))].sum(1)
    lo, hi = np.quantile(totals / len(d), [(1 - level) / 2, (1 + level) / 2])
    return float(d.mean()), float(lo), float(hi)
