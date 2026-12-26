"""Hard safety limits and the diagnostic cost model (V1.2).

Two separate mechanisms, on purpose:

1. **Hard limits** (:class:`SafetyLimits`). Checked first. A test that breaks
   one is removed from the candidate list and cannot be bought back by any
   amount of information. They come on top of the environment's own filter and
   budgets, which every method shares.
2. **Cost** (:class:`DiagnosticCost`). Ranks the tests that are left:
   score(a) = expected information gain(a) - lambda * cost(a).

Units. *Disruption* is always healthy-ONU seconds without upstream service,
measured the same way for RogueTrace and for every baseline. Severity only
enters the planner's cost, never the reported disruption.

GUESS: every weight and limit. They are operating choices for a lab study,
not values taken from an operator.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..environment import action_group, action_kind, ungranted_onus
from ..sim import Action, SilentWindow


@dataclass(frozen=True)
class SafetyLimits:
    max_group_fraction: float = 0.25          # largest share of ONUs taken off the air by a group test ...
    max_group_size: int = 16                  # ... and largest number
    max_test_disruption_onu_s: float = 128.0  # ONU-seconds one test may cost
    disruption_budget_per_onu_s: float = 10.0  # cumulative limit = this x number of ONUs
    prohibited: frozenset[str] = frozenset()  # action kinds that may never be used
    # A disruptive test is refused when a test that takes nobody off the air is
    # expected to deliver at least this share of its information.
    avoidable_share: float = 0.8

    def group_limit(self, n_onus: int) -> int:
        return max(1, min(self.max_group_size, int(self.max_group_fraction * n_onus)))

    def budget(self, n_onus: int) -> float:
        return self.disruption_budget_per_onu_s * n_onus

    def check(self, action: Action, n_onus: int, window_s: float, spent_onu_s: float) -> str | None:
        """None if the test is permitted, else the limit it breaks."""
        kind = action_kind(action)
        if kind in self.prohibited:
            return f"{kind} is prohibited"
        off = ungranted_onus(action, n_onus)
        if not isinstance(action, SilentWindow) and off > self.group_limit(n_onus):
            return f"group of {off} exceeds the limit of {self.group_limit(n_onus)} ONUs"
        lost = off * action.windows * window_s
        if lost > self.max_test_disruption_onu_s + 1e-9:
            return f"would cost {lost:.0f} ONU-s; the limit per test is {self.max_test_disruption_onu_s:.0f}"
        if spent_onu_s + lost > self.budget(n_onus) + 1e-9:
            return f"would exceed the investigation's disruption budget of {self.budget(n_onus):.0f} ONU-s"
        return None


@dataclass(frozen=True)
class DiagnosticCost:
    """cost(a) = time_weight * duration
              + severity(kind) * (onu_second_weight * E[healthy ONU-s] + onu_weight * E[healthy ONUs hit])
              + reconfiguration charge for slot moves (bits).

    E[...] uses the current beliefs: ONU i counts as healthy with probability
    1 - P(rogue i). The per-ONU term stands for the interruption itself
    (dropped sessions, re-activation after a disable), which even a very short
    test causes.
    """

    time_weight: float = 0.0005
    onu_second_weight: float = 0.004
    onu_weight: float = 0.01
    severity: tuple[tuple[str, float], ...] = field(
        default=(("disable_group", 1.0), ("pause_grants", 0.7), ("silent_window", 0.7), ("slot_move", 0.0), ("observe", 0.0))
    )
    slot_move_charge: float = 0.01

    def breakdown(self, action: Action, rogue_probs: np.ndarray, window_s: float) -> dict[str, float]:
        kind = action_kind(action)
        idx = np.arange(len(rogue_probs)) if isinstance(action, SilentWindow) else np.array(sorted(action_group(action)), dtype=int) - 1
        hit = float(np.sum(1.0 - rogue_probs[idx])) if len(idx) else 0.0
        duration = action.windows * window_s
        sev = dict(self.severity).get(kind, 1.0)
        cost = self.time_weight * duration + sev * (self.onu_second_weight * hit * duration + self.onu_weight * hit)
        if kind == "slot_move":
            cost += self.slot_move_charge
        return {"healthy_onus": hit, "healthy_onu_s": hit * duration, "duration_s": duration, "severity": sev, "cost": cost}
