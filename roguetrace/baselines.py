"""Baseline identification methods (proposal section 8.3).

1. Fixed-order sequential isolation with confirmation (section 3.2): disable
   one ONU at a time; if interference stops, re-enable it and check that the
   interference returns.
2. Group testing with repeated windows: adaptive binary splitting. Disable
   half of the remaining suspects for k windows; keep the half that explains
   the result; confirm the last suspect.
3. Timeslot-correlation heuristic (G Suppl. 49 [1]): run slot reassignments,
   rank ONUs by how often errors land in the slot right after theirs, then
   isolate in that order with confirmation.

All baselines use the same environment, safety filter, budgets and noise
knowledge (eps) as RogueTrace. Their decisions use a fixed rule instead of
beliefs: "interference present" means at least m errored windows out of k,
where m is the smallest count that background noise alone reaches with
probability at most ``alpha`` (see :func:`roguetrace.detection.noise_threshold`).

ASSUMPTIONS: the confirmation rule (interference must stop while the suspect
is disabled AND return when it is re-enabled), the restart-after-failed-
confirmation rule, and the defaults below (tuned on tuning seeds).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .detection import noise_threshold
from .environment import ActionRefused, SimEnvironment
from .outcome import INCONCLUSIVE, NO_ROGUE, ROGUE, Outcome, finish
from .sim import DisableGroup, PassiveObserve, SlotReassignment


@dataclass(frozen=True)
class BaselineConfig:
    windows: int = 8            # k windows per test (tuned)
    alpha: float = 0.05         # noise threshold level (GUESS)
    slot_tests: int = 6         # timeslot heuristic: number of reassignments (GUESS)
    seed: int = 0               # timeslot heuristic: seed for its random slot orders


class _Rules:
    def __init__(self, env: SimEnvironment, cfg: BaselineConfig) -> None:
        self.env, self.cfg = env, cfg
        self.m = noise_threshold(cfg.windows, env.eps, cfg.alpha)

    def present(self, errored: int) -> bool:
        return errored >= self.m

    def disable(self, group, purpose: str = "test") -> bool:
        """Disable ``group``; True if interference is still present."""
        r = self.env.run(DisableGroup(group, self.cfg.windows), purpose=purpose, threshold=self.m)
        return self.present(r.errored_windows)

    def observe(self, purpose: str = "test") -> bool:
        r = self.env.run(PassiveObserve(self.cfg.windows), purpose=purpose, threshold=self.m)
        return self.present(r.errored_windows)

    def confirm(self, onu: int) -> bool:
        """Interference stops with ``onu`` disabled and returns once it is re-enabled."""
        if self.disable({onu}, "confirm"):
            return False
        return self.observe("confirm")


def _isolate_in_order(env: SimEnvironment, rules: _Rules, order: list[int], method: str) -> Outcome:
    """Shared loop: disable each ONU in ``order``; confirm when interference stops."""
    try:
        for onu in order:
            if not rules.disable({onu}):
                if rules.confirm(onu):
                    return finish(env, method, ROGUE, onu, "confirmed")
        # Interference continued whatever was disabled: no single ONU explains it.
        return finish(env, method, NO_ROGUE, None, "every_onu_cleared")
    except ActionRefused as e:
        return finish(env, method, INCONCLUSIVE, None, f"budget: {e}")


def sequential_isolation(env: SimEnvironment, cfg: BaselineConfig = BaselineConfig()) -> Outcome:
    rules = _Rules(env, cfg)
    return _isolate_in_order(env, rules, list(range(1, env.n_onus + 1)), "sequential")


def group_testing(env: SimEnvironment, cfg: BaselineConfig = BaselineConfig()) -> Outcome:
    rules = _Rules(env, cfg)
    method = "group_testing"
    try:
        while True:  # restart from the full set after a failed confirmation
            suspects = list(range(1, env.n_onus + 1))
            while len(suspects) > 1:
                half = suspects[: len(suspects) // 2]
                if rules.disable(half):
                    suspects = suspects[len(suspects) // 2 :]  # interference continued: not in this half
                else:
                    suspects = half
            onu = suspects[0]
            if rules.confirm(onu):
                return finish(env, method, ROGUE, onu, "confirmed")
    except ActionRefused as e:
        return finish(env, method, INCONCLUSIVE, None, f"budget: {e}")


def timeslot_correlation(env: SimEnvironment, cfg: BaselineConfig = BaselineConfig()) -> Outcome:
    rules = _Rules(env, cfg)
    method = "timeslot_correlation"
    n = env.n_onus
    rng = np.random.default_rng([cfg.seed, n])
    hits = np.zeros(n)        # errors landing right after ONU i's slot
    chances = np.zeros(n)     # windows in which ONU i had a granted successor
    try:
        for _ in range(cfg.slot_tests):
            order = [int(o) for o in rng.permutation(np.arange(1, n + 1))]
            r = env.run(SlotReassignment(order, windows=cfg.windows), purpose="correlate")
            for obs in r.observations:
                g = obs.granted
                for pos in range(len(g) - 1):
                    chances[g[pos] - 1] += 1
                    if g[pos + 1] in obs.errored_onus:
                        hits[g[pos] - 1] += 1
    except ActionRefused as e:
        return finish(env, method, INCONCLUSIVE, None, f"budget: {e}")
    score = hits / np.maximum(chances, 1)
    order = [int(i) + 1 for i in np.argsort(-score, kind="stable")]
    env.steps[-1].extra["ranking"] = order[:10]
    return _isolate_in_order(env, rules, order, method)
