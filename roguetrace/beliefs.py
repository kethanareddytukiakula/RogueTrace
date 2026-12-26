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


# Tie-breaking (V1.0.1). When RogueTrace ranks suspects or candidate tests,
# values closer than TIE_TOL count as tied, and ties are broken by a fixed
# order (lower ONU id, earlier candidate), never by floating-point rounding
# noise, which differs between CPUs and library builds (~1e-16 relative).
# LEGACY_TIE_TOL = 0 reproduces V1.0 exactly: only bit-identical values tie,
# so near-ties are decided by rounding, as in the frozen results/v1.0.
TIE_TOL = 1e-12
LEGACY_TIE_TOL = 0.0


def order_desc(values: Sequence[float], tol: float = TIE_TOL) -> list[int]:
    """Indices of ``values`` from largest to smallest, platform-independently.

    Values within ``tol`` of the largest value in their group are treated as
    equal and keep their index order. With exact ties this is the same as a
    stable descending sort; with rounding-level near-ties it no longer depends
    on which of two "equal" numbers came out a few ulps larger.
    """
    vals = [float(v) for v in values]
    by_value = sorted(range(len(vals)), key=lambda i: -vals[i])  # stable
    out: list[int] = []
    i = 0
    while i < len(by_value):
        lead = vals[by_value[i]]
        j = i
        while j < len(by_value) and vals[by_value[j]] >= lead - tol:
            j += 1
        out.extend(sorted(by_value[i:j]))
        i = j
    return out


