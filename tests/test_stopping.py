import pytest

from roguetrace.beliefs import BeliefEngine
from roguetrace.stopping import (
    Decision,
    Reason,
    StoppingConfig,
    StoppingPolicy,
    confirmation_actions,
    confirmation_bayes_factor,
)


def confident_engine(onu=2):
    eng = BeliefEngine(4)
    others = {1, 2, 3, 4} - {onu}
    for g in others:
        eng.update({g}, 16, 14)
    eng.update({onu}, 16, 0)
    return eng


def test_tau_is_095_and_crossing_it_asks_for_confirmation():
    assert StoppingConfig().tau == 0.95
    eng = confident_engine()
    assert eng.top_suspect()[1] >= 0.95
    v = StoppingPolicy().check(eng, [0.3, 0.99])
    assert v.decision is Decision.CONFIRM and v.suspect == 2


def test_report_needs_tau_and_agreeing_confirmation():
    eng = confident_engine()
    pol = StoppingPolicy()
    assert pol.judge_confirmation(eng, 2, bayes_factor=10.0).decision is Decision.REPORT
    # Uninformative confirmation does not "agree".
    assert pol.judge_confirmation(eng, 2, bayes_factor=1.0).decision is Decision.CONTINUE
    assert pol.judge_confirmation(eng, 2, bayes_factor=1.0).reason is Reason.CONFIRMATION_FAILED


def test_bayes_factor_direction():
    eng = BeliefEngine(4)
    eng.update({2, 3, 4}, 8, 8)  # points at ONU 1
    agree = [(frozenset({1}), 8, 0), (frozenset(), 8, 8)]       # stops when disabled, returns after
    disagree = [(frozenset({1}), 8, 8), (frozenset(), 8, 8)]    # continues while disabled
    assert confirmation_bayes_factor(eng, 1, agree) > 3
    assert confirmation_bayes_factor(eng, 1, disagree) < 1
    a = confirmation_actions(1, StoppingConfig())
    assert [type(x).__name__ for x in a] == ["DisableGroup", "PassiveObserve"]


def test_escalates_when_no_rogue_or_disobedient_likely():
    eng = BeliefEngine(4)
    for _ in range(6):
        eng.update(set(), 16, 0)
    assert StoppingPolicy().check(eng, [0.2]).reason is Reason.NO_ROGUE_LIKELY
    eng = BeliefEngine(4)
    for g in ({1}, {2}, {3}, {4}, {1, 2}, {3, 4}):
        eng.update(g, 16, 15)
    assert eng.p_disobedient() > 0.8
    assert StoppingPolicy().check(eng, [0.2]).reason is Reason.NON_OBEDIENT_LIKELY


def test_stall_rule_uses_confidence_and_entropy():
    pol = StoppingPolicy(StoppingConfig(stall_tests=3))
    eng = BeliefEngine(4)
    flat = [0.3] * 5
    assert pol.check(eng, flat, [2.0] * 5).reason is Reason.STALLED
    assert pol.check(eng, flat, [2.0, 2.0, 1.5, 1.4, 1.3]).decision is Decision.CONTINUE
