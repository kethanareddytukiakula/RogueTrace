import numpy as np
import pytest

from roguetrace.beliefs import BeliefEngine, build_hypotheses
from roguetrace.planner import (
    CostModel,
    GreedyPlanner,
    PlannerConfig,
    candidate_actions,
    candidate_groups,
    expected_entropy_after,
)
from roguetrace.sim import DisableGroup, PassiveObserve, SilentWindow


def worked_example():
    hyps = build_hypotheses(4, d_values=(0.5,), include_disobedient=False, include_no_rogue=False)
    return BeliefEngine(4, eps=0.05, q=0.9, hypotheses=hyps)


def test_proposal_next_test_separates_onu_1_from_2():
    """Worked example: after a quiet disable of {1, 2}, the next test should split 1 from 2."""
    b = worked_example()
    b.update({1, 2}, 4, 0)
    best = GreedyPlanner(PlannerConfig(lam=0.0, include_observe=False, windows=(4,))).propose(b)
    assert len(best.action.group & {1, 2}) == 1


def test_information_gain_is_non_negative_and_bounded():
    b = BeliefEngine(8)
    h = b.entropy_bits()
    for a in candidate_actions(b, PlannerConfig()):
        e = expected_entropy_after(b, a)
        assert -1e-9 <= h - e <= h + 1e-9


def test_halving_beats_single_on_uniform_prior():
    b = worked_example()
    p = GreedyPlanner(PlannerConfig(lam=0.0, include_observe=False, windows=(8,)))
    half = p.score(b, DisableGroup({1, 2}, 8)).info_gain
    single = p.score(b, DisableGroup({1}, 8)).info_gain
    assert half > single


def test_candidates_are_singles_halves_and_observe():
    b = BeliefEngine(6)
    groups = candidate_groups(b, PlannerConfig())
    assert sum(len(g) == 1 for g in groups) == 6
    assert sum(len(g) == 3 for g in groups) == 2
    acts = candidate_actions(b, PlannerConfig(windows=(4,)))
    assert any(isinstance(a, PassiveObserve) for a in acts)


def test_cleared_onus_leave_the_suspect_list():
    b = BeliefEngine(8)
    b.update({5, 6, 7, 8}, 16, 14)    # interference continued: 5..8 nearly cleared
    groups = candidate_groups(b, PlannerConfig())
    assert all(g <= {1, 2, 3, 4} for g in groups)


def test_cost_model_counts_expected_healthy_onu_seconds():
    c = CostModel(time_weight=0.0, disruption_weight=1.0)
    probs = np.array([0.5, 0.1, 0.0, 0.0])
    assert c.cost(DisableGroup({1, 2}, 4), probs, 1.0) == pytest.approx((0.5 + 0.9) * 4)
    assert c.cost(PassiveObserve(4), probs, 1.0) == 0.0


def test_lambda_trades_gain_for_cost_and_ratio_mode():
    b = BeliefEngine(8)
    cheap = GreedyPlanner(PlannerConfig(lam=1000.0)).propose(b)
    assert isinstance(cheap.action, PassiveObserve)       # disruption-free once cost dominates
    ratio = GreedyPlanner(PlannerConfig(score="ratio")).propose(b)
    assert ratio.score == pytest.approx(ratio.info_gain / ratio.cost)
    with pytest.raises(ValueError):
        GreedyPlanner(PlannerConfig(score="other"))


def test_allowed_filter_and_unsupported_actions():
    b = BeliefEngine(4)
    p = GreedyPlanner()
    assert p.propose(b, allowed=lambda a: False) is None
    only_observe = p.propose(b, allowed=lambda a: isinstance(a, PassiveObserve))
    assert isinstance(only_observe.action, PassiveObserve)
    with pytest.raises(ValueError):
        expected_entropy_after(b, SilentWindow(2))
