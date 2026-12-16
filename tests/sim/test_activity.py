import numpy as np
import pytest

from roguetrace.sim import Bursty, Continuous, Periodic, RandomIntermittent, activity_from_dict


def run(spec, n, seed=0):
    rng = np.random.default_rng(seed)
    proc = spec.process()
    return np.array([proc.step(float(u)) for u in rng.random(n)])


def test_continuous_always_active():
    assert run(Continuous(), 50).all()


def test_periodic_pattern_and_phase():
    seq = run(Periodic(period=5, on_windows=2, phase=1), 10)
    # (w + 1) % 5 < 2  ->  active at w = 0, 4, 5, 9
    assert np.flatnonzero(seq).tolist() == [0, 4, 5, 9]
    assert Periodic(5, 2).duty == pytest.approx(0.4)


def test_random_intermittent_duty():
    seq = run(RandomIntermittent(0.3), 20000)
    assert seq.mean() == pytest.approx(0.3, abs=0.02)


def test_bursty_duty_and_burst_length():
    spec = Bursty.from_duty(duty=0.25, mean_burst=5.0)
    assert spec.duty == pytest.approx(0.25)
    assert spec.mean_burst == pytest.approx(5.0)
    seq = run(spec, 50000, seed=1)
    assert seq.mean() == pytest.approx(0.25, abs=0.03)
    # mean run length of active windows
    runs, cur = [], 0
    for a in seq:
        if a:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    assert np.mean(runs) == pytest.approx(5.0, rel=0.1)


def test_bursty_is_more_correlated_than_iid():
    b = run(Bursty.from_duty(0.3, 8.0), 20000).astype(float)
    i = run(RandomIntermittent(0.3), 20000).astype(float)
    lag1 = lambda x: np.corrcoef(x[:-1], x[1:])[0, 1]
    assert lag1(b) > 0.5
    assert abs(lag1(i)) < 0.05


@pytest.mark.parametrize("spec", [Continuous(), Periodic(7, 3, 2), RandomIntermittent(0.2), Bursty(0.1, 0.3, True)])
def test_dict_round_trip(spec):
    assert activity_from_dict(spec.to_dict()) == spec


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Periodic(0, 1),
        lambda: Periodic(4, 5),
        lambda: Periodic(4, 2, phase=4),
        lambda: RandomIntermittent(1.5),
        lambda: Bursty(0.0, 0.5),
        lambda: Bursty.from_duty(0.9, 1.0),
    ],
)
def test_invalid_parameters_rejected(factory):
    with pytest.raises(ValueError):
        factory()


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        activity_from_dict({"kind": "nope"})
