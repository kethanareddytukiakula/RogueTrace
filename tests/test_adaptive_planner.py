"""V1.2 planner, hard safety limits, mismatch check, investigation loop and study runner."""

import math
from dataclasses import replace

import numpy as np
import pytest

from roguetrace.adaptive import (
    MODEL_MISMATCH,
    AdaptiveConfig,
    AdaptivePlanner,
    AdaptivePlannerConfig,
    DiagnosticCost,
    MismatchConfig,
    SafetyLimits,
    make_adaptive_belief,
    run_adaptive,
)
from roguetrace.environment import Budget, SimEnvironment, ungranted_onus
from roguetrace.sim import (
    DisableGroup,
    EmissionMode,
    PassiveObserve,
    PauseGrants,
    PonSimulator,
    SilentWindow,
    SlotReassignment,
)
from roguetrace.sim.suite import ATTACKERS, CORE, SUITE, suite_scenario
from roguetrace.study import DEV_SEEDS, STUDY_METHODS, V12, VALIDATION_SEEDS, StudyConfig, frozen_settings, run_cell, run_scenario


def after(actions, scenario="random_intermittent", seed=1, n=16):
    b = make_adaptive_belief(n, AdaptiveConfig())
    sim = PonSimulator(suite_scenario(scenario, seed, n))
    for a in actions:
        b.update(a, sim.run(a).observations)
    return b


# ---- hard limits ---------------------------------------------------------------------
@pytest.mark.parametrize("action,limits,word", [
    (DisableGroup(range(1, 6), 4), SafetyLimits(), "group of 5"),
    (PauseGrants(range(1, 4), 4), SafetyLimits(max_group_size=2), "group of 3"),
    (DisableGroup({1, 2, 3, 4}, 16), SafetyLimits(max_test_disruption_onu_s=60), "per test"),
    (SilentWindow(4), SafetyLimits(max_test_disruption_onu_s=60), "per test"),
    (SilentWindow(1), SafetyLimits(prohibited=frozenset({"silent_window"})), "prohibited"),
])
def test_hard_limits_refuse(action, limits, word):
    assert word in limits.check(action, 16, 1.0, 0.0)


def test_cumulative_budget_is_hard():
    lim = SafetyLimits(disruption_budget_per_onu_s=2.0)  # 32 ONU-s for 16 ONUs
    assert lim.check(DisableGroup({1}, 8), 16, 1.0, 24.0) is None
    assert "budget" in lim.check(DisableGroup({1}, 8), 16, 1.0, 25.0)
    assert lim.check(PassiveObserve(100), 16, 1.0, 32.0) is None


class _Oracle(AdaptivePlanner):
    """Pretends that every disruptive test is hugely informative."""

    def expected_entropy(self, belief, action, lengths, step=0):
        gain = 1000.0 if ungranted_onus(action, belief.space.n_onus) else 0.0
        return 1000.0, {k: 1000.0 - gain for k in lengths}


def test_no_amount_of_information_buys_back_a_forbidden_test():
    lim = SafetyLimits(max_group_size=1, max_test_disruption_onu_s=8, prohibited=frozenset({"pause_grants", "silent_window"}))
    ranked = _Oracle(AdaptivePlannerConfig(lam=0.0, limits=lim)).evaluate(after([PassiveObserve(8)]))
    usable = [c for c in ranked if c.refused is None]
    assert any(isinstance(c.action, DisableGroup) for c in usable)
    for c in usable:
        assert not isinstance(c.action, (PauseGrants, SilentWindow))
        assert ungranted_onus(c.action, 16) <= 1 and ungranted_onus(c.action, 16) * c.action.windows <= 8
    none_left = _Oracle(AdaptivePlannerConfig(limits=lim)).evaluate(after([PassiveObserve(8)]), spent_onu_s=lim.budget(16))
    assert all(ungranted_onus(c.action, 16) == 0 for c in none_left if c.refused is None)


