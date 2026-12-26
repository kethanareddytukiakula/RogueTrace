"""V1.2 test planner: expected information gain by look-ahead simulation.

With victim location and hidden burst states, the outcomes of a k-window test
can no longer be enumerated (V1 only had k + 1 of them). The planner instead
draws ``samples`` possible truths from the current beliefs, simulates the test
for each with the belief engine's own model, updates a copy of the beliefs
window by window, and averages the remaining entropy over causes:

    EIG(a) = H(now) - (1/S) sum_s H(after the outcomes of draw s).

Truths are drawn by systematic sampling and every candidate reuses the same
seed, so candidates are compared on the same draws and the plan is
reproducible. One rollout of the longest test length also gives the value of
every shorter length. This is one-step (greedy) planning, as in the proposal.

Candidate tests: passive observation; disabling or pausing one top suspect or
a group holding about half of the suspicion (within the safety limits); a brief
silent window; and slot moves. A slot move changes only the order of
transmissions in the bandwidth map and where idle guard gaps are placed. It takes
nobody off the air. Two kinds are offered:

    reversed order          every ONU gets a different successor, so damage
                            caused by an overrunning ONU moves to a new victim
                            while a drop-fibre fault stays with its ONU
    gaps after suspects     an overrun lands in the gap and shows as light;
                            a fibre fault never does
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from ..beliefs import TIE_TOL, order_desc
from ..environment import ungranted_onus
from ..sim import Action, DisableGroup, PassiveObserve, PauseGrants, SilentWindow, SlotReassignment
from .engine import AdaptiveBelief, entropy_rows
from .hypotheses import TIED
from .likelihood import window_setup
from .safety import DiagnosticCost, SafetyLimits


@dataclass(frozen=True)
class AdaptivePlannerConfig:
    lam: float = 1.0
    samples: int = 32                                  # look-ahead draws per candidate
    observe_windows: tuple[int, ...] = (8, 16, 32)     # non-disruptive test lengths
    group_windows: tuple[int, ...] = (4, 8, 16)        # disruptive test lengths
    silent_windows: tuple[int, ...] = (2, 4)
    kept_mass: float = 0.999                           # look-ahead ignores instances below this total mass
    slot_moves: bool = True
    seed: int = 20261226
    cost: DiagnosticCost = field(default_factory=DiagnosticCost)
    limits: SafetyLimits = field(default_factory=SafetyLimits)

    def __post_init__(self) -> None:
        if self.samples < 2 or self.lam < 0:
            raise ValueError("need samples >= 2 and lam >= 0")


@dataclass(frozen=True)
class Candidate:
    """One test with everything the planner knew about it."""

    action: Action
    info_gain: float
    cost: float
    score: float
    healthy_onus: float
    healthy_onu_s: float
    refused: str | None = None  # the hard rule that removed it, if any


def with_windows(action: Action, k: int) -> Action:
    if isinstance(action, PassiveObserve):
        return PassiveObserve(k)
    if isinstance(action, SilentWindow):
        return SilentWindow(k)
    if isinstance(action, SlotReassignment):
        return SlotReassignment(action.order, action.gap_after, k)
    return type(action)(action.group, k)


class AdaptivePlanner:
    def __init__(self, cfg: AdaptivePlannerConfig | None = None) -> None:
        self.cfg = cfg or AdaptivePlannerConfig()

    # ---- candidate generation -----------------------------------------------------
    def families(self, belief: AdaptiveBelief) -> list[tuple[Action, tuple[int, ...]]]:
        """Candidate tests, each with the lengths to consider."""
        cfg, n = self.cfg, belief.space.n_onus
        branch = belief.rogue_probs() + belief.drop_probs()
        rogue = belief.rogue_probs()
        out: list[tuple[Action, tuple[int, ...]]] = [(PassiveObserve(1), cfg.observe_windows)]
        groups: list[frozenset[int]] = []
        for p in (rogue, branch):
            total = float(p.sum())
            if total <= 1e-6:
                continue
            order = [i for i in order_desc(p, TIE_TOL)]
            groups.append(frozenset([order[0] + 1]))
            cum = np.cumsum(p[order]) / total
            size = min(int(np.searchsorted(cum, 0.5 - 1e-9)) + 1, cfg.limits.group_limit(n))
            groups.append(frozenset(i + 1 for i in order[:size]))
        groups = list(dict.fromkeys(groups))
        out += [(DisableGroup(g), cfg.group_windows) for g in groups]
        out += [(PauseGrants(g), cfg.group_windows) for g in groups]
        out.append((SilentWindow(1), cfg.silent_windows))
        if cfg.slot_moves:
            forward = list(range(1, n + 1))
            tied = np.bincount(belief.space.onu[belief.space.mech == TIED],
                               weights=belief.instance_probs()[belief.space.mech == TIED], minlength=n)
            order = order_desc(tied, TIE_TOL)
            cum = np.cumsum(tied[order]) / max(float(tied.sum()), 1e-300)
            half = [order[j] + 1 for j in range(int(np.searchsorted(cum, 0.5 - 1e-9)) + 1) if j < n // 2]
            out += [(SlotReassignment(forward[::-1]), cfg.observe_windows), (SlotReassignment(forward, half), cfg.observe_windows)]
        return out

    # ---- look-ahead ------------------------------------------------------------------
    def expected_entropy(self, belief: AdaptiveBelief, action: Action, lengths: tuple[int, ...], step: int = 0) -> tuple[float, dict[int, float]]:
        """(entropy now, {k: expected entropy after k windows}) on the kept instances."""
        cfg, sp, md = self.cfg, belief.space, belief.model
        rng = np.random.default_rng([cfg.seed, step])
        w_inst = belief.instance_probs()
        by_mass = np.argsort(-w_inst, kind="stable")
        keep = by_mass[: int(np.searchsorted(np.cumsum(w_inst[by_mass]), cfg.kept_mass)) + 1]
        rows = keep[np.argsort(sp.cause[keep], kind="stable")]
        starts = np.flatnonzero(np.r_[True, np.diff(sp.cause[rows]) != 0])
        w0 = belief.weights[rows]
        w0 = w0 / w0.sum()
        a0 = belief.active[rows]
        s = cfg.samples
        flat = np.cumsum(w0.ravel())
        pick = np.searchsorted(flat, (np.arange(s) + rng.random()) / s * flat[-1], side="right")
        pick = np.minimum(pick, w0.size - 1)
        r_idx, d_idx = np.unravel_index(pick, w0.shape)
        state = rng.random(s) < a0[r_idx, d_idx]

        setup = window_setup(action, sp.n_onus)
        h = md.visibility(setup)[rows]
        w = np.repeat(w0[None].astype(np.float32), s, axis=0)
        a = np.repeat(a0[None].astype(np.float32), s, axis=0)
        stay, enter = sp.p_stay.astype(np.float32), sp.p_enter.astype(np.float32)
        h_now = float(entropy_rows(np.add.reduceat(w0.sum(1), starts)[None])[0])
        out: dict[int, float] = {}
        for t in range(1, max(lengths) + 1):
            seen = state & (rng.random(s) < h[r_idx])
            victims, light = md.sample(setup, rows[r_idx], seen, rng)
            e1, e0 = belief._emissions(setup, victims, light, rows)
            on = a * e1[:, :, None].astype(np.float32)
            lik = on + (1.0 - a) * e0[:, None, None].astype(np.float32)
            w *= lik
            w /= w.sum((1, 2), keepdims=True)
            post = on / np.maximum(lik, 1e-30)
            a = post * stay + (1.0 - post) * enter
            state = rng.random(s) < np.where(state, sp.p_stay[d_idx], sp.p_enter[d_idx])
            if t in lengths:
                out[t] = float(entropy_rows(np.add.reduceat(w.sum(2, dtype=np.float64), starts, axis=1)).mean())
        return h_now, out

    # ---- ranking ---------------------------------------------------------------------
    def evaluate(self, belief: AdaptiveBelief, window_s: float = 1.0, spent_onu_s: float = 0.0,
                 allowed: Callable[[Action], str | None] = lambda a: None, step: int = 0) -> list[Candidate]:
        """Every candidate, best permitted first, refused ones last with the reason.

        ``allowed`` is the environment's own check: it returns None or a reason.
        """
        cfg, n = self.cfg, belief.space.n_onus
        rogue = belief.rogue_probs()
        found: list[Candidate] = []
        for family, lengths in self.families(belief):
            checks = {k: cfg.limits.check(with_windows(family, k), n, window_s, spent_onu_s) or allowed(with_windows(family, k)) for k in lengths}
            usable = tuple(k for k in lengths if checks[k] is None)
            h_now, after = self.expected_entropy(belief, family, usable, step) if usable else (0.0, {})
            for k in lengths:
                act = with_windows(family, k)
                b = cfg.cost.breakdown(act, rogue, window_s)
                gain = max(0.0, h_now - after[k]) if k in after else float("nan")
                found.append(Candidate(act, gain, b["cost"], gain - cfg.lam * b["cost"] if k in after else float("-inf"),
                                       b["healthy_onus"], b["healthy_onu_s"], checks[k]))
        # Avoidable disruption: refuse a test that interrupts service when a
        # test that interrupts nobody promises nearly as much information.
        free_gain = max((c.info_gain for c in found if c.refused is None and ungranted_onus(c.action, n) == 0), default=0.0)
        final = []
        for c in found:
            if c.refused is None and ungranted_onus(c.action, n) > 0 and free_gain >= cfg.limits.avoidable_share * c.info_gain:
                c = Candidate(c.action, c.info_gain, c.cost, c.score, c.healthy_onus, c.healthy_onu_s,
                              "avoidable: a test without service loss promises about as much information")
            final.append(c)
        ok = [c for c in final if c.refused is None]
        ranked = [ok[i] for i in order_desc([c.score for c in ok], TIE_TOL)]
        return ranked + [c for c in final if c.refused is not None]
