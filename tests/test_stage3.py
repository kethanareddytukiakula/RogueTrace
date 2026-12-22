"""V1.1 Stage 3: fibre-fault and grant-tied hypotheses, pause-grant and silent-window
tests, and their integration into inference, planning and stopping.

Simulator-level behaviour of drop/feeder faults, grant-tied rogues, pause grants
and silent windows is covered in tests/sim/test_simulator.py; these tests check
the inference side against it.
"""

import itertools

import numpy as np
import pytest

from roguetrace.beliefs import (
    DROP,
    FEEDER,
    ROGUE,
    ROGUE_TIED,
    BeliefEngine,
    ClassPrior,
    Hypothesis,
    build_hypotheses_v11,
    class_prior,
    window_probability,
)
from roguetrace.environment import Budget, SafetyFilter, SimEnvironment
from roguetrace.evaluation import MethodConfigs, fault_category, run_trial
from roguetrace.investigation import RogueTraceConfig, make_belief, run_roguetrace
from roguetrace.planner import CostModel, GreedyPlanner, PlannerConfig, action_evidence, candidate_actions
from roguetrace.sim import (
    DisableGroup,
    EmissionMode,
    FaultLocation,
    FibreFault,
    PassiveObserve,
    PauseGrants,
    PonSimulator,
    RandomIntermittent,
    RogueSpec,
    Scenario,
    SilentWindow,
    SlotReassignment,
    generate_scenario,
)
from roguetrace.stopping import Decision, Reason, StoppingConfig, StoppingPolicy, confirmation_actions

N = 8
EPS, Q = 0.05, 0.9
V11 = RogueTraceConfig(model="v1.1")


def engine(n=N, **kw):
    hyps = build_hypotheses_v11(n)
    return BeliefEngine(n, hypotheses=hyps, prior=class_prior(hyps, **kw), tie_tol=1e-12)


def scenario(rogue=None, faults=(), n=N, seed=5):
    return Scenario(name=f"stage3-{seed}", kind="test", seed=seed, n_onus=n, rogue=rogue, faults=faults, eps=EPS, q=Q)


# ---- hypotheses and prior --------------------------------------------------------
def test_hypothesis_space_and_validation():
    hyps = build_hypotheses_v11(N)
    by_mech = {m: [h for h in hyps if h.mechanism == m] for m in (ROGUE, ROGUE_TIED, DROP, FEEDER)}
    assert len(by_mech[ROGUE]) == N * 4 * 2 + 1          # V1 rogues (obey / disobey) + "no rogue"
    assert len(by_mech[ROGUE_TIED]) == N * 4 and len(by_mech[DROP]) == N * 4 and len(by_mech[FEEDER]) == 4
    assert sorted({h.d for h in by_mech[DROP]}) == pytest.approx([0.09, 0.27, 0.45, 0.81])
    assert not any(h.blames_onu for h in by_mech[DROP] + by_mech[FEEDER])
    with pytest.raises(ValueError):
        Hypothesis(3, 0.5, True, FEEDER)          # a feeder fault sits at no ONU
    with pytest.raises(ValueError):
        Hypothesis(None, 0.5, True, DROP)         # a drop fault needs an ONU
    with pytest.raises(ValueError):
        Hypothesis(3, 0.5, False, ROGUE_TIED)     # obedience is irrelevant for grant-tied rogues
    with pytest.raises(ValueError):
        Hypothesis(3, 0.5, True, "laser")


def test_class_prior_masses_and_normalisation():
    b = engine()
    assert b.probs.sum() == pytest.approx(1.0, abs=1e-12)
    for cls, mass in ClassPrior().as_dict().items():
        assert b.class_masses()[cls] == pytest.approx(mass, abs=1e-12)
    assert b.p_no_rogue() == pytest.approx(0.05 + 0.10 + 0.10)   # no ONU device at fault: none + feeder + drop
    assert b.location_array().sum() == pytest.approx(0.75 + 0.10)  # rogue or drop, located at an ONU
    assert b.culprit_distribution().sum() == pytest.approx(1.0)


