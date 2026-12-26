"""Stopping, confirmation and escalation (proposal section 6, Feature 3).

From the proposal: a suspect is reported only if its probability passes a
threshold tau (0.95) **and** a confirmation test agrees. The system escalates
if the test or disruption budget is used up, if beliefs stop improving, or if
"no rogue" or "does not obey" is likely enough that remote tests cannot
separate suspects. A person stays responsible for any permanent action.

Implementation choices (ASSUMPTIONS, not fixed by the proposal):
- The confirmation test repeats the conventional procedure's step 5
  (section 3.2): disable the suspect alone (interference should stop), then
  re-enable it and observe (interference should return).
- "Agrees" means: after the confirmation the suspect is still the top
  suspect with P >= tau, and the confirmation windows on their own favour the
  suspect by a Bayes factor of at least ``min_confirm_bayes_factor``. Without
  the Bayes-factor check, an uninformative confirmation (for example a quiet
  low-activity rogue) would "agree" just by not disagreeing.
- Escalation thresholds, stall rule and failed-confirmation limit below.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

import numpy as np
from scipy.special import logsumexp

from .beliefs import BeliefEngine
from .sim import Action, DisableGroup, PassiveObserve, PauseGrants


class Decision(str, Enum):
    CONTINUE = "continue"
    CONFIRM = "confirm"
    REPORT = "report"
    ESCALATE = "escalate"


class Reason(str, Enum):
    CONFIRMED = "confirmed"
    NO_ROGUE_LIKELY = "no_rogue_likely"
    NON_OBEDIENT_LIKELY = "non_obedient_likely"
    BUDGET = "budget_used_up"
    STALLED = "beliefs_stalled"
    CONFIRMATION_FAILED = "confirmation_failed_repeatedly"
    NO_PERMITTED_TEST = "no_permitted_test"
    # V1.1 Stage 3
    FIBRE_FAULT_LIKELY = "fibre_fault_likely"      # no ONU at fault; a feeder or drop-fibre fault explains the errors best
    ONU_OR_DROP_FIBRE = "onu_or_drop_fibre"        # fault located at ONU i's branch, but rogue ONU vs its drop fibre unresolved


@dataclass(frozen=True)
class StoppingConfig:
    tau: float = 0.95                      # proposal
    confirm_windows: int = 8               # GUESS
    min_confirm_bayes_factor: float = 3.0  # GUESS
    tau_no_rogue: float = 0.9              # GUESS
    tau_disobedient: float = 0.8           # GUESS
    stall_tests: int = 8                   # GUESS: look-back for the stall rule
    stall_min_gain: float = 0.02           # GUESS: needed rise in best confidence ...
    stall_min_entropy_drop: float = 0.1    # GUESS: ... or needed drop in entropy (bits)
    max_failed_confirmations: int = 2      # GUESS
    branch_rule: bool = False              # V1.1 Stage 3: allow the "ONU i or its drop fibre" escalation
    confirm_with_pause: bool = False       # V1.1 Stage 3: add a pause-grant test to the confirmation


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    suspect: int | None = None
    reason: Reason | None = None


def confirmation_actions(suspect: int, cfg: StoppingConfig) -> list[Action]:
    """Disable the suspect (interference should stop), then observe (it should return).

    V1.1 Stage 3 (``confirm_with_pause``) adds a pause-grant test on the
    suspect: a grant-independent rogue keeps interfering while it has no
    grant, but a fault on its drop fibre (or a grant-tied rogue) goes quiet.
    Without it, disable-and-observe cannot tell a rogue ONU from a fault on
    its own drop fibre, so the confirmation could "agree" with the wrong one.
    """
    k = cfg.confirm_windows
    tests: list[Action] = [DisableGroup({suspect}, k), PassiveObserve(k)]
    if cfg.confirm_with_pause:
        tests.append(PauseGrants({suspect}, k))
    return tests


def confirmation_bayes_factor(
    before: BeliefEngine, suspect: int, results: Sequence[tuple[frozenset[int], int, int]]
) -> float:
    """P(results | suspect is the rogue) / P(results | it is not).

    Each side averages the likelihood over its own hypotheses, weighted by
    the beliefs held before the confirmation. ``results`` holds
    (disabled group, k, positives) for each confirmation test.
    """
    log_lik = np.zeros(len(before.hypotheses))
    for r in results:  # (group, k, x) or (group, k, x, paused, silent)
        group, k, x = r[:3]
        if len(r) > 3:
            log_lik += before.log_likelihood(group, k, x, paused=r[3], silent=r[4])
        else:
            log_lik += before.log_likelihood(group, k, x)
    is_s = before._onu == suspect
    lp = before.log_probs

    def side(mask: np.ndarray) -> float:
        if not mask.any():
            return -np.inf
        return float(logsumexp(lp[mask] + log_lik[mask]) - logsumexp(lp[mask]))

    num, den = side(is_s), side(~is_s)
    if not np.isfinite(den):
        return float("inf")
    return float(np.exp(min(num - den, 700.0)))


class StoppingPolicy:
    def __init__(self, cfg: StoppingConfig | None = None) -> None:
        self.cfg = cfg or StoppingConfig()
        self.failed_confirmations = 0

    def check(
        self, belief: BeliefEngine, confidence_history: Sequence[float], entropy_history: Sequence[float] = ()
    ) -> Verdict:
        """Decide what to do next.

        confidence_history[t] / entropy_history[t]: max culprit probability and
        entropy after t tests. Beliefs have stalled when, over the last
        ``stall_tests`` tests, the best confidence has not risen by
        ``stall_min_gain`` and the entropy has not fallen by
        ``stall_min_entropy_drop``. Both are used because entropy can rise on
        the way to a "no rogue" answer while confidence can stay flat while
        a large PON is being halved.
        """
        cfg = self.cfg
        suspect, p_top = belief.top_suspect()
        if p_top >= cfg.tau:
            return Verdict(Decision.CONFIRM, suspect=suspect)
        if belief.p_no_rogue() >= cfg.tau_no_rogue:
            m = belief.class_masses()
            fibre = m["feeder"] + m["drop"] > m["none"]
            return Verdict(Decision.ESCALATE, reason=Reason.FIBRE_FAULT_LIKELY if fibre else Reason.NO_ROGUE_LIKELY)
        if belief.p_disobedient() >= cfg.tau_disobedient:
            return Verdict(Decision.ESCALATE, reason=Reason.NON_OBEDIENT_LIKELY)
        if cfg.branch_rule:
            branch = self.unresolved_branch(belief)
            if branch is not None:
                return Verdict(Decision.ESCALATE, suspect=branch, reason=Reason.ONU_OR_DROP_FIBRE)
        w = cfg.stall_tests
        if len(confidence_history) > w:
            gain = max(confidence_history[-w:]) - max(confidence_history[:-w])
            drop = (min(entropy_history[:-w]) - min(entropy_history[-w:])) if len(entropy_history) > w else 0.0
            if gain < cfg.stall_min_gain and drop < cfg.stall_min_entropy_drop:
                return Verdict(Decision.ESCALATE, reason=Reason.STALLED)
        return Verdict(Decision.CONTINUE)

    def unresolved_branch(self, belief: BeliefEngine) -> int | None:
        """ONU i if the fault almost surely sits at ONU i's branch but no test can
        settle whether it is the ONU (rogue) or its drop fibre.

        Fires when P(rogue i) + P(drop fault at i) >= tau while the part of
        "rogue i" that a pause-grant or silent-window test could still separate
        from a drop fault (a grant-independent rogue) is below 1 - tau. What is
        left, a grant-tied rogue versus a drop fault, gives identical yes/no
        evidence under every V1.1 action (both stop exactly when ONU i loses
        its grant), so more tests cannot reach tau. The threshold reuses tau;
        no new parameter.
        """
        if not belief.has_fault_hypotheses:
            return None
        loc = belief.location_array()
        i = int(np.argmax(loc))
        if loc[i] >= self.cfg.tau and belief.separable_rogue_array()[i] < 1.0 - self.cfg.tau:
            return i + 1
        return None

    def judge_confirmation(self, belief: BeliefEngine, suspect: int, bayes_factor: float) -> Verdict:
        """After the confirmation tests are folded into ``belief``."""
        top, p_top = belief.top_suspect()
        if top == suspect and p_top >= self.cfg.tau and bayes_factor >= self.cfg.min_confirm_bayes_factor:
            return Verdict(Decision.REPORT, suspect=suspect, reason=Reason.CONFIRMED)
        self.failed_confirmations += 1
        if self.failed_confirmations >= self.cfg.max_failed_confirmations:
            return Verdict(Decision.ESCALATE, reason=Reason.CONFIRMATION_FAILED)
        return Verdict(Decision.CONTINUE)
