"""V1.2 observation model, burst model and belief engine."""

import itertools

import numpy as np
import pytest

from roguetrace.adaptive import AdaptiveConfig, HypothesisSpace, ObservationModel, make_adaptive_belief, window_setup
from roguetrace.adaptive.engine import AdaptiveBelief
from roguetrace.adaptive.hypotheses import DROP, FEEDER, NONE, OOS, STUCK, TIED, Dynamics, SpacePrior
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
    RogueSpec,
    Scenario,
    SilentWindow,
    SlotReassignment,
)

ACTIONS = [
    PassiveObserve(1), SilentWindow(1), DisableGroup({1, 2}), DisableGroup({1, 2, 3}), PauseGrants({1, 3}),
    PauseGrants({1, 2, 3, 4}), SlotReassignment([3, 1, 4, 2], {1}), SlotReassignment([4, 3, 2, 1]),
]


def outcomes(n):
    rows = [(v, l) for v in itertools.product([False, True], repeat=n) for l in (False, True)]
    return np.array([r[0] for r in rows]), np.array([r[1] for r in rows])


@pytest.mark.parametrize("action", ACTIONS, ids=str)
def test_every_hypothesis_gives_a_proper_distribution(action):
    belief = AdaptiveBelief(ObservationModel(HypothesisSpace(4)))
    setup = window_setup(action, 4)
    v, light = outcomes(4)
    possible = ~(v & ~setup.granted).any(1)
    e1, e0 = belief._emissions(setup, v[possible], light[possible])
    assert e0.sum() == pytest.approx(1.0) and np.allclose(e1.sum(0), 1.0)
    assert (e1 >= 0).all() and (e0 >= 0).all()


MECH = {
    OOS: dict(rogue=RogueSpec(2, Continuous(), EmissionMode.OUT_OF_SLOT)),
    STUCK: dict(rogue=RogueSpec(2, Continuous(), EmissionMode.ALWAYS_ON)),
    TIED: dict(rogue=RogueSpec(2, Continuous(), EmissionMode.GRANT_TIED)),
    DROP: dict(faults=(FibreFault(FaultLocation.DROP, 0.9, Continuous(), 2),)),
    FEEDER: dict(faults=(FibreFault(FaultLocation.FEEDER, 0.9, Continuous()),)),
    NONE: {},
}


@pytest.mark.parametrize("compliance", [1.0, 0.5, 0.0])
@pytest.mark.parametrize("mech", list(MECH))
def test_likelihoods_match_the_simulator(mech, compliance):
    """Every outcome probability agrees with simulator frequencies (5 standard errors)."""
    if compliance != 1.0 and mech not in (OOS, STUCK):
        pytest.skip("compliance only matters for grant-independent rogues")
    parts = dict(MECH[mech])
    if "rogue" in parts:
        r = parts["rogue"]
        parts["rogue"] = RogueSpec(r.onu, r.activity, r.mode, disable_compliance=compliance)
    space = HypothesisSpace(4)
    belief = AdaptiveBelief(ObservationModel(space, leak=0.0))
    where = (space.mech == mech) & ((space.onu == 1) | (space.onu == -1)) & (space.compliance == (compliance if mech in (OOS, STUCK) else 1.0))
    row = int(np.flatnonzero(where)[0])
    v, light = outcomes(4)
    index = {(tuple(a), bool(b)): i for i, (a, b) in enumerate(zip(v.tolist(), light))}
    k = 4000
    for action in ACTIONS:
        sim = PonSimulator(Scenario("mc", "hand", 5, 4, **parts))
        freq = np.zeros(len(v))
        for _ in range(k):
            o = sim.run(action).observations[0]
            freq[index[(tuple(j in o.errored_onus for j in range(1, 5)), o.idle_light)]] += 1 / k
        setup = window_setup(action, 4)
        possible = ~(v & ~setup.granted).any(1)  # a burst that was never sent cannot be errored
        assert freq[~possible].sum() == 0
        p = np.zeros(len(v))
        p[possible] = belief._emissions(setup, v[possible], light[possible])[0][:, row]
        se = np.sqrt(np.maximum(p * (1 - p), 1 / k) / k)
        assert (np.abs(freq - p) <= 5 * se).all(), (action, freq - p)