@pytest.mark.parametrize("n", [16, 64])
def test_limits_hold_in_whole_investigations(n):
    lim = SafetyLimits(max_group_fraction=0.125, max_test_disruption_onu_s=40, disruption_budget_per_onu_s=3.0)
    cfg = StudyConfig(adaptive=AdaptiveConfig(planner=AdaptivePlannerConfig(lam=0.0, limits=lim)))
    for kind in ("random_intermittent", "feeder_fault"):
        out, rec, _ = run_scenario(suite_scenario(kind, 4, n), V12, cfg)
        assert out.disrupted_onu_s <= 3.0 * n
        assert all(s.disrupted_onu_s <= 40 and len(s.group) <= n // 8 for s in out.steps)


# ---- cost ------------------------------------------------------------------------------
def test_cost_grows_with_onus_time_and_severity():
    cost, p = DiagnosticCost(), np.zeros(16)
    c = lambda a: cost.breakdown(a, p, 1.0)["cost"]
    assert c(DisableGroup({1, 2}, 8)) > c(DisableGroup({1}, 8)) > c(DisableGroup({1}, 4)) > c(PassiveObserve(4))
    assert c(DisableGroup({1, 2}, 8)) > c(PauseGrants({1, 2}, 8))  # severity
    assert c(SlotReassignment(range(1, 17), windows=8)) > c(PassiveObserve(8))
    b = cost.breakdown(DisableGroup({1, 2}, 8), np.r_[1.0, np.zeros(15)], 1.0)
    assert b["healthy_onus"] == 1 and b["healthy_onu_s"] == 8  # a certain rogue is not a healthy ONU


def test_larger_lambda_never_picks_a_more_disruptive_test():
    b = after([PassiveObserve(32)], "feeder_fault")
    lost = []
    for lam in (0.0, 1.0, 20.0):
        best = AdaptivePlanner(AdaptivePlannerConfig(lam=lam)).evaluate(b)[0]
        lost.append(best.healthy_onu_s)
    assert lost == sorted(lost, reverse=True) and lost[-1] == 0


# ---- look-ahead -------------------------------------------------------------------------
def test_look_ahead_is_reproducible_and_leaves_beliefs_alone():
    b = after([PassiveObserve(16)])
    w = b.weights.copy()
    p = AdaptivePlanner()
    one, two = p.evaluate(b, step=3), p.evaluate(b, step=3)
    assert [(c.action, c.info_gain) for c in one] == [(c.action, c.info_gain) for c in two]
    assert np.array_equal(w, b.weights)
    ok = [c.score for c in one if c.refused is None]
    assert all(x >= y - 1e-9 for x, y in zip(ok, ok[1:]))


def test_slot_move_is_chosen_when_it_is_what_separates_the_causes():
    """Drop fault: after passive observation 'drop of i' and 'overrun by i-1' tie. A slot move costs nobody service."""
    b = after([PassiveObserve(32)], "drop_fault", seed=2)
    best = AdaptivePlanner().evaluate(b)[0]
    assert isinstance(best.action, SlotReassignment) and best.healthy_onu_s == 0
    gain = {type(c.action): c.info_gain for c in AdaptivePlanner().evaluate(b) if c.refused is None}
    assert gain[SlotReassignment] > gain[PassiveObserve] + 0.3


def test_slot_moves_can_be_switched_off():
    ranked = AdaptivePlanner(AdaptivePlannerConfig(slot_moves=False)).evaluate(after([PassiveObserve(8)]))
    assert not any(isinstance(c.action, SlotReassignment) for c in ranked)


# ---- investigations -----------------------------------------------------------------------
def share(kind, seeds, want, cfg=None, n=16):
    recs = [run_scenario(suite_scenario(kind, s, n), V12, cfg)[1] for s in seeds]
    return sum(want(r) for r in recs) / len(recs)


def test_stuck_laser_found_without_touching_healthy_customers():
    out, rec, _ = run_scenario(suite_scenario("continuous", 0), V12)
    assert rec["result"] == "correct" and rec["healthy_onu_s"] == 0 and rec["confidence"] > 0.95


def test_each_activity_pattern_is_tested_separately_without_false_blame():
    kinds, seeds = ("random_intermittent", "periodic", "bursty", "grant_tied"), range(8)
    recs = {k: [run_scenario(suite_scenario(k, s), V12)[1] for s in seeds] for k in kinds}
    named = {k: sum(r["result"] == "correct" for r in v) / len(seeds) for k, v in recs.items()}
    assert all(p >= 0.25 for p in named.values()), named
    assert np.mean(list(named.values())) >= 0.6, named
    assert sum(r["result"] == "false_id" for v in recs.values() for r in v) <= 1


@pytest.mark.parametrize("kind", ["drop_fault", "feeder_fault", "no_rogue", "noisy_link"])
def test_no_onu_is_blamed_when_none_is_at_fault(kind):
    assert share(kind, range(8), lambda r: r["verdict"] == "rogue") == 0


def test_rogue_that_ignores_commands_is_escalated_not_confirmed():
    recs = [run_scenario(suite_scenario("non_obedient", s), V12)[1] for s in range(12)]
    assert sum(r["verdict"] == "rogue" for r in recs) <= 1
    assert any(r["reason"] == "non_obedient_likely" and r["lead_correct"] for r in recs)


def test_mismatch_check_flags_two_faults_at_once_and_blocks_a_report():
    recs = [run_scenario(suite_scenario("rogue_plus_drop", s), V12)[1] for s in range(8)]
    flagged = [r for r in recs if r["mismatch_flag"]]
    assert len(flagged) >= 3 and all(r["reason"] == MODEL_MISMATCH and r["verdict"] == "inconclusive" for r in flagged)
    quiet = replace(AdaptiveConfig(), mismatch=MismatchConfig(enabled=False))
    out, rec, _ = run_scenario(suite_scenario("rogue_plus_drop", flagged[0]["seed"]), V12, StudyConfig(adaptive=quiet))
    assert out.reason != MODEL_MISMATCH


def test_mismatch_check_stays_quiet_when_the_model_is_right():
    assert share("random_intermittent", range(12), lambda r: r["mismatch_flag"]) <= 1 / 12


def test_budget_exhaustion_ends_in_an_escalation():
    env = SimEnvironment(PonSimulator(suite_scenario("random_intermittent", 1)), Budget(max_tests=1))
    out = run_adaptive(env)
    assert out.verdict == "inconclusive" and out.reason == "budget_used_up" and out.onu is None and out.n_tests == 1


def test_trace_explains_the_choice():
    out, _, _ = run_scenario(suite_scenario("feeder_fault", 1), V12, trace=True)
    plans = [s.extra["candidates"] for s in out.steps if s.purpose == "test"]
    assert plans and any(c["refused"] for c in plans[0]) and any(not math.isnan(c["info_gain"]) for c in plans[0])
    assert len(out.cause_history) == out.n_tests + 1 and len(out.cause_history[0]) == 2 * 16 + 2


# ---- study runner ---------------------------------------------------------------------------
def test_seed_ranges_never_overlap():
    from roguetrace.evaluation import REPORTING_SEEDS, TUNING_SEEDS

    ranges = [set(DEV_SEEDS), set(VALIDATION_SEEDS), set(TUNING_SEEDS), set(REPORTING_SEEDS)]
    assert sum(map(len, ranges)) == len(set().union(*ranges))


@pytest.mark.parametrize("name", SUITE)
def test_suite_scenarios_are_reproducible_and_serialisable(name):
    a = suite_scenario(name, 5, 32)
    assert a == suite_scenario(name, 5, 32) == type(a).from_json(a.to_json())
    assert (name in ATTACKERS) or a.kind == name
    if name == "grant_tied":
        assert a.rogue.mode is EmissionMode.GRANT_TIED


def test_all_methods_see_the_same_network():
    recs = [run_cell(("bursty", 7, 16, m)) for m in STUDY_METHODS]
    assert len({(r["rogue_onu"], r["alarm"]) for r in recs}) == 1
    assert {r["method"] for r in recs} == set(STUDY_METHODS)
    assert run_cell(("bursty", 7, 16, V12)) == recs[0]


def test_earlier_versions_keep_their_published_settings():
    s = frozen_settings()
    assert s["roguetrace_v1"].roguetrace.model == "v1" and s["roguetrace_v1.1"].roguetrace.planner.lam == 0.5
    assert set(CORE) <= set(SUITE)
