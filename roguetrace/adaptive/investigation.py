"""The V1.2 investigation loop: plan, check, test, update, decide.

Decisions, in the order they are checked after every test:

1. the data do not fit any hypothesis (mismatch check)  -> escalate
2. one ONU has P >= tau:
     - it most likely ignores disable commands          -> escalate, naming the
       branch to inspect. A disable test cannot confirm such a rogue, so the
       system does not claim an identification.
     - otherwise run the confirmation tests; report only if they agree
3. no ONU is at fault (P >= tau_no_onu) and the cause is
   clear (one cause >= tau_cause)                        -> close as fibre fault / nothing
4. no permitted test is worth running, beliefs have stopped improving, or a
   budget is used up                                     -> escalate with the best lead

The confirmation has an *intervention* in it: switch the suspect off
(interference must stop) and back on (it must return). For a grant-tied
suspect the second half puts an idle gap after its slot, where an overrun
shows as light and a fibre fault cannot. A joint Bayes factor of at least
``min_bayes_factor`` in favour of the suspect is required, on the
confirmation windows alone.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from ..environment import ActionRefused, SimEnvironment
from ..outcome import INCONCLUSIVE, NO_ROGUE, ROGUE, Outcome, finish
from ..sim import Action, DisableGroup, PassiveObserve, SlotReassignment
from ..stopping import Reason
from .engine import AdaptiveBelief
from .hypotheses import HypothesisSpace, SpacePrior
from .likelihood import ObservationModel
from .mismatch import MismatchConfig, MismatchMonitor
from .planner import AdaptivePlanner, AdaptivePlannerConfig, Candidate

log = logging.getLogger(__name__)

MODEL_MISMATCH = "model_mismatch"


@dataclass(frozen=True)
class AdaptivePolicy:
    tau: float = 0.95                 # proposal
    tau_no_onu: float = 0.95
    tau_cause: float = 0.9
    tau_ignores: float = 0.8
    min_bayes_factor: float = 3.0
    confirm_windows: tuple[int, int] = (10, 32)  # shortest and longest confirmation leg
    max_failed_confirmations: int = 3
    min_gain: float = 0.02            # bits: below this no test is worth running
    stall_tests: int = 12
    stall_entropy_drop: float = 0.1


@dataclass(frozen=True)
class AdaptiveConfig:
    """Everything the V1.2 method assumes. eps and q are the model's values and
    may differ from the simulator's (model-mismatch studies)."""

    eps: float = 0.05
    q: float = 0.9
    leak: float = 2e-3
    prior: SpacePrior = field(default_factory=SpacePrior)
    planner: AdaptivePlannerConfig = field(default_factory=AdaptivePlannerConfig)
    policy: AdaptivePolicy = field(default_factory=AdaptivePolicy)
    mismatch: MismatchConfig = field(default_factory=MismatchConfig)
    # Ablation switches
    use_location: bool = True
    use_bursts: bool = True


def make_adaptive_belief(n_onus: int, cfg: AdaptiveConfig) -> AdaptiveBelief:
    space = HypothesisSpace(n_onus, cfg.prior, bursty=cfg.use_bursts)
    return AdaptiveBelief(ObservationModel(space, cfg.eps, cfg.q, cfg.leak, cfg.use_location))


def confirmation_tests(belief: AdaptiveBelief, suspect: int, policy: AdaptivePolicy, attempt: int = 0) -> list[Action]:
    """Suspect off, then suspect back on. The length grows as the suspected
    activity gets rarer: k ~ 3 / (duty q) windows give about a 95% chance that
    a different, still active source would have shown itself."""
    prof = belief.suspect_profile(suspect)
    lo, hi = policy.confirm_windows
    k = math.ceil(3.0 / max(prof["duty"] * belief.model.q, 1e-3))
    k = min(hi, max(lo, k) * (attempt + 1))
    second: Action = PassiveObserve(k)
    if prof["tied"] > 0.5:
        second = SlotReassignment(range(1, belief.space.n_onus + 1), {suspect}, k)
    return [DisableGroup({suspect}, k), second]


def _log_odds(belief: AdaptiveBelief, suspect: int) -> float:
    """log P(suspect) / P(not suspect). Both sides are summed directly, because
    1 - P loses all precision once P is within rounding of 1."""
    w = belief.instance_probs()
    mine = belief.space.cause == suspect - 1
    return math.log(max(float(w[mine].sum()), 1e-300)) - math.log(max(float(w[~mine].sum()), 1e-300))


def _summary(c: Candidate) -> dict:
    from ..environment import action_label
    return {"test": action_label(c.action), "info_gain": c.info_gain, "cost": c.cost, "score": c.score,
            "healthy_onu_s": c.healthy_onu_s, "refused": c.refused}


