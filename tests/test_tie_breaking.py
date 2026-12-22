"""Decisions must not depend on floating-point rounding noise (V1 reproducibility fix).

Different CPUs and NumPy/SciPy builds round differently in the last bit. V1
broke exact ties between planner scores (and between suspect probabilities)
by whichever value came out a few ulps larger, so the same trial could take a
different path on another machine (periodic, seed 100003, 16 ONUs ended
"beliefs_stalled" here and "budget_used_up" elsewhere). Model v1.0.1 breaks
ties explicitly; model v1 keeps the V1.0 behaviour for the frozen results.
"""

import numpy as np
import pytest

import roguetrace.beliefs as bl
from roguetrace.beliefs import TIE_TOL, order_desc
from roguetrace.evaluation import MethodConfigs, run_trial
from roguetrace.investigation import RogueTraceConfig
from roguetrace.planner import PlannerConfig
from roguetrace.stopping import StoppingConfig


def test_order_desc_matches_stable_sort_and_ignores_rounding_noise():
    assert order_desc([0.2, 0.5, 0.2, 0.1]) == [1, 0, 2, 3]       # exact ties keep index order
    assert order_desc([0.3, 0.3 + 1e-16, 0.1]) == [0, 1, 2]       # rounding-level gap is a tie
    assert order_desc([0.3, 0.3 + 1e-16, 0.1][::-1]) == [1, 2, 0]
    assert order_desc([0.3, 0.3 + 10 * TIE_TOL]) == [1, 0]         # a real difference still counts
    assert order_desc([]) == []


def tuned(model):
    """V1's tuned RogueTrace settings (lam = 1.0, stall_tests = 8) under the given model."""
    return MethodConfigs(roguetrace=RogueTraceConfig(planner=PlannerConfig(lam=1.0), stopping=StoppingConfig(stall_tests=8), model=model))


def _noisy(monkeypatch, seed):
    orig = bl.BeliefEngine.update
    rng = np.random.default_rng(seed)

    def noisy_update(self, *args, **kwargs):
        orig(self, *args, **kwargs)
        self.log_probs = self.log_probs * (1 + rng.uniform(-2e-16, 2e-16, self.log_probs.shape))

    monkeypatch.setattr(bl.BeliefEngine, "update", noisy_update)


COLS = ("verdict", "named_onu", "reason", "n_tests", "time_to_decision_s", "disrupted_onu_s", "result")


@pytest.mark.parametrize("kind,seed,n", [("periodic", 100003, 16), ("random_intermittent", 100001, 16), ("bursty", 100002, 16)])
def test_v101_trial_is_unchanged_by_last_bit_noise(monkeypatch, kind, seed, n):
    clean = run_trial(kind, seed, n, "roguetrace", tuned("v1.0.1"))
    _noisy(monkeypatch, seed)
    noisy = run_trial(kind, seed, n, "roguetrace", tuned("v1.0.1"))
    for col in COLS:
        assert clean[col] == noisy[col], col


def test_v1_legacy_is_rounding_sensitive_as_documented(monkeypatch):
    # Documents the V1.0 limitation (results/v1.0/README.md); not a target behaviour.
    clean = run_trial("periodic", 100003, 16, "roguetrace", tuned("v1"))
    assert (clean["reason"], clean["n_tests"], clean["disrupted_onu_s"]) == ("beliefs_stalled", 21, 320.0)  # frozen row
    _noisy(monkeypatch, 0)
    noisy = run_trial("periodic", 100003, 16, "roguetrace", tuned("v1"))
    assert any(clean[c] != noisy[c] for c in COLS)
