import pytest

from roguetrace.baselines import BaselineConfig, group_testing, sequential_isolation, timeslot_correlation
from roguetrace.environment import Budget, SimEnvironment
from roguetrace.sim import EmissionMode, PonSimulator, generate_scenario

METHODS = [sequential_isolation, group_testing, timeslot_correlation]


def env(kind, seed, n=16, **kw):
    sc = generate_scenario(kind, seed, n_onus=n, **kw)
    return sc, SimEnvironment(PonSimulator(sc, seed))


@pytest.mark.parametrize("method", METHODS)
def test_continuous_rogue_found_by_every_baseline(method):
    for seed in range(3):
        sc, e = env("continuous", seed)
        out = method(e)
        assert out.verdict == "rogue" and out.onu == sc.rogue_onu


def test_sequential_uses_fixed_order_and_confirms():
    sc, e = env("continuous", 0)
    out = sequential_isolation(e)
    singles = [s.group[0] for s in out.steps if s.purpose == "test"]
    assert singles == list(range(1, sc.rogue_onu + 1))
    assert [s.purpose for s in out.steps][-2:] == ["confirm", "confirm"]


def test_group_testing_halves():
    sc, e = env("continuous", 1, n=16)
    out = group_testing(e)
    sizes = [len(s.group) for s in out.steps if s.purpose == "test"]
    assert sizes == [8, 4, 2, 1]


def test_timeslot_correlation_ranks_grant_tied_rogue_first():
    sc, e = env("random_intermittent", 4, mode=EmissionMode.GRANT_TIED)
    out = timeslot_correlation(e, BaselineConfig(slot_tests=6))
    ranking = [s for s in out.steps if s.purpose == "correlate"][-1].extra["ranking"]
    assert ranking[0] == sc.rogue_onu


def test_steady_feeder_fault_is_not_blamed_on_an_onu_by_sequential():
    from roguetrace.sim import FaultLocation, FibreFault, Scenario

    sc = Scenario("feeder", "hand", 0, n_onus=8, faults=(FibreFault(FaultLocation.FEEDER, 0.8),))
    out = sequential_isolation(SimEnvironment(PonSimulator(sc)), BaselineConfig(windows=8, alpha=0.01))
    assert out.verdict == "no_rogue" and out.reason == "every_onu_cleared"


@pytest.mark.parametrize("method", METHODS)
def test_budget_exhaustion_is_inconclusive(method):
    sc, e = env("non_obedient", 0)
    e.budget = Budget(max_tests=3)
    out = method(e)
    assert out.verdict == "inconclusive" and out.n_tests <= 3