# ---- likelihoods -------------------------------------------------------------------
ACTIONS = [
    ("observe", dict(disabled=(), paused=(), silent=False)),
    ("disable 3", dict(disabled=(3,), paused=(), silent=False)),
    ("disable 1-4", dict(disabled=(1, 2, 3, 4), paused=(), silent=False)),
    ("pause 3", dict(disabled=(), paused=(3,), silent=False)),
    ("pause 5-8", dict(disabled=(), paused=(5, 6, 7, 8), silent=False)),
    ("silent", dict(disabled=(), paused=(), silent=True)),
]


def expected(mech, obeys, onu_hit_by, granted_3, anyone):
    a_r = 1 - (1 - EPS) * (1 - 0.5 * Q)
    a_f = 1 - (1 - EPS) * (1 - 0.45)
    if mech == "indep":
        return EPS if (onu_hit_by and obeys) else a_r
    if mech == "tied":
        return a_r if granted_3 else EPS
    if mech == "drop":
        return a_f if granted_3 else EPS
    if mech == "feeder":
        return a_f if anyone else EPS
    return EPS


@pytest.mark.parametrize("name,act", ACTIONS)
def test_window_probabilities_follow_the_stage3_model(name, act):
    b = engine()
    p = b.window_probabilities(act["disabled"], paused=act["paused"], silent=act["silent"])
    granted_3 = not act["silent"] and 3 not in act["disabled"] and 3 not in act["paused"]
    disabled_3 = 3 in act["disabled"]
    anyone = not act["silent"]
    cases = {
        Hypothesis(3, 0.5, True, ROGUE): expected("indep", True, disabled_3, granted_3, anyone),
        Hypothesis(3, 0.5, False, ROGUE): expected("indep", False, disabled_3, granted_3, anyone),
        Hypothesis(3, 0.5, True, ROGUE_TIED): expected("tied", True, disabled_3, granted_3, anyone),
        Hypothesis(3, 0.45, True, DROP): expected("drop", True, disabled_3, granted_3, anyone),
        Hypothesis(None, 0.45, True, FEEDER): expected("feeder", True, disabled_3, granted_3, anyone),
        Hypothesis(None): EPS,
    }
    for h, want in cases.items():
        assert p[b.hypotheses.index(h)] == pytest.approx(want, abs=1e-12), (name, h)
        scalar = window_probability(h, frozenset(act["disabled"]), EPS, Q, frozenset(act["paused"]), act["silent"], N)
        assert scalar == pytest.approx(want, abs=1e-12)


def test_vectorised_matches_scalar_everywhere():
    b = engine()
    for disabled, paused, silent in [((), (), False), ((2, 7), (), False), ((), (1, 2, 3), False), ((), (), True),
                                     ((1, 2, 3, 4), (5, 6, 7, 8), False)]:
        v = b.window_probabilities(disabled, paused=paused, silent=silent)
        s = [window_probability(h, frozenset(disabled), EPS, Q, frozenset(paused), silent, N) for h in b.hypotheses]
        assert np.max(np.abs(v - np.array(s))) < 1e-15


MC_W = 6000


def _mc_rate(sc, action):
    r = PonSimulator(sc, run_seed=3).run(action)
    return r.errored_windows / action.windows


