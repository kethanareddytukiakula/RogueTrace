import pytest

from roguetrace.environment import ActionRefused, Budget, SafetyFilter, SimEnvironment, action_label
from roguetrace.sim import DisableGroup, PassiveObserve, PauseGrants, PonSimulator, SilentWindow, generate_scenario


def env(n=8, **kw):
    return SimEnvironment(PonSimulator(generate_scenario("random_intermittent", 3, n_onus=n)), **kw)


def test_run_records_steps_and_accounting():
    e = env()
    e.run(DisableGroup({1, 2}, 4))
    e.run(PassiveObserve(3), purpose="confirm")
    assert e.tests_run == 2 and e.elapsed_s == 7.0 and e.disrupted_onu_s == 8.0
    assert [s.purpose for s in e.steps] == ["test", "confirm"]
    assert e.steps[0].label == "disable_group(ONU 1,2, k=4)"
    assert 0 <= e.healthy_disrupted_onu_s() <= 8.0


def test_safety_filter_limits_group_size_and_kinds():
    e = env(n=8)
    assert e.allowed(DisableGroup(range(1, 5), 1))
    assert not e.allowed(DisableGroup(range(1, 6), 1))
    assert e.allowed(SilentWindow(1))  # short pause for all is permitted
    e2 = env(safety=SafetyFilter(permitted=frozenset({"observe"})))
    with pytest.raises(ActionRefused):
        e2.run(PauseGrants({1}, 1))


def test_budgets_refuse_and_scale_with_size():
    e = env(budget=Budget(max_tests=2, max_time_s=10))
    e.run(PassiveObserve(4))
    assert not e.allowed(PassiveObserve(7))           # time
    e.run(PassiveObserve(4))
    assert e.refusal(PassiveObserve(1)) == "test budget used up"
    assert Budget().test_limit(64) == 94 and Budget().disruption_limit(16) == 320


def test_detection_windows_are_not_charged():
    sim = PonSimulator(generate_scenario("continuous", 0, n_onus=8))
    sim.run(SilentWindow(5))
    e = SimEnvironment(sim)
    assert e.healthy_disrupted_onu_s() == 0.0
    assert action_label(PassiveObserve(2)) == "observe(all, k=2)"
