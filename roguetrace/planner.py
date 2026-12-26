"""Greedy adaptive test planner (proposal section 6, Feature 2).

Uncertainty is the entropy over who is responsible (each ONU, or no rogue):
H = -sum p_i log2 p_i. For each candidate test a the planner computes

    score(a) = H(now) - E[ H(after observing the result of a) ] - lambda * cost(a)

and runs the best permitted test. cost(a) combines test duration and expected
healthy-ONU seconds interrupted. The candidate set is the proposal's limited
set: single ONUs and the two contiguous halves of the ranked suspect list,
plus passive observation. One-step (greedy) lookahead; not guaranteed optimal.

V1 departure, stated openly: the proposal also lists **slot moves** as
candidates, but gives a likelihood only for disable tests and says slot-based
tests "need their own likelihood tables, generated and checked in the
simulator". Those tables are not built yet, so V1 candidates are disable
tests and passive observation only (observation = disable test with an empty
group). Slot moves are used by the timeslot-correlation baseline instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np

from .beliefs import BeliefEngine, entropy_bits, order_desc
from .sim import Action, DisableGroup, PassiveObserve, PauseGrants, SilentWindow


@dataclass(frozen=True)
class CostModel:
    """cost(a) = time_weight * duration_s + disruption_weight * expected healthy ONU-seconds.

    GUESS: the weights. Expected healthy ONU-seconds for a disable test on S
    is sum over i in S of (1 - P(ONU i is rogue)) * duration.
    """

    time_weight: float = 0.005
    disruption_weight: float = 0.002

    def healthy_onu_seconds(self, action: Action, onu_probs: np.ndarray, window_s: float) -> float:
        # A silent window takes every ONU off the air; disable and pause-grant take their group.
        group = range(1, len(onu_probs) + 1) if isinstance(action, SilentWindow) else getattr(action, "group", ())
        if not group:
            return 0.0
        idx = np.fromiter(group, dtype=int) - 1
        return float(np.sum(1.0 - onu_probs[idx])) * action.windows * window_s

    def cost(self, action: Action, onu_probs: np.ndarray, window_s: float) -> float:
        return self.time_weight * action.windows * window_s + self.disruption_weight * self.healthy_onu_seconds(
            action, onu_probs, window_s
        )


@dataclass(frozen=True)
class PlannerConfig:
    lam: float = 1.0
    windows: Sequence[int] = (4, 8, 16)      # GUESS: test lengths offered
    window_s: float = 1.0
    include_observe: bool = True
    min_suspect_prob: float = 1e-3           # GUESS: drop near-cleared ONUs from the suspect list ...
    rel_suspect_prob: float = 0.25           # GUESS: ... and ONUs below this fraction of the top suspect
    score: str = "difference"                # proposal: gain - lambda*cost; "ratio" = gain / cost
    include_pause: bool = False              # V1.1 Stage 3: pause-grant tests on the candidate groups
    include_silent: bool = False             # V1.1 Stage 3: silent windows (safety filter limits their length)
    cost: CostModel = field(default_factory=CostModel)


@dataclass(frozen=True)
class ScoredTest:
    action: Action
    info_gain: float
    cost: float
    score: float


def belief_evidence(action: Action) -> tuple[frozenset[int], int] | None:
    """(disabled group, k) if the belief engine can use this action's result, else None."""
    if isinstance(action, DisableGroup):
        return action.group, action.windows
    if isinstance(action, PassiveObserve):
        return frozenset(), action.windows
    return None


def action_evidence(action: Action) -> dict | None:
    """How the belief engine reads an action's result, as keyword arguments for
    BeliefEngine.update / outcome_matrix (``disabled``, ``k``, ``paused``,
    ``silent``), or None if the engine cannot use it (slot moves, until Stage 6)."""
    if isinstance(action, DisableGroup):
        return {"disabled": action.group, "k": action.windows, "paused": frozenset(), "silent": False}
    if isinstance(action, PassiveObserve):
        return {"disabled": frozenset(), "k": action.windows, "paused": frozenset(), "silent": False}
    if isinstance(action, PauseGrants):
        return {"disabled": frozenset(), "k": action.windows, "paused": action.group, "silent": False}
    if isinstance(action, SilentWindow):
        return {"disabled": frozenset(), "k": action.windows, "paused": frozenset(), "silent": True}
    return None