MC_CASES = [
    ("drop fault on 3", dict(faults=(FibreFault(FaultLocation.DROP, 0.9, RandomIntermittent(0.5), onu=3),)),
     Hypothesis(3, 0.45, True, DROP)),
    ("feeder fault", dict(faults=(FibreFault(FaultLocation.FEEDER, 0.9, RandomIntermittent(0.5)),)),
     Hypothesis(None, 0.45, True, FEEDER)),
    ("grant-tied rogue 3", dict(rogue=RogueSpec(3, RandomIntermittent(0.5), EmissionMode.GRANT_TIED)),
     Hypothesis(3, 0.5, True, ROGUE_TIED)),
    ("out-of-slot rogue 3", dict(rogue=RogueSpec(3, RandomIntermittent(0.5), EmissionMode.OUT_OF_SLOT)),
     Hypothesis(3, 0.5, True, ROGUE)),
    ("always-on rogue 3", dict(rogue=RogueSpec(3, RandomIntermittent(0.5), EmissionMode.ALWAYS_ON)),
     Hypothesis(3, 0.5, True, ROGUE)),
    ("disobedient rogue 3", dict(rogue=RogueSpec(3, RandomIntermittent(0.5), EmissionMode.OUT_OF_SLOT, obeys_disable=False)),
     Hypothesis(3, 0.5, False, ROGUE)),
    ("nothing", dict(), Hypothesis(None)),
]
MC_ACTIONS = [PassiveObserve(MC_W), DisableGroup({3}, MC_W), DisableGroup({5, 6}, MC_W), PauseGrants({3}, MC_W),
              PauseGrants({1, 2}, MC_W), SilentWindow(MC_W)]


@pytest.mark.parametrize("label,kw,hyp", MC_CASES, ids=[c[0] for c in MC_CASES])
def test_likelihood_matches_simulator_monte_carlo(label, kw, hyp):
    """The engine's analytic window probability for the matching hypothesis agrees with
    the simulator's frequency of bad windows, for every Stage 3 action (within 4 SE)."""
    b = engine()
    sc = scenario(**kw)
    for action in MC_ACTIONS:
        ev = action_evidence(action)
        p = b.window_probabilities(ev["disabled"], paused=ev["paused"], silent=ev["silent"])[b.hypotheses.index(hyp)]
        rate = _mc_rate(sc, action)
        se = np.sqrt(p * (1 - p) / MC_W)
        assert abs(rate - p) < 4 * se + 1e-9, (label, action, rate, p)


def test_grant_tied_errors_move_with_reassigned_grant_while_drop_faults_stay():
    tied = scenario(rogue=RogueSpec(3, RandomIntermittent(1.0), EmissionMode.GRANT_TIED))
    drop = scenario(faults=(FibreFault(FaultLocation.DROP, 1.0, RandomIntermittent(1.0), onu=4),))
    order = [1, 2, 3, 7, 4, 5, 6, 8]  # ONU 7 now follows ONU 3
    for sc, before, after in ((tied, 4, 7), (drop, 4, 4)):
        hit0 = PonSimulator(sc, run_seed=1).run(PassiveObserve(50)).error_counts_by_onu()
        hit1 = PonSimulator(sc, run_seed=1).run(SlotReassignment(order, windows=50)).error_counts_by_onu()
        assert int(np.argmax(hit0)) + 1 == before and int(np.argmax(hit1)) + 1 == after


# ---- inference ---------------------------------------------------------------------
def _feed(b, sc, actions, seed=0):
    sim = PonSimulator(sc, run_seed=seed)
    for a in actions:
        ev = action_evidence(a)
        b.update(ev["disabled"], ev["k"], sim.run(a).errored_windows, paused=ev["paused"], silent=ev["silent"])
        assert b.probs.sum() == pytest.approx(1.0, abs=1e-9)
    return b


def test_feeder_fault_gets_a_non_onu_explanation():
    sc = scenario(faults=(FibreFault(FaultLocation.FEEDER, 0.9, RandomIntermittent(0.9)),))
    acts = [DisableGroup({1, 2, 3, 4}, 16), DisableGroup({5, 6, 7, 8}, 16), SilentWindow(4), SilentWindow(4), PassiveObserve(16)]
    b = _feed(engine(), sc, acts)
    assert b.class_masses()["feeder"] > 0.95
    assert b.onu_array().max() < 0.01


def test_disobedient_rogue_is_told_from_feeder_by_silent_windows():
    sc = scenario(rogue=RogueSpec(2, RandomIntermittent(0.9), EmissionMode.OUT_OF_SLOT, obeys_disable=False))
    acts = [DisableGroup({1, 2, 3, 4}, 16), DisableGroup({5, 6, 7, 8}, 16), SilentWindow(4), SilentWindow(4)]
    b = _feed(engine(), sc, acts)
    assert b.class_masses()["feeder"] < 0.01 and b.class_masses()["rogue_disobey"] > 0.9


