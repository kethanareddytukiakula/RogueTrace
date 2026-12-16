import dataclasses
import math

import numpy as np
import pytest
from .conftest import rogue

from roguetrace.sim import (
    Bursty,
    Continuous,
    DisableGroup,
    EmissionMode,
    FaultLocation,
    FibreFault,
    PassiveObserve,
    PauseGrants,
    PonSimulator,
    RandomIntermittent,
    RogueSpec,
    SilentWindow,
    SlotReassignment,
    WindowObservation,
    generate_scenario,
)

OOS, TIED, ON = EmissionMode.OUT_OF_SLOT, EmissionMode.GRANT_TIED, EmissionMode.ALWAYS_ON


def errored_rate(sc, action, n=20000, seed=0):
    sim = PonSimulator(sc, run_seed=seed)
    res = sim.run(dataclasses.replace(action, windows=n) if not hasattr(action, "group") else type(action)(action.group, n))
    return res.errored_windows / n


def within(p_hat, p, n, z=4.0):
    return abs(p_hat - p) <= z * math.sqrt(max(p * (1 - p), 1e-4) / n)


# --------------------------------------------------------------- determinism


def test_same_seed_same_observations():
    sc = generate_scenario("bursty", 4)
    plan = [PassiveObserve(10), DisableGroup(range(1, 9), 6), SilentWindow(3)]
    a = PonSimulator(sc, 1).run_all(plan)
    b = PonSimulator(sc, 1).run_all(plan)
    assert [r.observations for r in a] == [r.observations for r in b]


def test_run_seed_changes_noise():
    sc = generate_scenario("random_intermittent", 4)
    a = PonSimulator(sc, 1).run(PassiveObserve(200))
    b = PonSimulator(sc, 2).run(PassiveObserve(200))
    assert a.observations != b.observations


def test_rogue_timeline_independent_of_actions():
    """Common random numbers: different strategies face the same rogue activity."""
    sc = generate_scenario("bursty", 9)
    s1, s2 = PonSimulator(sc), PonSimulator(sc)
    s1.run_all([PassiveObserve(30), DisableGroup({1, 2}, 30)])
    s2.run_all([SilentWindow(10), PauseGrants(range(1, 9), 20), SlotReassignment(range(16, 0, -1), windows=30)])
    assert [t.rogue_active for t in s1.truth] == [t.rogue_active for t in s2.truth]


# ------------------------------------------------- proposal observation model


def test_no_fault_and_no_noise_is_always_clean(make_scenario):
    sc = make_scenario(eps=0.0)
    for a in [PassiveObserve(50), SilentWindow(50), DisableGroup({1}, 50)]:
        assert PonSimulator(sc).run(a).errored_windows == 0


@pytest.mark.parametrize("eps", [0.0, 0.05, 0.2])
def test_false_error_rate_is_eps(make_scenario, eps):
    n = 20000
    assert within(errored_rate(make_scenario(eps=eps), PassiveObserve(), n), eps, n)


@pytest.mark.parametrize("d,q,eps", [(0.5, 0.9, 0.05), (0.2, 0.7, 0.1), (1.0, 1.0, 0.0)])
def test_disable_test_matches_proposal_likelihood(make_scenario, d, q, eps):
    """P(errored window) = eps if rogue in S and obeys, else 1-(1-eps)(1-dq)."""
    n = 20000
    sc = make_scenario(rogue=rogue(onu=1, d=d, mode=OOS), n_onus=8, eps=eps, q=q)
    outside = 1 - (1 - eps) * (1 - d * q)
    assert within(errored_rate(sc, DisableGroup({1, 2}), n), eps, n)
    assert within(errored_rate(sc, DisableGroup({3, 4}), n), outside, n)
    assert within(errored_rate(sc, PassiveObserve(), n), outside, n)


def test_non_obedient_rogue_keeps_interfering_when_disabled(make_scenario):
    n = 20000
    d, q, eps = 0.5, 0.9, 0.05
    sc = make_scenario(rogue=rogue(onu=1, d=d, obeys_disable=False), n_onus=8, eps=eps, q=q)
    assert within(errored_rate(sc, DisableGroup({1, 2}), n), 1 - (1 - eps) * (1 - d * q), n)


