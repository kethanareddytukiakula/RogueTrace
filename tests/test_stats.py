import numpy as np
import pytest

from roguetrace.stats import holm, mcnemar, paired_bootstrap


def test_mcnemar_counts_only_disagreements():
    a = [1] * 10 + [1] * 8 + [0] * 1 + [0] * 5
    b = [1] * 10 + [0] * 8 + [1] * 1 + [0] * 5
    only_a, only_b, p = mcnemar(a, b)
    assert (only_a, only_b) == (8, 1)
    assert p == pytest.approx(2 * (1 + 9) / 2**9)  # P(X <= 1) + P(X >= 8), X ~ Bin(9, 1/2)
    assert mcnemar([1, 0], [1, 0]) == (0, 0, 1.0)


def test_holm_worked_example():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.9, 0.8]) == [1.0, 1.0]


def test_paired_bootstrap():
    rng = np.random.default_rng(1)
    b = rng.normal(size=400)
    a = b + 1 + rng.normal(scale=0.5, size=400)
    mean, lo, hi = paired_bootstrap(a, b, strata=[i % 4 for i in range(400)])
    assert lo < mean < hi and lo < 1 < hi and hi - lo < 0.2
    assert paired_bootstrap([2.0] * 5, [1.0] * 5) == (1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        paired_bootstrap([], [])
