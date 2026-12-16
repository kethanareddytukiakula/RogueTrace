import pytest
from scipy.stats import binom

from roguetrace.detection import DetectorConfig, noise_threshold, run_detector
from roguetrace.sim import PonSimulator, generate_scenario


def test_noise_threshold_is_smallest_count_under_alpha():
    m = noise_threshold(20, 0.05, 1e-3)
    assert binom.sf(m - 1, 20, 0.05) <= 1e-3 < binom.sf(m - 2, 20, 0.05)
    assert noise_threshold(4, 0.0, 0.05) == 1


@pytest.mark.parametrize("bad", [dict(k=0, eps=0.05, alpha=0.1), dict(k=4, eps=1.5, alpha=0.1), dict(k=4, eps=0.05, alpha=0.0)])
def test_noise_threshold_validation(bad):
    with pytest.raises(ValueError):
        noise_threshold(**bad)


def test_alarm_fires_on_continuous_rogue_quickly():
    sim = PonSimulator(generate_scenario("continuous", 1))
    det = run_detector(sim, eps=0.05)
    assert det.alarm and det.windows_observed <= 10
    assert sim.window == det.windows_observed


def test_alarm_rarely_fires_on_clean_network():
    alarms = sum(run_detector(PonSimulator(generate_scenario("no_rogue", s)), 0.05, DetectorConfig(horizon=100)).alarm for s in range(30))
    assert alarms <= 3