def test_worked_example_likelihoods(make_scenario):
    """Proposal worked example: disable {1,2} for 4 windows, nothing seen.

    Likelihood 0.815 if the rogue is in the group, 0.075 if not.
    """
    d, q, eps, k, trials = 0.5, 0.9, 0.05, 4, 6000
    in_s = (1 - eps) ** k
    out_s = ((1 - eps) * (1 - d * q)) ** k
    assert in_s == pytest.approx(0.815, abs=1e-3)
    assert out_s == pytest.approx(0.075, abs=1e-3)
    for onu, expected in [(1, in_s), (3, out_s)]:
        sc = make_scenario(rogue=rogue(onu=onu, d=d), n_onus=4, eps=eps, q=q)
        sim = PonSimulator(sc)
        clean = sum(not sim.run(DisableGroup({1, 2}, k)).any_errored for _ in range(trials))
        assert within(clean / trials, expected, trials)


def test_bursty_rogue_breaks_binomial_assumption(make_scenario):
    """Same duty, but errored windows cluster, so clean k-window runs are likelier."""
    k, trials = 4, 5000
    iid = make_scenario(rogue=RogueSpec(1, RandomIntermittent(0.3)), eps=0.0, q=1.0)
    bur = make_scenario(rogue=RogueSpec(1, Bursty.from_duty(0.3, 8.0)), eps=0.0, q=1.0)

    def clean_fraction(sc):
        sim = PonSimulator(sc)
        return np.mean([not sim.run(PassiveObserve(k)).any_errored for _ in range(trials)])

    assert clean_fraction(iid) == pytest.approx(0.7**k, abs=0.03)
    assert clean_fraction(bur) > 0.7**k + 0.15


# ------------------------------------------------------------ emission modes


def test_out_of_slot_victim_is_another_granted_onu(make_scenario):
    sc = make_scenario(rogue=rogue(onu=2, mode=OOS), n_onus=6, eps=0.0, q=1.0)
    res = PonSimulator(sc).run(PassiveObserve(500))
    counts = res.error_counts_by_onu()  # entry i is ONU i + 1
    assert counts[2 - 1] == 0
    assert all(c > 50 for i, c in enumerate(counts, start=1) if i != 2)
    assert sum(len(o.errored_onus) for o in res.observations) == 500


def test_slot_mimicry_targets_victim(make_scenario):
    sc = make_scenario(rogue=rogue(onu=2, target_onu=5), n_onus=6, eps=0.0, q=1.0)
    res = PonSimulator(sc).run(PassiveObserve(50))
    assert all(o.errored_onus == {5} for o in res.observations)
    # with the victim paused, the hit lands elsewhere
    res = PonSimulator(sc).run(PauseGrants({5}, 50))
    assert all(len(o.errored_onus) == 1 and 5 not in o.errored_onus for o in res.observations)


def test_grant_tied_hits_next_slot_and_moves_with_reassignment(make_scenario):
    sc = make_scenario(rogue=rogue(onu=1, mode=TIED), n_onus=4, eps=0.0, q=1.0)
    sim = PonSimulator(sc)
    assert all(o.errored_onus == {2} for o in sim.run(PassiveObserve(10)).observations)
    res = sim.run(SlotReassignment([3, 1, 4, 2], windows=10))
    assert all(o.errored_onus == {4} for o in res.observations)
    # last in the map: overrun falls into idle time
    res = sim.run(SlotReassignment([4, 2, 3, 1], windows=10))
    assert all(o.idle_light and not o.errored_onus for o in res.observations)
    # a guard gap after it does the same
    res = sim.run(SlotReassignment([1, 2, 3, 4], gap_after=[1], windows=10))
    assert all(o.idle_light and not o.errored_onus for o in res.observations)


def test_pause_grants_stops_grant_tied_but_not_out_of_slot(make_scenario):
    tied = make_scenario(rogue=rogue(onu=1, mode=TIED), eps=0.0, q=1.0)
    oos = make_scenario(rogue=rogue(onu=1, mode=OOS), eps=0.0, q=1.0)
    assert PonSimulator(tied).run(PauseGrants({1}, 20)).errored_windows == 0
    assert PonSimulator(oos).run(PauseGrants({1}, 20)).errored_windows == 20


@pytest.mark.parametrize("mode,lit", [(OOS, True), (ON, True), (TIED, False)])
def test_silent_window_shows_light_only_for_grant_independent_rogues(make_scenario, mode, lit):
    sc = make_scenario(rogue=rogue(onu=1, mode=mode), eps=0.0, q=1.0)
    res = PonSimulator(sc).run(SilentWindow(20))
    assert all(o.idle_light == lit and not o.errored_onus and o.granted == () for o in res.observations)