def test_out_of_slot_rogue_is_never_its_own_victim():
    space = HypothesisSpace(4)
    md = ObservationModel(space)
    p = md.visible(window_setup(PassiveObserve(1), 4), np.eye(4, dtype=bool), np.zeros(4, bool))
    for i in range(4):
        row = np.flatnonzero((space.mech == OOS) & (space.onu == i))[0]
        assert p[i, row] == 0 and (np.delete(p[:, row], i) > 0).all()


def test_victim_is_not_taken_for_the_source():
    """All errors on ONU 3: its drop fibre or its predecessor, never 'ONU 3 is an out-of-slot rogue'."""
    b = make_adaptive_belief(8, AdaptiveConfig())
    setup, v = window_setup(PassiveObserve(1), 8), np.zeros(8, bool)
    v[2] = True
    for _ in range(12):
        b.observe_window(setup, v, False)
    assert b.rogue_probs()[2] < 1e-3
    assert b.drop_probs()[2] + b.rogue_probs()[1] > 0.99
    assert 0.1 < b.drop_probs()[2] < 0.9  # order never changed, so the two cannot be told apart yet


@pytest.mark.parametrize("follows", ["onu", "victim"])
def test_slot_move_separates_drop_fault_from_overrunning_neighbour(follows):
    b = make_adaptive_belief(8, AdaptiveConfig())
    v = np.zeros(8, bool)
    v[2] = True
    for _ in range(12):
        b.observe_window(window_setup(PassiveObserve(1), 8), v, False)
    moved = window_setup(SlotReassignment(range(8, 0, -1)), 8)  # now ONU 1 follows ONU 2
    w = v.copy()
    if follows == "onu":  # the damage moves with ONU 2's slot
        w[:] = False
        w[0] = True
    for _ in range(6):
        b.observe_window(moved, w, False)
    assert (b.rogue_probs()[1] if follows == "onu" else b.drop_probs()[2]) > 0.99


def test_order_and_gap_give_the_right_successor():
    s = window_setup(SlotReassignment([3, 1, 4, 2], {1}), 4)
    assert s.successor.tolist() == [-1, -1, 0, 1]  # 3->1, 1->gap, 4->2, 2->end of map
    assert window_setup(PassiveObserve(1), 4, granted=(1, 3)).successor.tolist() == [2, -1, -1, -1]


# ---- burst model ---------------------------------------------------------------------
def test_independent_dynamics_reduce_to_the_v1_binomial_update():
    prior = SpacePrior(compliance=((1.0, 1.0),), steady=0.0, independent=1.0, bursty=0.0)
    space = HypothesisSpace(4, prior)
    b = AdaptiveBelief(ObservationModel(space, leak=0.0, use_location=False))
    start = b.weights.copy()
    setup = window_setup(DisableGroup({1}), 4)
    for hit in (True, False, True, True):
        b.observe_window(setup, np.array([False, hit, False, False]), False)
    a = 1 - 0.95 * (1 - space.duty * 0.9)
    vis = ObservationModel(space).visibility(setup) > 0
    expect = start * np.where(vis[:, None], a**3 * (1 - a), 0.05**3 * 0.95)
    assert np.allclose(b.weights, expect / expect.sum())


