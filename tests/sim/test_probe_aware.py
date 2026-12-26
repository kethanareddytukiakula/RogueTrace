"""Probe-aware rogue behaviours A1 to A5."""

import numpy as np
import pytest

from roguetrace.sim import (
    DisableGroup,
    EmissionMode,
    PassiveObserve,
    PauseGrants,
    PonSimulator,
    RandomIntermittent,
    RogueSpec,
    Scenario,
    SilentWindow,
    SlotReassignment,
    activity_from_dict,
    control_state,
)
from roguetrace.sim.probe_aware import (
    ProbeAware,
    ProbeAwareLevel,
    generate_probe_aware_scenario,
    is_probe,
)

L = ProbeAwareLevel


def scen(level, *, onu=1, n=4, p_det=1.0, latency=0, hold=0, d=1.0, d_min=0.05, target=None, obeys=True, eps=0.0, q=1.0):
    act = ProbeAware(RandomIntermittent(d), level, onu, p_det, latency, hold, d_min, target)
    rogue = RogueSpec(onu, act, EmissionMode.OUT_OF_SLOT, obeys_disable=obeys, target_onu=target)
    return Scenario("pa", "hand", 0, n_onus=n, rogue=rogue, eps=eps, q=q)


def errored(sim, action):
    return sim.run(action).errored_windows


def test_is_probe():
    n = 4
    assert not is_probe(control_state(PassiveObserve(1), n))
    assert not is_probe(control_state(SlotReassignment(range(1, n + 1)), n))
    assert is_probe(control_state(SlotReassignment([2, 1, 3, 4]), n))
    assert is_probe(control_state(SlotReassignment(range(1, n + 1), gap_after={2}), n))
    for a in (SilentWindow(1), DisableGroup({1}), PauseGrants({1})):
        assert is_probe(control_state(a, n))


def test_quiet_hides_during_any_probe_and_hold():
    sim = PonSimulator(scen(L.QUIET, hold=3))
    assert errored(sim, PassiveObserve(4)) == 4
    assert errored(sim, DisableGroup({2, 3}, 5)) == 0  # not its group, still quiet
    assert errored(sim, PassiveObserve(5)) == 2  # 3 hold windows, then back
    assert errored(sim, SilentWindow(3)) == 0


def test_framer_frames_other_group_and_obeys_own():
    sim = PonSimulator(scen(L.FRAMER))
    assert errored(sim, DisableGroup({2, 3}, 5)) == 0  # other group looks guilty
    assert errored(sim, DisableGroup({1, 2}, 5)) == 0  # own group: obeys, dark
    assert errored(sim, PassiveObserve(3)) == 3
    assert errored(sim, PauseGrants({4}, 4)) == 0
    # The contradiction a defence can use: both S and its complement look clean.


def test_framer_b_keeps_emitting_when_own_group_disabled():
    sim = PonSimulator(scen(L.FRAMER_B, obeys=False))
    assert errored(sim, DisableGroup({2, 3}, 5)) == 0
    assert errored(sim, DisableGroup({1, 2}, 5)) == 5  # its own group looks innocent


def test_mimic_hits_victim_and_hides_when_victim_off_air():
    sim = PonSimulator(scen(L.MIMIC, target=3))
    r = sim.run(PassiveObserve(4))
    assert all(o.errored_onus == {3} for o in r.observations)
    assert errored(sim, DisableGroup({3}, 5)) == 0  # victim falsely confirmed
    assert errored(sim, PauseGrants({3}, 5)) == 0
    assert errored(sim, DisableGroup({4}, 4)) == 4  # victim still granted: keeps going


def test_low_slow_thins_to_d_min():
    sim = PonSimulator(scen(L.LOW_SLOW, d=0.6, d_min=0.05, eps=0.0, q=1.0, n=8))
    r = sim.run(DisableGroup({5, 6}, 4000))
    rate = r.errored_windows / r.windows
    assert abs(rate - 0.05) < 0.015
    r = sim.run(PassiveObserve(4000))
    assert abs(r.errored_windows / r.windows - 0.6) < 0.03


