"""V1.2 hypothesis space: what is wrong, where, and how it behaves over time.

A hypothesis is a pair (instance, dynamics).

*Instance* = mechanism x location x compliance:

    oos       ONU i transmits at times unrelated to its grants; each emission
              spoils one other ONU's burst, or shows as light on an idle fibre
    stuck     ONU i's laser is on: while active it spoils every other burst
              and is visible in every gap
    tied      ONU i overruns its own grant: it spoils whichever burst follows,
              or shows as light if a gap follows
    drop      fault on the drop fibre of ONU i: i's own bursts arrive errored
    feeder    fault on the shared fibre: a random burst arrives errored
    none      nothing is wrong (measurement noise only)

*Compliance* c (oos and stuck only) is the chance per window that a disable
command silences the ONU: 1 obeys, 0 ignores commands, 0.5 stands for partial
compliance. For the other mechanisms it has no effect.

*Dynamics* = two-state Markov chain for "source active in this window", given
by its long-run duty d and its mean burst length L (windows):

    P(on -> off) = 1 / L,   P(off -> on) = d / (L (1 - d)).

L = 1 / (1 - d) makes successive windows independent, which is the V1 model.

All priors and grids are GUESS values: neither the proposal nor published
field data gives them. ``tools``-level sensitivity runs report their effect.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

OOS, STUCK, TIED, DROP, FEEDER, NONE = range(6)
MECHANISM_NAMES = ("out_of_slot", "stuck_laser", "grant_tied", "drop_fibre", "feeder_fibre", "nothing")
ROGUE_MECHANISMS = (OOS, STUCK, TIED)


@dataclass(frozen=True)
class Dynamics:
    """One activity pattern. ``mean_burst`` None = independent windows."""

    duty: float
    mean_burst: float | None = None

    def __post_init__(self) -> None:
        if not 0.0 < self.duty <= 1.0:
            raise ValueError("duty must be in (0, 1]")
        if self.mean_burst is not None:
            if self.duty >= 1.0 or self.mean_burst < 1.0:
                raise ValueError("a bursty pattern needs duty < 1 and mean_burst >= 1")
            if self.p_enter > 1.0:
                raise ValueError("duty too high for this burst length")

    @property
    def p_enter(self) -> float:
        """P(active next window | idle now)."""
        if self.mean_burst is None:
            return self.duty
        return self.duty / (self.mean_burst * (1.0 - self.duty))

    @property
    def p_stay(self) -> float:
        """P(active next window | active now)."""
        return self.duty if self.mean_burst is None else 1.0 - 1.0 / self.mean_burst


# Grids (GUESS). Steady 1.0 = always active; bursts of 4 and 10 windows.
STEADY = (Dynamics(1.0),)
INDEPENDENT = tuple(Dynamics(d) for d in (0.1, 0.2, 0.35, 0.55))
BURSTS = tuple(Dynamics(d, length) for d in (0.15, 0.35) for length in (4.0, 10.0))


@dataclass(frozen=True)
class SpacePrior:
    """Prior masses (GUESS). Each class is shared equally between its members."""

    none: float = 0.05
    feeder: float = 0.10
    drop: float = 0.10
    tied: float = 0.30
    oos: float = 0.30
    stuck: float = 0.15
    compliance: tuple[tuple[float, float], ...] = ((1.0, 0.8), (0.5, 0.1), (0.0, 0.1))
    steady: float = 0.1
    independent: float = 0.45
    bursty: float = 0.45

    def mechanism_mass(self) -> dict[int, float]:
        return {OOS: self.oos, STUCK: self.stuck, TIED: self.tied, DROP: self.drop, FEEDER: self.feeder, NONE: self.none}


@dataclass
class HypothesisSpace:
    """Flat arrays describing every instance, and the dynamics grid."""

    n_onus: int
    prior: SpacePrior = field(default_factory=SpacePrior)
    bursty: bool = True  # False = independent windows only (ablation)

    def __post_init__(self) -> None:
        n = self.n_onus
        mech: list[int] = []
        onu: list[int] = []  # 0-based; -1 = no location
        comp: list[float] = []
        mass: list[float] = []
        by_mech = self.prior.mechanism_mass()
        for m in (OOS, STUCK):
            for c, pc in self.prior.compliance:
                for i in range(n):
                    mech.append(m), onu.append(i), comp.append(c), mass.append(by_mech[m] * pc / n)
        for m in (TIED, DROP):
            for i in range(n):
                mech.append(m), onu.append(i), comp.append(1.0), mass.append(by_mech[m] / n)
        for m in (FEEDER, NONE):
            mech.append(m), onu.append(-1), comp.append(1.0), mass.append(by_mech[m])
        self.mech = np.array(mech)
        self.onu = np.array(onu)
        self.compliance = np.array(comp)
        self.instance_prior = np.array(mass) / np.sum(mass)

        p = self.prior
        groups = [(STEADY, p.steady), (INDEPENDENT, p.independent)] + ([(BURSTS, p.bursty)] if self.bursty else [])
        self.dynamics: tuple[Dynamics, ...] = tuple(d for g, _ in groups for d in g)
        w = np.array([m / len(g) for g, m in groups for _ in g])
        self.dynamics_prior = w / w.sum()
        self.duty = np.array([d.duty for d in self.dynamics])
        self.p_enter = np.array([d.p_enter for d in self.dynamics])
        self.p_stay = np.array([d.p_stay for d in self.dynamics])
        self.is_bursty = np.array([d.mean_burst is not None for d in self.dynamics])

        # Cause = what the operator needs to know: rogue ONU i (0..N-1), drop
        # fibre of ONU i (N..2N-1), feeder (2N), nothing (2N+1).
        self.n_causes = 2 * n + 2
        cause = np.where(np.isin(self.mech, ROGUE_MECHANISMS), self.onu, 0)
        cause = np.where(self.mech == DROP, n + self.onu, cause)
        cause = np.where(self.mech == FEEDER, 2 * n, cause)
        self.cause = np.where(self.mech == NONE, 2 * n + 1, cause)

    @property
    def n_instances(self) -> int:
        return len(self.mech)

    def cause_name(self, c: int) -> str:
        n = self.n_onus
        if c < n:
            return f"rogue ONU {c + 1}"
        if c < 2 * n:
            return f"drop fibre of ONU {c - n + 1}"
        return "feeder fibre" if c == 2 * n else "nothing wrong"
