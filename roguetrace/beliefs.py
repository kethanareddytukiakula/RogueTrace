"""Bayesian belief engine (proposal section 6, Feature 1).

A *hypothesis* is one possible explanation of the alarm:

    "ONU i is the rogue, it interferes in a fraction d of windows,
     and it does / does not obey commands"

plus one extra hypothesis, "no rogue" (nothing on the PON is at fault).

The engine keeps a probability for every hypothesis and updates them with
Bayes' rule after each *disable test*: switch off a group S of ONUs for k
observation windows and count how many windows still showed interference.

Beliefs are stored as log-probabilities so that long runs of evidence, or a
single test with many windows, cannot underflow to zero.

ONUs are numbered 1..N, as in the proposal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral, Real
from typing import Iterable, Sequence

import numpy as np
from scipy.special import logsumexp
from scipy.stats import binom

# ---- implementation assumptions (NOT given in the proposal) ---------------
# GUESS: grid of activity rates d. Spans "rarely active" to "almost always".
DEFAULT_D_GRID: tuple[float, ...] = (0.1, 0.3, 0.5, 0.9)
# GUESS: prior chance that no ONU is at fault (e.g. a fibre fault).
DEFAULT_P_NO_ROGUE = 0.05
# GUESS: prior chance that a rogue ONU still obeys disable commands.
DEFAULT_P_OBEY = 0.9
# Defaults for eps and q are the proposal's worked-example values.
DEFAULT_EPS = 0.05
DEFAULT_Q = 0.9


# ---- validation helpers -----------------------------------------------------
def _check_int(name: str, value: object, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(value)


def _check_unit(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number in [0, 1], got {value!r}")
    return float(value)


@dataclass(frozen=True)
class Hypothesis:
    """One explanation. ``onu`` is None for the "no rogue" hypothesis."""

    onu: int | None
    d: float = 0.0
    obeys: bool = True

    def __post_init__(self) -> None:
        if self.onu is None:
            if self.d != 0.0 or not self.obeys:
                raise ValueError("the 'no rogue' hypothesis must have d = 0 and obeys = True")
            return
        _check_int("hypothesis ONU id", self.onu, 1)
        _check_unit("activity rate d", self.d)

    @property
    def is_no_rogue(self) -> bool:
        return self.onu is None


def build_hypotheses(
    n_onus: int,
    d_values: Sequence[float] = DEFAULT_D_GRID,
    include_disobedient: bool = True,
    include_no_rogue: bool = True,
) -> list[Hypothesis]:
    """Every (ONU, d, obeys) combination, plus "no rogue" if asked."""
    n_onus = _check_int("n_onus", n_onus, 1)
    d_values = [_check_unit("activity rate d", d) for d in d_values]
    if not d_values or len(set(d_values)) != len(d_values):
        raise ValueError("d_values must be non-empty and contain no duplicates")
    obey_values = (True, False) if include_disobedient else (True,)
    hyps = [
        Hypothesis(onu, d, obeys)
        for onu in range(1, n_onus + 1)
        for d in d_values
        for obeys in obey_values
    ]
    if include_no_rogue:
        hyps.append(Hypothesis(None))
    return hyps


def uniform_prior(
    hyps: Sequence[Hypothesis],
    p_no_rogue: float = DEFAULT_P_NO_ROGUE,
    p_obey: float = DEFAULT_P_OBEY,
) -> np.ndarray:
    """Prior: P(no rogue) = p_no_rogue, P(obeys | rogue) = p_obey, and equal
    shares within each class (so ONUs and d values are equally likely).

    A class that is absent from ``hyps`` hands its mass to the classes that
    are present: without a "no rogue" hypothesis all mass goes to rogues;
    with only obedient (or only disobedient) rogues, obedience is known.
    """
    p_no_rogue = _check_unit("p_no_rogue", p_no_rogue)
    p_obey = _check_unit("p_obey", p_obey)
    if not hyps:
        raise ValueError("need at least one hypothesis")
    classes = [None if h.is_no_rogue else h.obeys for h in hyps]
    present = set(classes)
    has_rogue = bool(present - {None})

    mass_none = (p_no_rogue if has_rogue else 1.0) if None in present else 0.0
    mass_rogue = 1.0 - mass_none
    both = {True, False} <= present
    mass = {
        None: mass_none,
        True: mass_rogue * (p_obey if both else 1.0),
        False: mass_rogue * ((1.0 - p_obey) if both else 1.0),
    }
    counts = {c: classes.count(c) for c in present}
    prior = np.array([mass[c] / counts[c] for c in classes])
    return prior / prior.sum()  # sum is 1 up to rounding; never zero


def window_probability(h: Hypothesis, disabled: frozenset[int], eps: float, q: float) -> float:
    """Chance that ONE window shows interference under hypothesis h.

    Proposal observation model for a disable test on group S:
      eps                    if no ONU is at fault
      eps                    if the rogue is in S and obeys
      1 - (1-eps)(1-d*q)     otherwise
    Passive observation is the same formula with S empty.
    """
    if h.is_no_rogue or (h.onu in disabled and h.obeys):
        return eps
    return 1.0 - (1.0 - eps) * (1.0 - h.d * q)


class BeliefEngine:
    """Probability over hypotheses, updated by disable tests."""

    def __init__(
        self,
        n_onus: int,
        eps: float = DEFAULT_EPS,
        q: float = DEFAULT_Q,
        hypotheses: Sequence[Hypothesis] | None = None,
        prior: Sequence[float] | np.ndarray | None = None,
    ) -> None:
        self.n_onus = _check_int("n_onus", n_onus, 1)
        self.eps = _check_unit("eps", eps)
        self.q = _check_unit("q", q)
        hyps = build_hypotheses(n_onus) if hypotheses is None else list(hypotheses)
        if not hyps:
            raise ValueError("need at least one hypothesis")
        for h in hyps:
            if not isinstance(h, Hypothesis):
                raise ValueError(f"not a Hypothesis: {h!r}")
            if not h.is_no_rogue and h.onu > self.n_onus:
                raise ValueError(f"hypothesis ONU id {h.onu} is outside 1..{self.n_onus}")
        if len(set(hyps)) != len(hyps):
            raise ValueError("hypotheses contain duplicates")
        self.hypotheses = hyps

        p = uniform_prior(hyps) if prior is None else np.asarray(prior, dtype=float)
        if p.shape != (len(hyps),) or not np.all(np.isfinite(p)) or np.any(p < 0) or p.sum() <= 0:
            raise ValueError("prior must be finite, non-negative, not all zero, one entry per hypothesis")
        with np.errstate(divide="ignore"):  # log(0) = -inf: that hypothesis is ruled out
            self.log_probs = np.log(p) - math.log(p.sum())

    @property
    def probs(self) -> np.ndarray:
        return np.exp(self.log_probs)

    def _check_test(self, disabled: Iterable[int], k: int, positives: int) -> frozenset[int]:
        k = _check_int("k", k, 1)
        positives = _check_int("positives", positives, 0)
        if positives > k:
            raise ValueError(f"positives ({positives}) cannot exceed k ({k})")
        group = frozenset(disabled)
        for onu in group:
            _check_int("disabled ONU id", onu, 1)
            if onu > self.n_onus:
                raise ValueError(f"disabled ONU id {onu} is outside 1..{self.n_onus}")
        return group

    def log_likelihood(self, disabled: Iterable[int], k: int, positives: int) -> np.ndarray:
        """log P(positives bad windows out of k | H) for every hypothesis (binomial)."""
        group = self._check_test(disabled, k, positives)
        p = np.array([window_probability(h, group, self.eps, self.q) for h in self.hypotheses])
        return binom.logpmf(positives, k, p)

    def likelihood(self, disabled: Iterable[int], k: int, positives: int) -> np.ndarray:
        """P(positives bad windows out of k | H) for every hypothesis."""
        return np.exp(self.log_likelihood(disabled, k, positives))

    def update(self, disabled: Iterable[int], k: int, positives: int) -> None:
        """Bayes' rule in log space: log P(H|E) = log P(E|H) + log P(H) - log P(E)."""
        joint = self.log_probs + self.log_likelihood(disabled, k, positives)
        log_evidence = logsumexp(joint)
        if not np.isfinite(log_evidence):
            raise ValueError("observation is impossible under every hypothesis")
        self.log_probs = joint - log_evidence

    # ---- read-outs -------------------------------------------------------
    def onu_probabilities(self) -> dict[int, float]:
        """P(ONU i is the rogue), summed over d and obedience."""
        out = {i: 0.0 for i in range(1, self.n_onus + 1)}
        for h, p in zip(self.hypotheses, self.probs):
            if not h.is_no_rogue:
                out[h.onu] += float(p)
        return out

    def p_no_rogue(self) -> float:
        return float(sum(p for h, p in zip(self.hypotheses, self.probs) if h.is_no_rogue))

    def p_disobedient(self) -> float:
        return float(
            sum(p for h, p in zip(self.hypotheses, self.probs) if not h.is_no_rogue and not h.obeys)
        )

    def entropy_bits(self) -> float:
        """Uncertainty (bits) over "who is responsible", no-rogue included."""
        dist = np.array([*self.onu_probabilities().values(), self.p_no_rogue()])
        dist = dist[dist > 0]
        return float(-(dist * np.log2(dist)).sum())
