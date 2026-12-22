"""One RogueTrace investigation cycle (proposal section 7).

1. Interference is detected (see :mod:`roguetrace.detection`).
2. Beliefs are set to the prior.
3. The planner proposes a test and the safety filter checks it.
4. The simulator runs it and returns observations.
5. Beliefs are updated and logged.
6. The stopping policy reports, escalates or repeats.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .beliefs import BeliefEngine, build_hypotheses, uniform_prior, DEFAULT_D_GRID, DEFAULT_P_NO_ROGUE, DEFAULT_P_OBEY
from .environment import ActionRefused, SimEnvironment
from .models import DEFAULT_MODEL, get_model
from .outcome import INCONCLUSIVE, NO_ROGUE, ROGUE, Outcome, finish
from .planner import GreedyPlanner, PlannerConfig, belief_evidence
from .sim import Action
from .stopping import (
    Decision,
    Reason,
    StoppingConfig,
    StoppingPolicy,
    confirmation_actions,
    confirmation_bayes_factor,
)


@dataclass(frozen=True)
class RogueTraceConfig:
    """Everything RogueTrace assumes. eps and q are the *model's* values,
    which may differ from the simulator's (model-mismatch studies)."""

    eps: float = 0.05
    q: float = 0.9
    d_values: tuple[float, ...] = DEFAULT_D_GRID
    p_no_rogue: float = DEFAULT_P_NO_ROGUE
    p_obey: float = DEFAULT_P_OBEY
    planner: PlannerConfig = field(default_factory=PlannerConfig)
    stopping: StoppingConfig = field(default_factory=StoppingConfig)
    model: str = DEFAULT_MODEL  # "v1" or "v1.1", see roguetrace.models

    def __post_init__(self) -> None:
        get_model(self.model)  # raises on an unknown model name


def make_belief(n_onus: int, cfg: RogueTraceConfig) -> BeliefEngine:
    hyps = build_hypotheses(n_onus, d_values=cfg.d_values)
    prior = uniform_prior(hyps, p_no_rogue=cfg.p_no_rogue, p_obey=cfg.p_obey)
    return BeliefEngine(n_onus, eps=cfg.eps, q=cfg.q, hypotheses=hyps, prior=prior, tie_tol=get_model(cfg.model).tie_tol)


def _observe(belief: BeliefEngine, env: SimEnvironment, action: Action, purpose: str, **extra) -> tuple[frozenset[int], int, int]:
    result = env.run(action, purpose=purpose, **extra)
    group, k = belief_evidence(action)
    x = result.errored_windows
    belief.update(group, k, x)
    env.steps[-1].extra["culprit_after"] = belief.culprit_distribution().tolist()
    env.steps[-1].extra["entropy_after"] = belief.entropy_bits()
    return group, k, x


def run_roguetrace(env: SimEnvironment, cfg: RogueTraceConfig | None = None) -> Outcome:
    cfg = cfg or RogueTraceConfig()
    belief = make_belief(env.n_onus, cfg)
    planner = GreedyPlanner(cfg.planner)
    policy = StoppingPolicy(cfg.stopping)
    history = [belief.culprit_distribution().tolist()]
    confidence = [max(history[-1])]
    entropy = [belief.entropy_bits()]

    def done(verdict: str, onu: int | None, reason: Reason) -> Outcome:
        conf = belief.onu_probabilities()[onu] if onu is not None else None
        return finish(env, "roguetrace", verdict, onu, reason.value, confidence=conf, belief_history=history)

    while True:
        verdict = policy.check(belief, confidence, entropy)
        if verdict.decision is Decision.ESCALATE:
            out = NO_ROGUE if verdict.reason is Reason.NO_ROGUE_LIKELY else INCONCLUSIVE
            return done(out, None, verdict.reason)

        if verdict.decision is Decision.CONFIRM:
            suspect = verdict.suspect
            tests = confirmation_actions(suspect, cfg.stopping)
            if not all(env.allowed(a) for a in tests) or env.tests_run + len(tests) > env.budget.test_limit(env.n_onus):
                return done(INCONCLUSIVE, None, Reason.BUDGET)
            before = belief.copy()
            results = []
            try:
                for a in tests:
                    results.append(_observe(belief, env, a, "confirm", suspect=suspect))
                    history.append(belief.culprit_distribution().tolist())
            except ActionRefused:  # combined time or disruption of the pair ran over
                return done(INCONCLUSIVE, None, Reason.BUDGET)
            bf = confirmation_bayes_factor(before, suspect, results)
            env.steps[-1].extra["bayes_factor"] = bf
            judged = policy.judge_confirmation(belief, suspect, bf)
            if judged.decision is Decision.REPORT:
                return done(ROGUE, suspect, Reason.CONFIRMED)
            if judged.decision is Decision.ESCALATE:
                return done(INCONCLUSIVE, None, judged.reason)
        else:
            best = planner.propose(belief, env.allowed)
            if best is None:
                reason = Reason.BUDGET if env.tests_run > 0 else Reason.NO_PERMITTED_TEST
                return done(INCONCLUSIVE, None, reason)
            _observe(belief, env, best.action, "test", info_gain=best.info_gain, cost=best.cost, score=best.score)
            history.append(belief.culprit_distribution().tolist())
        confidence.append(max(history[-1]))
        entropy.append(belief.entropy_bits())