def test_forward_filter_matches_brute_force():
    dyn = Dynamics(0.35, 4.0)
    space = HypothesisSpace(2)
    space.dynamics, space.dynamics_prior = (dyn,), np.array([1.0])
    space.duty, space.p_enter, space.p_stay, space.is_bursty = (np.array([x]) for x in (dyn.duty, dyn.p_enter, dyn.p_stay, True))
    b = AdaptiveBelief(ObservationModel(space, leak=0.0))
    setup = window_setup(PassiveObserve(1), 2)
    seq = [0, 1, 1, 0, 0, 1]
    v = [np.array([False, bool(x)]) for x in seq]
    emis = [b._emissions(setup, x[None], np.array([False])) for x in v]
    like = np.zeros(space.n_instances)
    for path in itertools.product((0, 1), repeat=len(seq)):
        p = np.full(space.n_instances, dyn.duty if path[0] else 1 - dyn.duty)
        for t, on in enumerate(path):
            if t:
                stay = dyn.p_stay if path[t - 1] else dyn.p_enter
                p = p * (stay if on else 1 - stay)
            p = p * (emis[t][0][0] if on else emis[t][1][0])
        like += p
    for x in v:
        b.observe_window(setup, x, False)
    expect = space.instance_prior * like
    assert np.allclose(b.instance_probs(), expect / expect.sum())


def test_dynamics_match_the_simulator_chain():
    d, spec = Dynamics(0.35, 4.0), Bursty.from_duty(0.35, 4.0)
    assert d.p_enter == pytest.approx(spec.p_enter) and 1 - d.p_stay == pytest.approx(spec.p_exit)
    with pytest.raises(ValueError):
        Dynamics(0.95, 2.0)


def test_quiet_spell_is_weaker_evidence_for_a_bursty_source():
    """Ten quiet windows with ONU 1 off: with bursts allowed, less certain that ONU 1 is the source."""
    out = []
    for bursts in (True, False):
        b = make_adaptive_belief(4, AdaptiveConfig(use_bursts=bursts, use_location=False))
        v = np.array([False, True, False, False])
        for x in [1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0]:
            b.observe_window(window_setup(PassiveObserve(1), 4), v & bool(x), False)
        for _ in range(10):
            b.observe_window(window_setup(DisableGroup({1}), 4), np.zeros(4, bool), False)
        out.append(b.rogue_probs()[0] + b.drop_probs()[0])
    assert out[0] < out[1]


def test_posterior_is_normalised_and_causes_add_up():
    b = make_adaptive_belief(16, AdaptiveConfig())
    sim = PonSimulator(Scenario("x", "hand", 3, 16, rogue=RogueSpec(5, Bursty.from_duty(0.3, 5))))
    for a in (PassiveObserve(20), DisableGroup({1, 2, 3, 4}, 8), SilentWindow(3), SlotReassignment(range(16, 0, -1), {5}, 8)):
        b.update(a, sim.run(a).observations)
        assert b.weights.sum() == pytest.approx(1.0) and b.cause_probs().sum() == pytest.approx(1.0)
        assert ((b.active >= 0) & (b.active <= 1)).all()
        assert sum(b.mechanism_probs().values()) == pytest.approx(1.0)


def test_engine_is_calibrated_on_its_own_model():
    """Simulation-based calibration: truth drawn from the prior, data from the model itself."""
    rng = np.random.default_rng(7)
    n, hits, stated = 4, [], []
    base = make_adaptive_belief(n, AdaptiveConfig(leak=0.0))
    sp = base.space
    acts = [PassiveObserve(1), DisableGroup({1, 2}), PauseGrants({3}), SlotReassignment([4, 3, 2, 1], {2}), SilentWindow(1)]
    for _ in range(600):
        x = rng.choice(sp.n_instances, p=sp.instance_prior)
        y = rng.choice(len(sp.dynamics), p=sp.dynamics_prior)
        b, on = base.copy(), rng.random() < sp.duty[y]
        for t in range(24):
            setup = window_setup(acts[(t // 4) % len(acts)], n)
            vis = on and rng.random() < base.model.visibility(setup)[x]
            v, light = base.model.sample(setup, np.array([x]), np.array([vis]), rng)
            b.observe_window(setup, v[0], bool(light[0]))
            on = rng.random() < (sp.p_stay[y] if on else sp.p_enter[y])
        c, p = b.top_cause()
        hits.append(c == sp.cause[x])
        stated.append(p)
    z = (np.sum(hits) - np.sum(stated)) / np.sqrt(np.sum(np.array(stated) * (1 - np.array(stated))))
    assert abs(z) < 3.5