# ---- validation helpers -----------------------------------------------------
def _check_int(name: str, value: object, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(value)


def _check_unit(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number in [0, 1], got {value!r}")
    return float(value)


# Mechanisms (V1.1 Stage 3). V1 has only ROGUE (plus the "no rogue" hypothesis).
ROGUE = "rogue"            # ONU emits regardless of grants (out-of-slot / stuck laser); stopped only by disable if it obeys
ROGUE_TIED = "rogue_tied"  # ONU misbehaves only while it holds a grant (e.g. overruns its own burst)
DROP = "drop"              # fault on ONU i's drop fibre: errors on i's own bursts only while i is granted; no light
FEEDER = "feeder"          # fault on the shared feeder fibre: errors on any burst while anyone is granted; no light
MECHANISMS = (ROGUE, ROGUE_TIED, DROP, FEEDER)


@dataclass(frozen=True)
class Hypothesis:
    """One explanation.

    ``onu`` is None for the "no rogue" hypothesis and for a feeder fault.
    ``d`` is the rogue's activity rate (fraction of windows it is active) for
    rogue mechanisms, and the per-window error probability ``r`` of the fault
    for DROP and FEEDER. ``obeys`` only matters for ROGUE: a grant-tied rogue
    stops whenever it has no grant, so its obedience is irrelevant (kept True).
    """

    onu: int | None
    d: float = 0.0
    obeys: bool = True
    mechanism: str = ROGUE

    def __post_init__(self) -> None:
        if self.mechanism not in MECHANISMS:
            raise ValueError(f"unknown mechanism {self.mechanism!r}")
        if self.mechanism == FEEDER:
            if self.onu is not None or not self.obeys:
                raise ValueError("a feeder fault has no ONU and obeys = True")
            _check_unit("fault error rate r", self.d)
            return
        if self.onu is None:
            if self.mechanism != ROGUE or self.d != 0.0 or not self.obeys:
                raise ValueError("the 'no rogue' hypothesis must have d = 0 and obeys = True")
            return
        _check_int("hypothesis ONU id", self.onu, 1)
        _check_unit("activity rate d", self.d)
        if self.mechanism in (ROGUE_TIED, DROP) and not self.obeys:
            raise ValueError(f"{self.mechanism} hypotheses use obeys = True (obedience is irrelevant)")

    @property
    def is_no_rogue(self) -> bool:
        """The V1 "no rogue" (nothing at fault) hypothesis."""
        return self.onu is None and self.mechanism == ROGUE

    @property
    def blames_onu(self) -> bool:
        """True if this hypothesis says an ONU device is the rogue."""
        return self.onu is not None and self.mechanism in (ROGUE, ROGUE_TIED)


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


# ---- V1.1 hypothesis space (Stage 3) ---------------------------------------------
@dataclass(frozen=True)
class ClassPrior:
    """Prior mass of each explanation class (V1.1). GUESS: none of these come from
    the proposal or from field data; they are chosen so that no class dominates
    and are reported with a sensitivity check. Within a class, every ONU and
    every rate on the grid is equally likely.

    rogue_tied / rogue_obey / rogue_disobey: rogue ONU, grant-tied / grant-independent
    obedient / grant-independent disobedient. drop / feeder: fibre faults.
    none: nothing at fault (background noise only).
    """

    none: float = 0.05
    feeder: float = 0.10
    drop: float = 0.10
    rogue_tied: float = 0.375
    rogue_obey: float = 0.3375
    rogue_disobey: float = 0.0375

    def as_dict(self) -> dict[str, float]:
        return {k: float(getattr(self, k)) for k in ("none", "feeder", "drop", "rogue_tied", "rogue_obey", "rogue_disobey")}


def _prior_class(h: Hypothesis) -> str:
    if h.is_no_rogue:
        return "none"
    if h.mechanism == FEEDER:
        return "feeder"
    if h.mechanism == DROP:
        return "drop"
    if h.mechanism == ROGUE_TIED:
        return "rogue_tied"
    return "rogue_obey" if h.obeys else "rogue_disobey"


def build_hypotheses_v11(
    n_onus: int,
    d_values: Sequence[float] = DEFAULT_D_GRID,
    r_values: Sequence[float] | None = None,
    q: float = DEFAULT_Q,
) -> list[Hypothesis]:
    """V1 hypotheses plus grant-tied rogues, drop faults and feeder faults.

    ``r_values`` (fault error rate per window) defaults to d x q for d on the
    rogue grid, so a fibre fault and a rogue with the same visible error rate
    are both on the grid (ASSUMPTION; the proposal gives no fault rates).
    """
    hyps = build_hypotheses(n_onus, d_values, include_disobedient=True, include_no_rogue=False)
    r_values = tuple(round(d * q, 12) for d in d_values) if r_values is None else tuple(r_values)
    r_values = [_check_unit("fault error rate r", r) for r in r_values]
    if not r_values or len(set(r_values)) != len(r_values):
        raise ValueError("r_values must be non-empty and contain no duplicates")
    hyps += [Hypothesis(onu, d, True, ROGUE_TIED) for onu in range(1, n_onus + 1) for d in d_values]
    hyps += [Hypothesis(onu, r, True, DROP) for onu in range(1, n_onus + 1) for r in r_values]
    hyps += [Hypothesis(None, r, True, FEEDER) for r in r_values]
    hyps.append(Hypothesis(None))
    return hyps


def class_prior(hyps: Sequence[Hypothesis], masses: ClassPrior = ClassPrior()) -> np.ndarray:
    """Prior with the given mass per class, split equally within each class.
    Classes absent from ``hyps`` hand their mass to the others (renormalised)."""
    m = masses.as_dict()
    if any(not 0.0 <= v for v in m.values()):
        raise ValueError("class masses must be non-negative")
    classes = [_prior_class(h) for h in hyps]
    counts = {c: classes.count(c) for c in set(classes)}
    prior = np.array([m[c] / counts[c] for c in classes])
    if prior.sum() <= 0:
        raise ValueError("prior has no mass on the given hypotheses")
    return prior / prior.sum()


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


def window_probability(
    h: Hypothesis,
    disabled: frozenset[int],
    eps: float,
    q: float,
    paused: frozenset[int] = frozenset(),
    silent: bool = False,
    n_onus: int | None = None,
) -> float:
    """Chance that ONE window shows interference (errored burst or idle light) under h.

    Proposal observation model for a disable test on group S (V1):
      eps                    if no ONU is at fault
      eps                    if the rogue is in S and obeys
      1 - (1-eps)(1-d*q)     otherwise
    Passive observation is the same formula with S empty.

    V1.1 Stage 3 adds pause-grant tests (group P keeps its laser enabled but
    gets no grant) and silent windows (nobody is granted). With G the granted
    ONUs (everyone not disabled or paused; nobody in a silent window):
      grant-independent rogue  as above (pause and silence do not stop it)
      grant-tied rogue         1 - (1-eps)(1-d*q) if its ONU is in G, else eps
      drop fault on ONU i      1 - (1-eps)(1-r)   if i is in G, else eps
      feeder fault             1 - (1-eps)(1-r)   if G is not empty, else eps
    Fibre faults emit no light, so they cannot show in a silent window; noise
    (eps) still can. ``n_onus`` is needed only to tell whether G is empty.
    """
    if h.is_no_rogue:
        return eps
    if h.mechanism == ROGUE:
        if h.onu in disabled and h.obeys:
            return eps
        return 1.0 - (1.0 - eps) * (1.0 - h.d * q)
    if h.mechanism == FEEDER:
        if n_onus is None:
            raise ValueError("n_onus is needed for a feeder fault")
        anyone = not silent and len(set(range(1, n_onus + 1)) - set(disabled) - set(paused)) > 0
        return 1.0 - (1.0 - eps) * (1.0 - h.d) if anyone else eps
    granted = not silent and h.onu not in disabled and h.onu not in paused
    if not granted:
        return eps
    rate = h.d * q if h.mechanism == ROGUE_TIED else h.d
    return 1.0 - (1.0 - eps) * (1.0 - rate)


class BeliefEngine:
    """Probability over hypotheses, updated by disable tests."""

    def __init__(
        self,
        n_onus: int,
        eps: float = DEFAULT_EPS,
        q: float = DEFAULT_Q,
        hypotheses: Sequence[Hypothesis] | None = None,
        prior: Sequence[float] | np.ndarray | None = None,
        tie_tol: float = LEGACY_TIE_TOL,
    ) -> None:
        self.n_onus = _check_int("n_onus", n_onus, 1)
        if not (isinstance(tie_tol, Real) and 0.0 <= tie_tol < 1e-6):
            raise ValueError("tie_tol must be in [0, 1e-6)")
        self.tie_tol = float(tie_tol)  # see TIE_TOL; 0 = V1.0 behaviour
        self.eps = _check_unit("eps", eps)
        self.q = _check_unit("q", q)
        hyps = build_hypotheses(n_onus) if hypotheses is None else list(hypotheses)
        if not hyps:
            raise ValueError("need at least one hypothesis")
        for h in hyps:
            if not isinstance(h, Hypothesis):
                raise ValueError(f"not a Hypothesis: {h!r}")
            if h.onu is not None and h.onu > self.n_onus:
                raise ValueError(f"hypothesis ONU id {h.onu} is outside 1..{self.n_onus}")
        if len(set(hyps)) != len(hyps):
            raise ValueError("hypotheses contain duplicates")
        self.hypotheses = hyps
        # Flat arrays for vectorised likelihoods.
        # _onu: the ONU a hypothesis blames (0 = no ONU device at fault: "no
        #       rogue", and in V1.1 also feeder and drop-fibre faults).
        # _loc: the ONU a hypothesis is located at (rogue or drop fault; 0 = none).
        self._onu = np.array([h.onu if h.blames_onu else 0 for h in hyps], dtype=int)
        self._loc = np.array([h.onu or 0 for h in hyps], dtype=int)
        self._d = np.array([h.d for h in hyps], dtype=float)
        self._obeys = np.array([h.obeys for h in hyps], dtype=bool)
        self._is_none = self._onu == 0
        self._mech = np.array([MECHANISMS.index(h.mechanism) for h in hyps], dtype=int)
        self._class = np.array([_prior_class(h) for h in hyps])
        # True when the V1.1 Stage 3 mechanisms are present; False keeps V1 arithmetic bit-for-bit.
        self.has_fault_hypotheses = bool(np.any(self._mech != 0))

        p = uniform_prior(hyps) if prior is None else np.asarray(prior, dtype=float)
        if p.shape != (len(hyps),) or not np.all(np.isfinite(p)) or np.any(p < 0) or p.sum() <= 0:
            raise ValueError("prior must be finite, non-negative, not all zero, one entry per hypothesis")
        with np.errstate(divide="ignore"):  # log(0) = -inf: that hypothesis is ruled out
            self.log_probs = np.log(p) - math.log(p.sum())

    @property
    def probs(self) -> np.ndarray:
        return np.exp(self.log_probs)

    def _check_counts(self, k: int, positives: int) -> None:
        k = _check_int("k", k, 1)
        positives = _check_int("positives", positives, 0)
        if positives > k:
            raise ValueError(f"positives ({positives}) cannot exceed k ({k})")

    def _check_group(self, disabled: Iterable[int]) -> frozenset[int]:
        group = frozenset(disabled)
        for onu in group:
            _check_int("disabled ONU id", onu, 1)
            if onu > self.n_onus:
                raise ValueError(f"disabled ONU id {onu} is outside 1..{self.n_onus}")
        return group

    def window_probabilities(
        self, disabled: Iterable[int], *, paused: Iterable[int] = (), silent: bool = False
    ) -> np.ndarray:
        """Per-window interference probability under every hypothesis (vectorised
        version of :func:`window_probability`).

        ``paused`` (pause-grant test) and ``silent`` (silent window) change
        nothing for V1 hypotheses: a grant-independent rogue keeps emitting
        and "no rogue" stays at eps. They matter for the V1.1 mechanisms.
        """
        group = self._check_group(disabled)
        in_group = np.isin(self._loc, list(group)) if group else np.zeros(len(self._loc), bool)
        active = 1.0 - (1.0 - self.eps) * (1.0 - self._d * self.q)
        if not self.has_fault_hypotheses:  # V1 hypotheses only: the proposal formula, unchanged
            stopped = self._is_none | (in_group & self._obeys)
            return np.where(stopped, self.eps, active)
        pgroup = self._check_group(paused)
        in_paused = np.isin(self._loc, list(pgroup)) if pgroup else np.zeros(len(self._loc), bool)
        granted = ~in_group & ~in_paused & (not silent)
        anyone_granted = (not silent) and len(set(range(1, self.n_onus + 1)) - group - pgroup) > 0
        active_fault = 1.0 - (1.0 - self.eps) * (1.0 - self._d)
        m = self._mech
        p = np.full(len(m), self.eps)
        rogue = (m == 0) & (self._loc > 0)
        p = np.where(rogue & ~(in_group & self._obeys), active, p)
        p = np.where((m == 1) & granted, active, p)
        p = np.where((m == 2) & granted, active_fault, p)
        if anyone_granted:
            p = np.where(m == 3, active_fault, p)
        return p

    def log_likelihood(
        self, disabled: Iterable[int], k: int, positives: int, *, paused: Iterable[int] = (), silent: bool = False
    ) -> np.ndarray:
        """log P(positives bad windows out of k | H) for every hypothesis (binomial)."""
        self._check_counts(k, positives)
        return binom.logpmf(positives, k, self.window_probabilities(disabled, paused=paused, silent=silent))

    def outcome_matrix(
        self, disabled: Iterable[int], k: int, *, paused: Iterable[int] = (), silent: bool = False
    ) -> np.ndarray:
        """P(x bad windows | H) for x = 0..k (rows) and every hypothesis (columns)."""
        k = _check_int("k", k, 1)
        p = self.window_probabilities(disabled, paused=paused, silent=silent)
        return binom.pmf(np.arange(k + 1)[:, None], k, p[None, :])

    def likelihood(
        self, disabled: Iterable[int], k: int, positives: int, *, paused: Iterable[int] = (), silent: bool = False
    ) -> np.ndarray:
        """P(positives bad windows out of k | H) for every hypothesis."""
        return np.exp(self.log_likelihood(disabled, k, positives, paused=paused, silent=silent))

    def update(
        self, disabled: Iterable[int], k: int, positives: int, *, paused: Iterable[int] = (), silent: bool = False
    ) -> None:
        """Bayes' rule in log space: log P(H|E) = log P(E|H) + log P(H) - log P(E)."""
        joint = self.log_probs + self.log_likelihood(disabled, k, positives, paused=paused, silent=silent)
        log_evidence = logsumexp(joint)
        if not np.isfinite(log_evidence):
            raise ValueError("observation is impossible under every hypothesis")
        self.log_probs = joint - log_evidence

    # ---- read-outs -------------------------------------------------------
    def onu_probabilities(self) -> dict[int, float]:
        """P(ONU i is the rogue), summed over d and obedience."""
        arr = self.onu_array()
        return {i: float(arr[i - 1]) for i in range(1, self.n_onus + 1)}

    def onu_array(self, probs: np.ndarray | None = None) -> np.ndarray:
        """Same as onu_probabilities, as an array: entry i is ONU i + 1."""
        p = self.probs if probs is None else probs
        return np.bincount(self._onu, weights=p, minlength=self.n_onus + 1)[1:]

    def culprit_distribution(self, probs: np.ndarray | None = None) -> np.ndarray:
        """P(responsible) for ONU 1..N, then "no rogue" last."""
        p = self.probs if probs is None else probs
        return np.bincount(self._onu, weights=p, minlength=self.n_onus + 1)[np.r_[1 : self.n_onus + 1, 0]]

    def p_no_rogue(self) -> float:
        """P(no ONU device is at fault): "no rogue", plus feeder and drop faults in V1.1."""
        return float(self.probs[self._is_none].sum())

    # ---- V1.1 read-outs ---------------------------------------------------
    def class_masses(self, probs: np.ndarray | None = None) -> dict[str, float]:
        """Posterior mass per explanation class (see ClassPrior)."""
        p = self.probs if probs is None else probs
        return {c: float(p[self._class == c].sum()) for c in ("none", "feeder", "drop", "rogue_tied", "rogue_obey", "rogue_disobey")}

    def _by_onu(self, mask: np.ndarray, probs: np.ndarray | None = None) -> np.ndarray:
        p = self.probs if probs is None else probs
        return np.bincount(self._loc[mask], weights=p[mask], minlength=self.n_onus + 1)[1:]

    def location_array(self, probs: np.ndarray | None = None) -> np.ndarray:
        """P(the fault sits at ONU i's branch): rogue ONU i or a fault on its drop fibre."""
        return self._by_onu(self._loc > 0, probs)

    def drop_array(self, probs: np.ndarray | None = None) -> np.ndarray:
        """P(drop-fibre fault at ONU i)."""
        return self._by_onu(self._class == "drop", probs)

    def separable_rogue_array(self, probs: np.ndarray | None = None) -> np.ndarray:
        """P(grant-independent rogue at ONU i): the part of "rogue i" that a pause-grant
        or silent-window test can tell apart from a drop fault at i."""
        return self._by_onu(self._mech == 0, probs)

    def p_feeder(self) -> float:
        return float(self.probs[self._class == "feeder"].sum())

    def ranked_locations(self) -> list[int]:
        """ONU ids by P(fault at the ONU's branch), highest first (tie-safe)."""
        return [i + 1 for i in order_desc(self.location_array(), self.tie_tol)]

    def p_disobedient(self) -> float:
        return float(self.probs[~self._is_none & ~self._obeys].sum())

    def top_suspect(self) -> tuple[int, float]:
        """(ONU id, probability) of the most likely rogue ONU."""
        arr = self.onu_array()
        i = order_desc(arr, self.tie_tol)[0]  # tie-safe argmax: lowest ONU id among (near-)equal maxima
        return i + 1, float(arr[i])

    def ranked_suspects(self) -> list[int]:
        """ONU ids, most likely rogue first (ties keep id order)."""
        return [i + 1 for i in order_desc(self.onu_array(), self.tie_tol)]

    def copy(self) -> "BeliefEngine":
        other = object.__new__(BeliefEngine)
        other.__dict__.update(self.__dict__)
        other.log_probs = self.log_probs.copy()
        return other

    def entropy_bits(self, probs: np.ndarray | None = None) -> float:
        """Uncertainty (bits) over "who is responsible", no-rogue included."""
        return entropy_bits(self.culprit_distribution(probs))


def entropy_bits(dist: np.ndarray) -> float:
    """Shannon entropy H = -sum p log2 p of a probability vector (0 log 0 = 0)."""
    dist = np.asarray(dist, dtype=float)
    dist = dist[dist > 0]
    return float(-(dist * np.log2(dist)).sum())
