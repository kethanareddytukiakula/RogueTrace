"""Bayesian belief engine (proposal section 6, Feature 1).

A *hypothesis* is one possible explanation of the alarm:

    "ONU i is the rogue, it interferes in a fraction d of windows,
     and it does / does not obey commands"

plus one extra hypothesis, "no rogue" (nothing on the PON is at fault).

The engine keeps a probability for every hypothesis and updates them with
Bayes' rule after each *disable test*: switch off a group S of ONUs for k
observation windows and count how many windows still showed interference.

ONUs are numbered 1..N, as in the proposal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np
from scipy.stats import binom

# GUESS: the proposal does not fix a grid of activity rates. These four
# values span "rarely active" to "almost always active". To be tuned later.
DEFAULT_D_GRID: tuple[float, ...] = (0.1, 0.3, 0.5, 0.9)

# GUESS: prior chance that no ONU is at fault (e.g. a fibre fault).
DEFAULT_P_NO_ROGUE = 0.05

# GUESS: prior chance that a rogue ONU still obeys disable commands.
DEFAULT_P_OBEY = 0.9


@dataclass(frozen=True)
class Hypothesis:
    """One explanation. ``onu`` is None for the "no rogue" hypothesis."""

    onu: int | None
    d: float = 0.0
    obeys: bool = True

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
    """Prior: ONUs equally likely, d values equally likely, P(obey) = p_obey.

    If the space has no "no rogue" hypothesis, or no disobedient
    hypotheses, that part of the prior is dropped and the rest renormalised.
    """
    weights = np.empty(len(hyps))
    for idx, h in enumerate(hyps):
        if h.is_no_rogue:
            weights[idx] = p_no_rogue
        else:
            weights[idx] = (1.0 - p_no_rogue) * (p_obey if h.obeys else 1.0 - p_obey)
    # Within each (obeys / no-rogue) class every hypothesis gets an equal
    # share, which makes ONUs and d values equally likely.
    keys = [None if h.is_no_rogue else h.obeys for h in hyps]
    for key in set(keys):
        members = [i for i, k in enumerate(keys) if k == key]
        weights[members] /= len(members)
    return weights / weights.sum()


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
        eps: float = 0.05,
        q: float = 0.9,
        hypotheses: Sequence[Hypothesis] | None = None,
        prior: np.ndarray | None = None,
    ) -> None:
        self.n_onus = n_onus
        self.eps = eps
        self.q = q
        self.hypotheses = list(hypotheses) if hypotheses is not None else build_hypotheses(n_onus)
        p = uniform_prior(self.hypotheses) if prior is None else np.asarray(prior, float)
        if p.shape != (len(self.hypotheses),) or np.any(p < 0) or p.sum() <= 0:
            raise ValueError("prior must be a non-negative vector, one entry per hypothesis")
        self.probs = p / p.sum()

    def likelihood(self, disabled: Iterable[int], k: int, positives: int) -> np.ndarray:
        """P(positives bad windows out of k | H) for every hypothesis (binomial)."""
        group = frozenset(disabled)
        p = np.array([window_probability(h, group, self.eps, self.q) for h in self.hypotheses])
        return binom.pmf(positives, k, p)

    def update(self, disabled: Iterable[int], k: int, positives: int) -> None:
        """Bayes' rule: P(H|E) = P(E|H) P(H) / P(E)."""
        if k < 1 or not 0 <= positives <= k:
            raise ValueError("need k >= 1 and 0 <= positives <= k")
        joint = self.probs * self.likelihood(disabled, k, positives)
        evidence = joint.sum()
        if evidence <= 0:
            raise ValueError("observation is impossible under every hypothesis")
        self.probs = joint / evidence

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
