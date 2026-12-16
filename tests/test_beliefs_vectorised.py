"""Vectorised helpers added to the belief engine for the planner."""

import numpy as np
import pytest

from roguetrace.beliefs import BeliefEngine, entropy_bits, window_probability


def test_vectorised_window_probabilities_match_scalar_formula():
    eng = BeliefEngine(5, eps=0.07, q=0.8)
    for group in (set(), {1}, {2, 4}, {1, 2, 3, 4, 5}):
        vec = eng.window_probabilities(group)
        scalar = [window_probability(h, frozenset(group), 0.07, 0.8) for h in eng.hypotheses]
        np.testing.assert_allclose(vec, scalar)


def test_outcome_matrix_columns_are_distributions():
    eng = BeliefEngine(4)
    m = eng.outcome_matrix({1, 2}, 6)
    assert m.shape == (7, len(eng.hypotheses))
    np.testing.assert_allclose(m.sum(axis=0), 1.0)
    np.testing.assert_allclose(m[0], eng.likelihood({1, 2}, 6, 0))


def test_culprit_distribution_and_ranking():
    eng = BeliefEngine(4)
    eng.update({3, 4}, k=8, positives=0)
    dist = eng.culprit_distribution()
    assert dist.sum() == pytest.approx(1.0)
    assert dist[-1] == pytest.approx(eng.p_no_rogue())
    assert set(eng.ranked_suspects()[:2]) == {3, 4}
    top, p = eng.top_suspect()
    assert top in (3, 4) and p == pytest.approx(eng.onu_probabilities()[top])


def test_copy_is_independent():
    eng = BeliefEngine(4)
    c = eng.copy()
    c.update({1}, 4, 0)
    assert not np.allclose(c.probs, eng.probs)


def test_entropy_helper():
    assert entropy_bits(np.array([0.5, 0.5, 0.0])) == pytest.approx(1.0)