def expected_entropy_after(belief: BeliefEngine, action: Action) -> float:
    """E over outcomes x of H(culprit | x), for a disable, observe, pause-grant or silent-window test."""
    ev = action_evidence(action)
    if ev is None:
        raise ValueError("the planner can only score disable, observe, pause-grant and silent-window tests")
    if not belief.has_fault_hypotheses and isinstance(action, (PauseGrants, SilentWindow)):
        raise ValueError("pause-grant and silent-window tests need the V1.1 hypotheses")
    joint = belief.outcome_matrix(ev["disabled"], ev["k"], paused=ev["paused"], silent=ev["silent"]) * belief.probs[None, :]
    px = joint.sum(axis=1)
    total = 0.0
    for x in np.nonzero(px > 0)[0]:
        total += px[x] * entropy_bits(belief.culprit_distribution(joint[x] / px[x]))
    return float(total)


def candidate_groups(belief: BeliefEngine, cfg: PlannerConfig) -> list[frozenset[int]]:
    """Single ONUs and the two contiguous halves of the ranked suspect list.

    The suspect list keeps ONUs whose probability is at least
    ``min_suspect_prob`` and at least ``rel_suspect_prob`` times the top
    suspect's, so halves split the ONUs still in play rather than mixing
    them with ONUs already (nearly) cleared.
    """
    if belief.has_fault_hypotheses:
        # V1.1: rank ONU branches by P(rogue there or a fault on its drop fibre), so a
        # likely drop fault still gets tested even though it blames no ONU.
        probs, order = belief.location_array(), belief.ranked_locations()
    else:
        probs, order = belief.onu_array(), belief.ranked_suspects()
    floor = max(cfg.min_suspect_prob, cfg.rel_suspect_prob * float(probs.max()))
    ranked = [i for i in order if probs[i - 1] >= floor]
    groups = [frozenset([i]) for i in ranked]
    if len(ranked) >= 2:
        half = (len(ranked) + 1) // 2
        groups += [frozenset(ranked[:half]), frozenset(ranked[half:])]
    seen: set[frozenset[int]] = set()
    return [g for g in groups if not (g in seen or seen.add(g))]


def candidate_actions(belief: BeliefEngine, cfg: PlannerConfig) -> list[Action]:
    actions: list[Action] = []
    groups = candidate_groups(belief, cfg)
    for k in cfg.windows:
        if cfg.include_observe:
            actions.append(PassiveObserve(k))
        actions.extend(DisableGroup(g, k) for g in groups)
        if cfg.include_pause:
            actions.extend(PauseGrants(g, k) for g in groups)
        if cfg.include_silent:
            actions.append(SilentWindow(k))
    return actions


class GreedyPlanner:
    def __init__(self, cfg: PlannerConfig | None = None) -> None:
        self.cfg = cfg or PlannerConfig()
        if self.cfg.score not in ("difference", "ratio"):
            raise ValueError("score must be 'difference' or 'ratio'")

    def score(self, belief: BeliefEngine, action: Action, h_now: float | None = None) -> ScoredTest:
        h_now = belief.entropy_bits() if h_now is None else h_now
        gain = h_now - expected_entropy_after(belief, action)
        cost = self.cfg.cost.cost(action, belief.onu_array(), self.cfg.window_s)
        if self.cfg.score == "ratio":
            value = gain / max(cost, 1e-12)
        else:
            value = gain - self.cfg.lam * cost
        return ScoredTest(action, gain, cost, value)

    def rank(self, belief: BeliefEngine, allowed: Callable[[Action], bool] = lambda a: True) -> list[ScoredTest]:
        h_now = belief.entropy_bits()
        scored = [self.score(belief, a, h_now) for a in candidate_actions(belief, self.cfg) if allowed(a)]
        # Tie-safe ranking: scores within TIE_TOL keep candidate order, so the
        # choice never depends on floating-point rounding noise.
        return [scored[i] for i in order_desc([s.score for s in scored], belief.tie_tol)]

    def propose(self, belief: BeliefEngine, allowed: Callable[[Action], bool] = lambda a: True) -> ScoredTest | None:
        ranked = self.rank(belief, allowed)
        return ranked[0] if ranked else None