def run_adaptive(env: SimEnvironment, cfg: AdaptiveConfig | None = None, trace: bool = False) -> Outcome:
    """Investigate with the V1.2 method. ``trace`` keeps every candidate's score in the step log."""
    cfg = cfg or AdaptiveConfig()
    n, policy = env.n_onus, cfg.policy
    belief = make_adaptive_belief(n, cfg)
    monitor = MismatchMonitor(cfg.mismatch)
    planner = AdaptivePlanner(cfg.planner)
    limits = cfg.planner.limits
    history = [belief.culprit_distribution().tolist()]
    causes = [belief.cause_probs().tolist()]
    entropy = [belief.entropy_bits()]
    failed = 0

    def refusal(a: Action) -> str | None:
        return limits.check(a, n, env.window_s, env.disrupted_onu_s) or env.refusal(a)

    def run(action: Action, purpose: str, **extra) -> None:
        result = env.run(action, purpose=purpose, **extra)
        monitor.update(belief, action, result.observations)
        history.append(belief.culprit_distribution().tolist())
        causes.append(belief.cause_probs().tolist())
        entropy.append(belief.entropy_bits())
        victims: dict[int, int] = {}
        for o in result.observations:
            for v in o.errored_onus:
                victims[v] = victims.get(v, 0) + 1
        env.steps[-1].extra.update(culprit_after=history[-1], causes_after=causes[-1], entropy_after=entropy[-1],
                                   mechanisms_after=belief.mechanism_probs(), mismatch_z=monitor.z,
                                   victims=dict(sorted(victims.items())))

    def done(verdict: str, reason: str, onu: int | None = None) -> Outcome:
        c, p = belief.top_cause()
        if c < 2 * n:
            hint = f"rogue:{c + 1}" if c < n else f"drop:{c - n + 1}"
        else:
            hint = "feeder" if c == 2 * n else "none"
        out = finish(env, "roguetrace_v12", verdict, onu, reason, confidence=float(belief.rogue_probs()[onu - 1]) if onu else None,
                     belief_history=history, location_hint=hint, location_prob=p)
        out.cause_history = causes
        out.mismatch_z = monitor.worst
        out.mismatch_flag = monitor.flagged
        log.debug("%s: %s (%s) after %d tests", env.sim.scenario.name, verdict, reason, env.tests_run)
        return out

    while True:
        if monitor.flagged:
            return done(INCONCLUSIVE, MODEL_MISMATCH)
        suspect, p_top = belief.top_suspect()
        if p_top >= policy.tau:
            if belief.suspect_profile(suspect)["ignores_disable"] >= policy.tau_ignores:
                return done(INCONCLUSIVE, Reason.NON_OBEDIENT_LIKELY.value)
            if failed >= policy.max_failed_confirmations:
                return done(INCONCLUSIVE, Reason.CONFIRMATION_FAILED.value)
            tests = confirmation_tests(belief, suspect, policy, failed)
            before = _log_odds(belief, suspect)
            try:
                for a in tests:
                    why = refusal(a)
                    if why:
                        raise ActionRefused(why)
                    run(a, "confirm", suspect=suspect)
            except ActionRefused:
                return done(INCONCLUSIVE, Reason.BUDGET.value)
            now, p_now = belief.top_suspect()
            # Change in odds = P(confirmation data | suspect) / P(data | not suspect).
            bf = math.exp(min(_log_odds(belief, suspect) - before, 700.0))
            env.steps[-1].extra["bayes_factor"] = bf
            if monitor.flagged:
                return done(INCONCLUSIVE, MODEL_MISMATCH)
            ignores = belief.suspect_profile(suspect)["ignores_disable"]
            # The command itself must have had an effect: location evidence
            # alone never counts as a confirmation.
            if now == suspect and p_now >= policy.tau and ignores <= 1.0 - policy.tau_ignores and bf >= policy.min_bayes_factor:
                return done(ROGUE, Reason.CONFIRMED.value, suspect)
            if ignores < policy.tau_ignores:
                failed += 1
            continue
        cause, p_cause = belief.top_cause()
        if belief.p_no_onu() >= policy.tau_no_onu and cause >= n and p_cause >= policy.tau_cause:
            reason = Reason.NO_ROGUE_LIKELY if cause == 2 * n + 1 else Reason.FIBRE_FAULT_LIKELY
            return done(NO_ROGUE, reason.value)
        w = policy.stall_tests
        stalled = len(entropy) > w and min(entropy[:-w]) - min(entropy[-w:]) < policy.stall_entropy_drop

        ranked = planner.evaluate(belief, env.window_s, env.disrupted_onu_s, env.refusal, step=env.tests_run)
        usable = [c for c in ranked if c.refused is None]
        if not usable:
            why = Reason.BUDGET
        elif stalled or max(c.info_gain for c in usable) < policy.min_gain or usable[0].score <= 0:
            why = Reason.STALLED
        else:
            best = usable[0]
            extra = {"candidates": [_summary(c) for c in ranked]} if trace else {}
            run(best.action, "test", info_gain=best.info_gain, cost=best.cost, score=best.score, **extra)
            continue
        if belief.p_no_onu() >= policy.tau_no_onu:  # no ONU at fault, but which fibre is unclear
            return done(NO_ROGUE, Reason.FIBRE_FAULT_LIKELY.value)
        branch = belief.rogue_probs() + belief.drop_probs()
        if branch.max() >= policy.tau:
            return done(INCONCLUSIVE, Reason.ONU_OR_DROP_FIBRE.value)
        return done(INCONCLUSIVE, why.value)