def test_always_on_corrupts_every_other_burst(make_scenario):
    sc = make_scenario(rogue=RogueSpec(1, Continuous(), ON), n_onus=5, eps=0.0, q=1.0)
    sim = PonSimulator(sc)
    assert all(o.errored_onus == {2, 3, 4, 5} for o in sim.run(PassiveObserve(5)).observations)
    assert sim.run(DisableGroup({1}, 5)).errored_windows == 0


def test_q_zero_hides_the_rogue(make_scenario):
    sc = make_scenario(rogue=rogue(onu=1), eps=0.0, q=0.0)
    sim = PonSimulator(sc)
    assert sim.run(PassiveObserve(100)).errored_windows == 0
    assert all(t.rogue_emitted and not t.rogue_detected for t in sim.truth)


# ---------------------------------------------------------- negative cases


def test_drop_fault_errors_only_its_own_slot_and_emits_no_light(make_scenario):
    sc = make_scenario(faults=[FibreFault(FaultLocation.DROP, 1.0, onu=2)], eps=0.0)
    sim = PonSimulator(sc)
    assert all(o.errored_onus == {2} for o in sim.run(PassiveObserve(20)).observations)
    assert sim.run(DisableGroup({2}, 20)).errored_windows == 0
    assert sim.run(SilentWindow(20)).errored_windows == 0
    # moving its slot does not move the errors to a neighbour
    assert all(o.errored_onus == {2} for o in sim.run(SlotReassignment([2, 3, 4, 1], windows=10)).observations)


def test_feeder_fault_survives_disabling_any_group(make_scenario):
    sc = make_scenario(faults=[FibreFault(FaultLocation.FEEDER, 1.0)], eps=0.0, n_onus=6)
    sim = PonSimulator(sc)
    for g in [{1, 2, 3}, {4, 5, 6}, {1}]:
        assert sim.run(DisableGroup(g, 10)).errored_windows == 10
    assert sim.run(SilentWindow(10)).errored_windows == 0


def test_generated_no_rogue_errors_only_at_eps():
    sc = generate_scenario("no_rogue", 1)
    n = 20000
    assert within(PonSimulator(sc).run(PassiveObserve(n)).errored_windows / n, sc.eps, n)


# ----------------------------------------------------------- accounting


def test_disruption_accounting(make_scenario):
    sc = make_scenario(rogue=rogue(onu=1), n_onus=8)
    sc = dataclasses.replace(sc, window_s=0.5)
    sim = PonSimulator(sc)
    assert sim.run(PassiveObserve(4)).disrupted_onu_s == 0
    assert sim.run(SlotReassignment(range(1, 9), windows=4)).disrupted_onu_s == 0
    assert sim.run(SilentWindow(4)).disrupted_onu_s == 8 * 4 * 0.5
    assert sim.run(DisableGroup({1, 2, 3}, 4)).disrupted_onu_s == 3 * 4 * 0.5
    assert sim.run(PauseGrants({4, 5}, 4)).disrupted_onu_s == 2 * 4 * 0.5
    assert sim.window == 20 and sim.elapsed_s == 10.0
    log = sim.ground_truth_log()
    # healthy disruption excludes the rogue (ONU 1) when it is out of service
    assert log["healthy_disrupted_onu_s"] == (7 * 4 + 2 * 4 + 2 * 4) * 0.5
    assert log["rogue_onu"] == 1 and log["windows"] == 20


def test_observations_carry_no_ground_truth():
    names = {f.name for f in dataclasses.fields(WindowObservation)}
    assert names == {"window", "action_index", "granted", "errored_onus", "idle_light"}


@pytest.mark.parametrize(
    "action",
    [lambda: DisableGroup({9}), lambda: PauseGrants({0}), lambda: SlotReassignment([1, 2, 3]), lambda: DisableGroup(set())],
)
def test_bad_actions_rejected(make_scenario, action):
    with pytest.raises(ValueError):
        PonSimulator(make_scenario(n_onus=4)).run(action())


def test_every_generated_kind_runs_all_actions():
    from roguetrace.sim import ALL_KINDS

    for kind in ALL_KINDS:
        sim = PonSimulator(generate_scenario(kind, 0))
        res = sim.run_all([PassiveObserve(3), SilentWindow(2), SlotReassignment(range(1, 17), [1], 2), PauseGrants({1}, 2), DisableGroup({1}, 2)])
        assert sum(r.windows for r in res) == 11 == len(sim.truth)
