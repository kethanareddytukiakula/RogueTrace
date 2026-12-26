"""V1.2 observation model: how likely is what the OLT saw in one window?

One window gives O = (V, L): the set V of ONUs whose bursts arrived errored
(the victims, never assumed to be the source) and whether light was seen while
nothing was granted (L). Let G be the ONUs that sent a burst, m = |G|, and
eps the noise level: with probability eps one burst chosen uniformly from G is
errored for no reason (or stray light is read if G is empty).

If the source does nothing visible in the window (null outcome):

    P0(empty, 0) = 1 - eps,   P0({v}, 0) = eps / m.

If it does something visible, the clean outcome (V*, L*) depends on the
mechanism (i = its ONU, s(i) = the ONU whose burst follows i's):

    out of slot   V* = {v}, v uniform on G \\ {i};  light if G \\ {i} is empty
    stuck laser   V* = G \\ {i},  L* = 1
    grant tied    V* = {s(i)};  light if a gap or the end of the map follows
    drop fibre    V* = {i}
    feeder        V* = {v}, v uniform on G

and noise is added on top: P1(O) = (1 - eps) P(O = O*) + eps/m sum_g P(O = O* + g).
For example, for an out-of-slot rogue at i with m' = |G \\ {i}|:

    P1({v}, 0)    = (1 - eps)/m' + eps/(m m')   if v != i,   0 if v = i
    P1({a, b}, 0) = eps/(m m') * (number of a, b different from i).

So an errored burst from ONU v counts *against* v being an out-of-slot rogue
(a transmitter does not collide with itself) and *for* a fault on v's drop
fibre. Repeated victims at s(i) point to a grant-tied rogue at i, and only
changing who follows i can separate that from a fault on the drop of s(i).

A visible effect happens with probability h = q x [mechanism possible in this
window] x (1 - c if i was told to disable, else 1), given that the source is
active. The temporal model in :mod:`engine` supplies P(active).

A small leak keeps one impossible-looking window from ruling a hypothesis out
for good: P <- (1 - delta) P + delta * U(O), where U spreads probability over
all outcomes (uniform over L, over |V|, then over sets of that size).

``use_location=False`` reduces O to "errored or not", the V1 evidence; it is
kept for the ablation study.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.special import gammaln

from ..sim import Action, control_state
from .hypotheses import DROP, FEEDER, NONE, OOS, STUCK, TIED, HypothesisSpace


@dataclass(frozen=True)
class WindowSetup:
    """What the control state of one window implies for every ONU."""

    granted: np.ndarray    # bool [N]: sent a burst
    disabled: np.ndarray   # bool [N]: was told to switch its laser off
    successor: np.ndarray  # int [N]: ONU whose burst follows; -1 = idle fibre follows (or not granted)
    m: int                 # number of bursts


@lru_cache(maxsize=4096)
def _setup(n: int, granted: tuple[int, ...], disabled: frozenset[int], gaps: frozenset[int]) -> WindowSetup:
    g = np.zeros(n, bool)
    d = np.zeros(n, bool)
    succ = np.full(n, -1)
    g[[o - 1 for o in granted]] = True
    d[[o - 1 for o in disabled]] = True
    for a, b in zip(granted[:-1], granted[1:]):
        if a not in gaps:
            succ[a - 1] = b - 1
    return WindowSetup(g, d, succ, len(granted))


def window_setup(action: Action, n_onus: int, granted: tuple[int, ...] | None = None) -> WindowSetup:
    """Setup for a window of ``action``; ``granted`` overrides the planned map with the bursts actually seen."""
    state = control_state(action, n_onus)
    return _setup(n_onus, state.granted if granted is None else tuple(granted), state.disabled, state.gap_after)


class ObservationModel:
    """Vectorised window likelihoods for every instance of a hypothesis space."""

    def __init__(self, space: HypothesisSpace, eps: float = 0.05, q: float = 0.9, leak: float = 2e-3,
                 use_location: bool = True) -> None:
        if not 0.0 < eps < 1.0 or not 0.0 < q <= 1.0 or not 0.0 <= leak < 0.5:
            raise ValueError("need 0 < eps < 1, 0 < q <= 1 and 0 <= leak < 0.5")
        self.space, self.eps, self.q, self.leak, self.use_location = space, eps, q, leak, use_location
        n = space.n_onus
        loc = np.maximum(space.onu, 0)
        # Column of the per-mechanism table that each instance reads.
        self._col = np.select(
            [space.mech == OOS, space.mech == STUCK, space.mech == TIED, space.mech == DROP, space.mech == FEEDER],
            [loc, n + loc, 2 * n + loc, 3 * n + loc, 4 * n], default=4 * n + 1)

    # ---- chance of a visible effect -------------------------------------------
    def visibility(self, setup: WindowSetup) -> np.ndarray:
        """h per instance: P(visible effect | source active)."""
        sp = self.space
        loc = np.maximum(sp.onu, 0)
        possible = np.ones(sp.n_instances)
        needs_grant = (sp.mech == TIED) | (sp.mech == DROP)
        possible[needs_grant] = setup.granted[loc[needs_grant]]
        possible[sp.mech == FEEDER] = float(setup.m > 0)
        possible[sp.mech == NONE] = 0.0
        free = (sp.mech == OOS) | (sp.mech == STUCK)
        told_off = free & setup.disabled[loc]
        possible = np.where(told_off, 1.0 - sp.compliance, possible)
        return self.q * possible

    # ---- outcome probabilities ---------------------------------------------------
    def null(self, setup: WindowSetup, victims: np.ndarray, light: np.ndarray) -> np.ndarray:
        """P0(O) for each row of ``victims`` (bool [S, N]) and ``light`` (bool [S]). Shape [S]."""
        eps, m = self.eps, setup.m
        if not self.use_location:
            return np.where(victims.any(1) | light, eps, 1.0 - eps)
        k = victims.sum(1)
        if m == 0:
            return np.where(light, eps, 1.0 - eps) * (k == 0)
        return np.where(light, 0.0, np.where(k == 0, 1.0 - eps, np.where(k == 1, eps / m, 0.0)))

    def visible(self, setup: WindowSetup, victims: np.ndarray, light: np.ndarray, rows: np.ndarray | None = None) -> np.ndarray:
        """P1(O | visible effect) per outcome and instance. Shape [S, instances]."""
        col = self._col if rows is None else self._col[rows]
        s, n = victims.shape
        if not self.use_location:
            seen = (victims.any(1) | light).astype(float)
            return np.repeat(seen[:, None], len(col), axis=1)
        eps, m = self.eps, setup.m
        k = victims.sum(1)[:, None]
        lit = light[:, None]
        g = setup.granted[None, :]
        table = np.zeros((s, 4 * n + 2))
        if m == 0:  # silent window: only light can be seen
            table[:, : 2 * n] = (lit & (k == 0)).astype(float)
            return table[:, col]
        noise = eps / m
        idle_hit = np.where(lit, np.where(k == 0, 1.0 - eps, np.where(k == 1, noise, 0.0)), 0.0)  # V* empty, L* = 1

        def point(hit: np.ndarray) -> np.ndarray:  # V* = one fixed ONU, which is in V when ``hit``
            return np.where(~lit & hit, np.where(k == 1, 1.0 - eps + noise, np.where(k == 2, noise, 0.0)), 0.0)

        others = m - g.astype(int)  # m'
        with np.errstate(divide="ignore"):
            share = np.where(others > 0, 1.0 / np.maximum(others, 1), 0.0)
        one = (k == 1) & ~victims
        two = (k == 2) * (2 - victims.astype(int))
        oos = np.where(lit, 0.0, one * (1.0 - eps + noise) * share + two * noise * share)
        table[:, :n] = np.where(others > 0, oos, idle_hit)
        clean_self = (k == others) & ~victims
        both = (k == m) & victims & g
        table[:, n : 2 * n] = np.where(lit, clean_self * (1.0 - eps + noise * others) + both * noise, 0.0)
        succ = setup.successor
        table[:, 2 * n : 3 * n] = np.where(succ[None, :] >= 0, point(victims[:, np.maximum(succ, 0)]), idle_hit)
        table[:, 3 * n : 4 * n] = point(victims)
        kk, ll = k[:, 0], light
        table[:, 4 * n] = np.where(ll, 0.0, np.where(kk == 1, (1.0 - eps) / m + eps / m**2, np.where(kk == 2, 2 * eps / m**2, 0.0)))
        return table[:, col]

    def spread(self, setup: WindowSetup, victims: np.ndarray, light: np.ndarray) -> np.ndarray:
        """U(O): the broad leak distribution. Shape [S]."""
        if not self.use_location:
            return np.full(len(light), 0.5)
        m = setup.m
        k = victims.sum(1)
        log_sets = gammaln(m + 1) - gammaln(k + 1) - gammaln(m - k + 1)
        return 0.5 / (m + 1) * np.exp(-log_sets)

    # ---- sampling (planner look-ahead and model check) ---------------------------------
    def sample(self, setup: WindowSetup, instances: np.ndarray, visible: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """Draw one outcome per entry of ``instances``, whose source has a visible effect where ``visible``."""
        sp, n, s = self.space, self.space.n_onus, len(instances)
        victims = np.zeros((s, n), bool)
        light = np.zeros(s, bool)
        g_idx = np.flatnonzero(setup.granted)
        m = len(g_idx)
        u, u2, u3 = rng.random(s), rng.random(s), rng.random(s)
        mech, onu = sp.mech[instances], sp.onu[instances]
        for j in np.flatnonzero(visible):
            i, mc = onu[j], mech[j]
            if mc == FEEDER:
                victims[j, g_idx[int(u[j] * m)]] = True
            elif mc == DROP:
                victims[j, i] = True
            elif mc == TIED:
                nxt = setup.successor[i]
                if nxt >= 0:
                    victims[j, nxt] = True
                else:
                    light[j] = True
            else:
                others = g_idx[g_idx != i]
                if mc == STUCK:
                    victims[j, others] = True
                    light[j] = True
                elif len(others):
                    victims[j, others[int(u[j] * len(others))]] = True
                else:
                    light[j] = True
        noisy = u2 < self.eps
        if m:
            j = np.flatnonzero(noisy)
            victims[j, g_idx[(u3[j] * m).astype(int)]] = True
        else:
            light |= noisy
        return victims, light