def test_latency_delays_reaction():
    sim = PonSimulator(scen(L.QUIET, latency=2))
    assert errored(sim, DisableGroup({2}, 5)) == 2  # first 2 windows before reacting


def test_p_det_fraction_of_probes_noticed():
    sim = PonSimulator(scen(L.QUIET, p_det=0.5), run_seed=7)
    noticed = []
    for _ in range(600):
        noticed.append(errored(sim, DisableGroup({2}, 1)) == 0)
        sim.run(PassiveObserve(1))
    frac = np.mean(noticed)
    assert 0.44 < frac < 0.56


def test_p_det_zero_is_naive():
    a = PonSimulator(scen(L.FRAMER, p_det=0.0, d=0.5, eps=0.05, q=0.9))
    b_scen = Scenario("pa", "hand", 0, n_onus=4, rogue=RogueSpec(1, RandomIntermittent(0.5)), eps=0.05, q=0.9)
    b = PonSimulator(b_scen)
    acts = [DisableGroup({2, 3}, 6), PassiveObserve(4), DisableGroup({1}, 6)]
    ra, rb = a.run_all(acts), b.run_all(acts)
    assert [r.observations for r in ra] == [r.observations for r in rb]


def test_truth_log_records_reactions():
    sim = PonSimulator(scen(L.QUIET, hold=1))
    sim.run_all([PassiveObserve(1), DisableGroup({2}, 2), PassiveObserve(2)])
    states = [t.behaviour_state for t in sim.truth]
    assert [s["noticed"] for s in states] == [False, True, False, False, False]
    assert [s["reacting"] for s in states] == [False, True, True, True, False]
    assert [s["suppressed"] for s in states] == [False, True, True, True, False]
    assert all(s["level"] == "A1" for s in states)
    assert sim.ground_truth_log()["emitted_windows"] == [0, 4]


def test_roundtrip_and_generator_reproducible():
    for level in L:
        s = generate_probe_aware_scenario(level, seed=5, n_onus=32, p_det=0.9)
        assert Scenario.from_json(s.to_json()) == s
        assert s == generate_probe_aware_scenario(level, seed=5, n_onus=32, p_det=0.9)
        assert s.rogue.obeys_disable == (level is not L.FRAMER_B)
        if level is L.MIMIC:
            assert s.rogue.target_onu not in (None, s.rogue.onu)
    spec = generate_probe_aware_scenario(L.QUIET, seed=1).rogue.activity
    assert activity_from_dict(spec.to_dict()) == spec


def test_p_det_sweep_keeps_rogue_identity():
    a = generate_probe_aware_scenario(L.FRAMER, seed=11, p_det=0.5)
    b = generate_probe_aware_scenario(L.FRAMER, seed=11, p_det=1.0)
    assert a.rogue.onu == b.rogue.onu
    assert a.rogue.activity.base == b.rogue.activity.base


def test_validation():
    with pytest.raises(ValueError):
        ProbeAware(RandomIntermittent(0.5), L.MIMIC, onu=1)
    with pytest.raises(ValueError):
        ProbeAware(RandomIntermittent(0.5), L.QUIET, onu=1, p_det=1.5)
    with pytest.raises(ValueError):
        ProbeAware(RandomIntermittent(0.5), L.QUIET, onu=1, hold=-1)


def test_scapegoat_is_never_hit_and_frames_the_innocent_onu():
    s = generate_probe_aware_scenario(L.SCAPEGOAT, seed=3, n_onus=8, eps=0.0, q=1.0, hold=0)
    goat, rogue = s.rogue.scapegoat, s.rogue.onu
    assert goat not in (None, rogue)
    sim = PonSimulator(s)
    r = sim.run(PassiveObserve(400))
    hit = set().union(*(o.errored_onus for o in r.observations))
    assert goat not in hit and rogue in hit
    assert errored(sim, DisableGroup({goat}, 50)) == 0  # the innocent ONU looks guilty


def test_default_generator_never_uses_attackers():
    from roguetrace.sim import ALL_KINDS, generate_scenario

    for k in ALL_KINDS:
        r = generate_scenario(k, 1).rogue
        assert r is None or not isinstance(r.activity, ProbeAware)
