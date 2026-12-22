"""The test environment every identification method runs through.

It wraps one :class:`~roguetrace.sim.PonSimulator` and adds the two pieces of
the proposal's architecture (section 7) that sit between a method and the
network: a **safety filter** (which actions are permitted) and **budgets**
(tests, time, disruption). RogueTrace and every baseline use the same
environment with the same limits, so comparisons are fair.

Methods see only observable results (``ActionResult``). Ground truth is read
only by :meth:`SimEnvironment.healthy_disrupted_onu_s`, for scoring.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .sim import (
    Action,
    ActionResult,
    DisableGroup,
    PassiveObserve,
    PauseGrants,
    PonSimulator,
    SilentWindow,
    SlotReassignment,
)

ACTION_KINDS: dict[type, str] = {
    PassiveObserve: "observe",
    SilentWindow: "silent_window",
    SlotReassignment: "slot_move",
    PauseGrants: "pause_grants",
    DisableGroup: "disable_group",
}


def action_kind(action: Action) -> str:
    return ACTION_KINDS[type(action)]


def action_group(action: Action) -> frozenset[int]:
    return getattr(action, "group", frozenset())


def action_label(action: Action) -> str:
    kind = action_kind(action)
    group = sorted(action_group(action))
    if kind == "slot_move":
        gaps = sorted(action.gap_after)
        target = f"gaps after {gaps}" if gaps else "new order"
    elif group:
        target = "ONU " + ",".join(map(str, group)) if len(group) <= 6 else f"{len(group)} ONUs ({group[0]}..{group[-1]})"
    else:
        target = "all"
    return f"{kind}({target}, k={action.windows})"


def ungranted_onus(action: Action, n_onus: int) -> int:
    """How many ONUs lose upstream service while ``action`` runs."""
    if isinstance(action, SilentWindow):
        return n_onus
    return len(action_group(action))


class ActionRefused(RuntimeError):
    """The safety filter or a budget does not permit this action."""


@dataclass(frozen=True)
class Budget:
    """Limits shared by every method.

    GUESS (not in the proposal): the values. ``max_tests`` of None means
    ``30 + n_onus`` (so one-at-a-time isolation can at least try every ONU
    once); ``max_disruption_onu_s`` of None means ``disruption_per_onu_s *
    n_onus``. Both limits scale with PON size.
    """

    max_tests: int | None = None
    max_time_s: float = 600.0
    max_disruption_onu_s: float | None = None
    disruption_per_onu_s: float = 20.0

    def test_limit(self, n_onus: int) -> int:
        return self.max_tests if self.max_tests is not None else 30 + n_onus

    def disruption_limit(self, n_onus: int) -> float:
        if self.max_disruption_onu_s is not None:
            return self.max_disruption_onu_s
        return self.disruption_per_onu_s * n_onus


@dataclass(frozen=True)
class SafetyFilter:
    """Which actions are permitted.

    GUESS: at most half of the ONUs may lose service in one test, so a test
    never takes most customers offline. All five proposal actions are allowed
    by default; whether a real OLT can do each safely is still open (Table 2).
    """

    permitted: frozenset[str] = frozenset(ACTION_KINDS.values())
    max_ungranted_fraction: float = 0.5
    # V1.1 Stage 3. GUESS: a silent window takes every ONU off the air, so it
    # must stay brief (proposal Table 2: "grant nothing briefly"): at most 4
    # windows (4 s with 1 s windows) per test.
    max_silent_windows: int = 4

    def check(self, action: Action, n_onus: int) -> str | None:
        """None if allowed, else the reason it is refused."""
        kind = action_kind(action)
        if kind not in self.permitted:
            return f"{kind} is not a permitted action"
        if kind == "silent_window" and action.windows > self.max_silent_windows:
            return f"silent windows are limited to {self.max_silent_windows} windows"
        if kind != "silent_window" and ungranted_onus(action, n_onus) > self.max_ungranted_fraction * n_onus:
            return f"would take more than {self.max_ungranted_fraction:.0%} of ONUs offline"
        return None


@dataclass
class StepRecord:
    """One executed test, as shown in logs and the dashboard."""

    index: int
    purpose: str
    kind: str
    label: str
    group: list[int]
    windows: int
    errored_windows: int
    idle_light_windows: int
    disrupted_onu_s: float
    elapsed_s: float
    extra: dict[str, Any] = field(default_factory=dict)


class SimEnvironment:
    """Run actions on a simulator, inside the safety filter and budgets."""

    def __init__(
        self,
        sim: PonSimulator,
        budget: Budget | None = None,
        safety: SafetyFilter | None = None,
    ) -> None:
        self.sim = sim
        self.budget = budget or Budget()
        self.safety = safety or SafetyFilter()
        self.n_onus = sim.n_onus
        self.window_s = sim.scenario.window_s
        self.eps = sim.scenario.eps  # noise level the operator is assumed to know
        self.start_window = sim.window  # windows before this (e.g. detection) are not charged
        self.tests_run = 0
        self.elapsed_s = 0.0
        self.disrupted_onu_s = 0.0
        self.steps: list[StepRecord] = []

    # ---- limits ------------------------------------------------------------
    def refusal(self, action: Action) -> str | None:
        reason = self.safety.check(action, self.n_onus)
        if reason:
            return reason
        b = self.budget
        if self.tests_run + 1 > b.test_limit(self.n_onus):
            return "test budget used up"
        duration = action.windows * self.window_s
        if self.elapsed_s + duration > b.max_time_s + 1e-9:
            return "time budget used up"
        lost = ungranted_onus(action, self.n_onus) * duration
        if self.disrupted_onu_s + lost > b.disruption_limit(self.n_onus) + 1e-9:
            return "disruption budget used up"
        return None

    def allowed(self, action: Action) -> bool:
        return self.refusal(action) is None

    # ---- running -----------------------------------------------------------
    def run(self, action: Action, purpose: str = "test", **extra: Any) -> ActionResult:
        reason = self.refusal(action)
        if reason:
            raise ActionRefused(reason)
        result = self.sim.run(action)
        self.tests_run += 1
        self.elapsed_s += result.duration_s
        self.disrupted_onu_s += result.disrupted_onu_s
        self.steps.append(
            StepRecord(
                index=len(self.steps),
                purpose=purpose,
                kind=action_kind(action),
                label=action_label(action),
                group=sorted(action_group(action)),
                windows=result.windows,
                errored_windows=result.errored_windows,
                idle_light_windows=sum(o.idle_light for o in result.observations),
                disrupted_onu_s=result.disrupted_onu_s,
                elapsed_s=self.elapsed_s,
                extra=dict(extra),
            )
        )
        return result

    # ---- scoring only (reads hidden truth) ---------------------------------
    def healthy_disrupted_onu_s(self) -> float:
        return sum(t.healthy_disrupted_onu_s for t in self.sim.truth[self.start_window :])