def test_pause_tells_a_drop_fault_from_a_grant_independent_rogue():
    acts = [DisableGroup({3}, 16), PassiveObserve(16), PauseGrants({3}, 16)]
    drop = _feed(engine(), scenario(faults=(FibreFault(FaultLocation.DROP, 0.9, RandomIntermittent(0.9), onu=3),)), acts)
    rogue = _feed(engine(), scenario(rogue=RogueSpec(3, RandomIntermittent(0.9), EmissionMode.OUT_OF_SLOT)), acts)
    assert drop.separable_rogue_array()[2] < 0.01 and drop.location_array()[2] > 0.9
    assert rogue.separable_rogue_array()[2] > 0.9


def test_drop_fault_and_grant_tied_rogue_are_unidentifiable_with_yes_no_evidence():
    """Every Stage 3 action stops both exactly when ONU 3 loses its grant, so their
    posterior odds stay at the prior odds whatever is observed."""
    b = engine()
    h_drop = b.hypotheses.index(Hypothesis(3, 0.45, True, DROP))
    h_tied = b.hypotheses.index(Hypothesis(3, 0.5, True, ROGUE_TIED))
    odds0 = b.log_probs[h_drop] - b.log_probs[h_tied]
    assert 0.45 == pytest.approx(0.5 * Q)  # same visible rate
    rng = np.random.default_rng(0)
    for a in [DisableGroup({3}, 8), PassiveObserve(8), PauseGrants({3}, 8), SilentWindow(4), PauseGrants({1, 2}, 8)]:
        ev = action_evidence(a)
        b.update(ev["disabled"], ev["k"], int(rng.integers(0, ev["k"] + 1)), paused=ev["paused"], silent=ev["silent"])
    assert b.log_probs[h_drop] - b.log_probs[h_tied] == pytest.approx(odds0, abs=1e-9)


def test_unresolved_branch_escalates_instead_of_blaming():
    sc = scenario(faults=(FibreFault(FaultLocation.DROP, 0.9, RandomIntermittent(0.9), onu=3),))
    acts = [PassiveObserve(16), DisableGroup({1, 2, 3, 4}, 16), DisableGroup({3}, 16), PassiveObserve(16), PauseGrants({3}, 16),
            PassiveObserve(16), PauseGrants({3}, 16)]
    b = _feed(engine(), sc, acts)
    policy = StoppingPolicy(StoppingConfig(branch_rule=True))
    v = policy.check(b, [0.0], [0.0])
    assert b.onu_array()[2] < 0.95                        # never enough to blame ONU 3
    assert v.decision is Decision.ESCALATE and v.reason is Reason.ONU_OR_DROP_FIBRE and v.suspect == 3
    assert StoppingPolicy(StoppingConfig()).check(b, [0.0], [0.0]).decision is Decision.CONTINUE  # V1 rule off


def test_fibre_fault_likely_reason_when_no_onu_is_at_fault():
    sc = scenario(faults=(FibreFault(FaultLocation.FEEDER, 0.9, RandomIntermittent(0.9)),))
    b = _feed(engine(), sc, [DisableGroup({1, 2, 3, 4}, 16), DisableGroup({5, 6, 7, 8}, 16), SilentWindow(4), SilentWindow(4)])
    v = StoppingPolicy(StoppingConfig(branch_rule=True)).check(b, [0.0], [0.0])
    assert v.decision is Decision.ESCALATE and v.reason is Reason.FIBRE_FAULT_LIKELY


def test_confirmation_includes_pause_in_v11_only():
    assert [type(a).__name__ for a in confirmation_actions(3, StoppingConfig())] == ["DisableGroup", "PassiveObserve"]
    assert [type(a).__name__ for a in confirmation_actions(3, StoppingConfig(confirm_with_pause=True))] == [
        "DisableGroup", "PassiveObserve", "PauseGrants"]


