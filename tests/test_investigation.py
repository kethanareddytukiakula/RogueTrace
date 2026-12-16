"""Integration: RogueTrace end to end on the simulator."""

from roguetrace.environment import SimEnvironment
from roguetrace.investigation import RogueTraceConfig, make_belief, run_roguetrace
from roguetrace.sim import PonSimulator, generate_scenario


def run(kind, seed, n=16):
    sc = generate_scenario(kind, seed, n_onus=n)
    env = SimEnvironment(PonSimulator(sc, seed))
    return sc, env, run_roguetrace(env)


def test_continuous_rogue_is_found_and_confirmed():
    for seed in range(3):
        sc, env, out = run("continuous", seed)
        assert out.verdict == "rogue" and out.onu == sc.rogue_onu and out.reason == "confirmed"
        assert out.confidence >= 0.95
        assert [s.purpose for s in out.steps][-2:] == ["confirm", "confirm"]


def test_no_rogue_scenarios_end_without_naming_an_onu():
    for seed in range(3):
        _, _, out = run("no_rogue", seed)
        assert out.verdict != "rogue"


def test_trace_is_complete_and_consistent():
    sc, env, out = run("random_intermittent", 2)
    assert len(out.belief_history) == out.n_tests + 1
    assert all(abs(sum(h) - 1) < 1e-9 for h in out.belief_history)
    assert out.n_tests == len(out.steps) == env.tests_run
    assert out.time_s == sum(s.windows for s in out.steps)
    assert all("culprit_after" in s.extra for s in out.steps)
    planned = [s for s in out.steps if s.purpose == "test"]
    assert all("info_gain" in s.extra for s in planned)


def test_stays_within_budget_and_safety_filter():
    for kind in ("non_obedient", "bursty", "fibre_fault"):
        _, env, out = run(kind, 1, n=32)
        assert out.n_tests <= env.budget.test_limit(32)
        assert out.disrupted_onu_s <= env.budget.disruption_limit(32)
        assert all(len(s.group) <= 16 for s in out.steps)


def test_make_belief_uses_config():
    b = make_belief(4, RogueTraceConfig(p_no_rogue=0.2, d_values=(0.5,)))
    assert abs(b.p_no_rogue() - 0.2) < 1e-12 and len(b.hypotheses) == 4 * 2 + 1