# ---- planner, cost and safety ---------------------------------------------------------
def test_costs_of_new_tests():
    cm = CostModel()
    p = np.zeros(N)
    p[2] = 1.0
    assert cm.healthy_onu_seconds(PauseGrants({3, 4}, 4), p, 1.0) == cm.healthy_onu_seconds(DisableGroup({3, 4}, 4), p, 1.0) == 4.0
    assert cm.healthy_onu_seconds(SilentWindow(4), p, 1.0) == (N - 1) * 4.0  # every healthy ONU loses service
    assert cm.healthy_onu_seconds(PassiveObserve(4), p, 1.0) == 0.0


def test_planner_offers_new_tests_only_when_enabled():
    b = engine()
    kinds = lambda cfg: {type(a).__name__ for a in candidate_actions(b, cfg)}
    assert kinds(PlannerConfig()) == {"PassiveObserve", "DisableGroup"}
    assert kinds(PlannerConfig(include_pause=True, include_silent=True)) == {"PassiveObserve", "DisableGroup", "PauseGrants", "SilentWindow"}
    v1 = make_belief(N, RogueTraceConfig(model="v1.0.1"))
    with pytest.raises(ValueError):
        GreedyPlanner(PlannerConfig(include_pause=True)).score(v1, PauseGrants({1}, 4))


def test_planner_picks_pause_to_split_rogue_from_drop_fault():
    """Only "grant-independent rogue at 3" and "drop fault at 3" remain: disable and observe
    cannot separate them, a pause-grant test can."""
    hyps = [Hypothesis(3, 0.9, True, ROGUE), Hypothesis(3, 0.81, True, DROP)]
    b = BeliefEngine(N, hypotheses=hyps, prior=[0.5, 0.5], tie_tol=1e-12)
    best = GreedyPlanner(PlannerConfig(include_pause=True, include_silent=True)).propose(b)
    assert isinstance(best.action, (PauseGrants, SilentWindow))
    assert best.info_gain > 0.5
    ranked = GreedyPlanner(PlannerConfig(include_pause=True, include_silent=True)).rank(b)
    dis = [s for s in ranked if isinstance(s.action, DisableGroup)]
    assert all(s.info_gain < 1e-12 for s in dis)


def test_disruptive_test_is_not_chosen_just_for_information():
    """A silent window would settle the question but takes all ONUs offline: with a high
    enough disruption weight the planner prefers a cheaper test or waiting."""
    hyps = [Hypothesis(3, 0.9, False, ROGUE), Hypothesis(None, 0.81, True, FEEDER)]
    b = BeliefEngine(N, hypotheses=hyps, prior=[0.5, 0.5], tie_tol=1e-12)
    cheap = GreedyPlanner(PlannerConfig(include_pause=True, include_silent=True)).propose(b)
    assert isinstance(cheap.action, SilentWindow)  # only test that separates these two
    assert cheap.cost > max(s.cost for s in GreedyPlanner(PlannerConfig()).rank(b) if s.action.windows == 4)
    # Silent(4) costs 0.02 s-weight + 0.06 disruption = 0.08; observe(4) costs 0.02 and gains nothing here.
    # The gain 0.914 stops paying once lam * (0.08 - 0.02) > 0.914, i.e. lam > 15.2.
    costly = GreedyPlanner(PlannerConfig(include_pause=True, include_silent=True, lam=20.0)).propose(b)
    assert not isinstance(costly.action, SilentWindow)


def test_safety_filter_limits_new_tests():
    f = SafetyFilter()
    assert f.check(SilentWindow(4), 16) is None
    assert "silent windows are limited" in f.check(SilentWindow(5), 16)
    assert f.check(PauseGrants(range(1, 9), 4), 16) is None
    assert "offline" in f.check(PauseGrants(range(1, 10), 4), 16)
    assert "not a permitted" in SafetyFilter(permitted=frozenset({"observe", "disable_group"})).check(PauseGrants({1}, 4), 16)


def test_v11_investigation_respects_safety_and_budget():
    for kind, seed in itertools.product(("fibre_fault", "non_obedient", "random_intermittent"), range(3)):
        sim = PonSimulator(generate_scenario(kind, seed, n_onus=16))
        env = SimEnvironment(sim)
        out = run_roguetrace(env, V11)
        assert out.n_tests <= env.budget.test_limit(16)
        assert out.disrupted_onu_s <= env.budget.disruption_limit(16) + 1e-9
        for s in out.steps:
            if s.kind == "silent_window":
                assert s.windows <= SafetyFilter().max_silent_windows
            else:
                assert len(s.group) <= 8


def test_restricted_safety_filter_keeps_v11_to_permitted_actions():
    sim = PonSimulator(generate_scenario("fibre_fault", 2, n_onus=16))
    env = SimEnvironment(sim, safety=SafetyFilter(permitted=frozenset({"observe", "disable_group"})))
    out = run_roguetrace(env, V11)
    assert {s.kind for s in out.steps} <= {"observe", "disable_group"}


# ---- end to end -----------------------------------------------------------------------
def test_v11_never_blames_the_onu_for_these_drop_faults():
    """Fixed seeds where frozen V1 named the ONU whose drop fibre was faulty."""
    for seed, n in ((100006, 16), (100010, 16), (100013, 16)):
        sc = generate_scenario("fibre_fault", seed, n_onus=n)
        if sc.faults[0].location is not FaultLocation.DROP:
            continue
        rec = run_trial("fibre_fault", seed, n, "roguetrace", MethodConfigs(roguetrace=V11))
        assert rec["verdict"] != "rogue", rec


def test_fault_categories():
    assert fault_category(generate_scenario("no_rogue", 1)) == "no_rogue"
    assert fault_category(generate_scenario("non_obedient", 1)) == "rogue_non_obedient"
    assert fault_category(generate_scenario("continuous", 1)) == "rogue_grant_independent"
    cats = {fault_category(generate_scenario("fibre_fault", s)) for s in range(20)}
    assert cats == {"drop_fault", "feeder_fault"}
    cats = {fault_category(generate_scenario("random_intermittent", s)) for s in range(20)}
    assert cats == {"rogue_grant_independent", "rogue_grant_tied"}


def test_v11_records_location_hint_and_v101_does_not():
    a = run_trial("fibre_fault", 0, 16, "roguetrace", MethodConfigs(roguetrace=V11))
    b = run_trial("fibre_fault", 0, 16, "roguetrace", MethodConfigs(roguetrace=RogueTraceConfig(model="v1.0.1")))
    assert a["location_hint"] is not None and 0 <= a["location_prob"] <= 1
    assert b["location_hint"] is None and b["category"] == a["category"]


def test_sbc_with_all_stage3_tests_is_calibrated():
    """Simulation-based calibration of the v1.1 engine against its own model, with
    disable, pause, silent and observe tests: coverage matches credible-set mass."""
    from roguetrace.calibration import SBCConfig, run_sbc

    cfg = SBCConfig(n_onus=4, draws=400, mode="random", seed=20261224, actions=("disable", "pause", "silent", "observe"))
    r = run_sbc(lambda: make_belief(4, V11), cfg)
    for c in list(r["coverage"].values()) + [r["top_suspect"]]:
        assert abs(c["z"]) < 4, r


def test_compare_rebuilds_category_for_older_runs():
    import pandas as pd

    from roguetrace.compare import add_category

    df = pd.DataFrame({"kind": ["fibre_fault", "no_rogue"], "seed": [3, 3], "n_onus": [16, 16]})
    out = add_category(df)
    sc = generate_scenario("fibre_fault", 3, n_onus=16)
    assert list(out.category) == [fault_category(sc), "no_rogue"]
    assert out.fault_onu[1] == "" and (out.fault_onu[0] == "") == (sc.faults[0].onu is None)


def test_experiments_validation_seeds_must_be_reporting_seeds(tmp_path):
    from roguetrace import experiments

    with pytest.raises(SystemExit):
        experiments.main(["--out", str(tmp_path), "--quick", "--seed-start", "50", "--processes", "1"])
    with pytest.raises(SystemExit):
        experiments.main(["--out", str(tmp_path), "--quick", "--seed-start", "100999", "--processes", "1"])
