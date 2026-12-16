import math

import numpy as np
import pytest

from roguetrace.beliefs import (
    BeliefEngine,
    Hypothesis,
    build_hypotheses,
    uniform_prior,
    window_probability,
)


def worked_example_engine() -> BeliefEngine:
    # Proposal worked example: 4 ONUs, d = 0.5 and obedience known, no "no rogue".
    hyps = build_hypotheses(4, d_values=(0.5,), include_disobedient=False, include_no_rogue=False)
    return BeliefEngine(4, eps=0.05, q=0.9, hypotheses=hyps)


def test_worked_example_from_proposal():
    eng = worked_example_engine()
    assert eng.onu_probabilities() == pytest.approx({1: 0.25, 2: 0.25, 3: 0.25, 4: 0.25})

    lik = eng.likelihood(disabled={1, 2}, k=4, positives=0)
    assert lik[0] == pytest.approx(0.815, abs=5e-4)  # rogue among the disabled ONUs
    assert lik[2] == pytest.approx(0.075, abs=1e-3)  # rogue not disabled

    eng.update(disabled={1, 2}, k=4, positives=0)
    assert eng.onu_probabilities() == pytest.approx(
        {1: 0.458, 2: 0.458, 3: 0.042, 4: 0.042}, abs=5e-4
    )


def test_window_probability_table():
    eps, q = 0.05, 0.9
    active = 1 - (1 - eps) * (1 - 0.5 * q)
    S = frozenset({1})
    assert window_probability(Hypothesis(None), S, eps, q) == pytest.approx(eps)
    assert window_probability(Hypothesis(1, 0.5, True), S, eps, q) == pytest.approx(eps)
    assert window_probability(Hypothesis(1, 0.5, False), S, eps, q) == pytest.approx(active)
    assert window_probability(Hypothesis(2, 0.5, True), S, eps, q) == pytest.approx(active)


@pytest.mark.parametrize("positives", [0, 2, 5])
def test_posterior_sums_to_one(positives):
    eng = BeliefEngine(6)
    assert eng.probs.sum() == pytest.approx(1.0)
    eng.update(disabled={1, 2, 3}, k=5, positives=positives)
    assert eng.probs.sum() == pytest.approx(1.0)
    total = sum(eng.onu_probabilities().values()) + eng.p_no_rogue()
    assert total == pytest.approx(1.0)


def test_disobedient_rogue_not_cleared_when_disable_fails():
    eng = BeliefEngine(4)
    before = eng.p_disobedient()
    # ONUs 1 and 2 disabled, but interference continues in every window.
    eng.update(disabled={1, 2}, k=6, positives=6)
    probs = eng.onu_probabilities()
    # ONUs 1 and 2 keep real probability via "does not obey".
    assert probs[1] > 0.02 and probs[2] > 0.02
    assert eng.p_disobedient() > before
    # A rogue in ONU 1 that ignores the disable explains the data as well as ONU 3.
    h_disobey_1 = eng.hypotheses.index(Hypothesis(1, 0.9, False))
    h_obey_3 = eng.hypotheses.index(Hypothesis(3, 0.9, True))
    lik = eng.likelihood({1, 2}, 6, 6)
    assert lik[h_disobey_1] == pytest.approx(lik[h_obey_3])


def test_no_rogue_wins_when_nothing_is_ever_seen():
    eng = BeliefEngine(4)
    for group in ({1, 2}, {3, 4}, set(), set()):
        eng.update(disabled=group, k=10, positives=0)
    assert eng.p_no_rogue() > max(eng.onu_probabilities().values())
    assert eng.p_no_rogue() > 0.5


def test_prior_shares():
    hyps = build_hypotheses(4, d_values=(0.2, 0.8))
    prior = uniform_prior(hyps, p_no_rogue=0.1, p_obey=0.75)
    eng = BeliefEngine(4, hypotheses=hyps, prior=prior)
    assert eng.p_no_rogue() == pytest.approx(0.1)
    assert eng.p_disobedient() == pytest.approx(0.9 * 0.25)
    assert eng.onu_probabilities() == pytest.approx({i: 0.225 for i in range(1, 5)})


def test_entropy_of_uniform_eight_onus_is_three_bits():
    hyps = build_hypotheses(8, include_no_rogue=False)
    assert BeliefEngine(8, hypotheses=hyps).entropy_bits() == pytest.approx(3.0)


def test_bad_inputs_rejected():
    eng = BeliefEngine(2)
    with pytest.raises(ValueError):
        eng.update({1}, k=3, positives=4)
    with pytest.raises(ValueError):
        BeliefEngine(2, prior=np.ones(3))
    certain = BeliefEngine(1, eps=0.0, q=1.0, hypotheses=[Hypothesis(1, 1.0, True)])
    with pytest.raises(ValueError):
        certain.update(set(), k=3, positives=0)  # impossible under the only hypothesis


# ---- hardening: input validation -------------------------------------------
@pytest.mark.parametrize("n", [0, -1, 2.5, True, "4"])
def test_invalid_n_onus(n):
    with pytest.raises(ValueError):
        BeliefEngine(n)
    with pytest.raises(ValueError):
        build_hypotheses(n)


@pytest.mark.parametrize("bad", [-0.01, 1.01, float("nan"), float("inf"), None])
def test_invalid_eps_and_q(bad):
    with pytest.raises(ValueError):
        BeliefEngine(4, eps=bad)
    with pytest.raises(ValueError):
        BeliefEngine(4, q=bad)


def test_boundary_eps_and_q_allowed():
    BeliefEngine(4, eps=0.0, q=1.0)
    BeliefEngine(4, eps=1.0, q=0.0)


@pytest.mark.parametrize("d_values", [(-0.1,), (1.5,), (float("nan"),), (), (0.5, 0.5)])
def test_invalid_d_grid(d_values):
    with pytest.raises(ValueError):
        build_hypotheses(4, d_values=d_values)


def test_invalid_hypotheses():
    with pytest.raises(ValueError):
        Hypothesis(0, 0.5)          # ONU ids start at 1
    with pytest.raises(ValueError):
        Hypothesis(1, 1.2)          # d outside [0, 1]
    with pytest.raises(ValueError):
        Hypothesis(None, 0.5)       # "no rogue" has no activity rate
    with pytest.raises(ValueError):
        BeliefEngine(2, hypotheses=[Hypothesis(3, 0.5)])   # ONU 3 on a 2-ONU PON
    with pytest.raises(ValueError):
        BeliefEngine(2, hypotheses=[Hypothesis(1, 0.5), Hypothesis(1, 0.5)])
    with pytest.raises(ValueError):
        BeliefEngine(2, hypotheses=[])


@pytest.mark.parametrize("disabled", [{0}, {5}, {-1}, {1.5}, {"1"}])
def test_invalid_disabled_ids(disabled):
    eng = BeliefEngine(4)
    with pytest.raises(ValueError):
        eng.update(disabled, k=3, positives=0)
    with pytest.raises(ValueError):
        eng.likelihood(disabled, k=3, positives=0)


@pytest.mark.parametrize("k, positives", [(0, 0), (-1, 0), (3, 4), (3, -1), (2.0, 1), (3, 1.5)])
def test_likelihood_and_update_validate_k_and_positives(k, positives):
    eng = BeliefEngine(4)
    before = eng.probs.copy()
    for call in (eng.likelihood, eng.log_likelihood, eng.update):
        with pytest.raises(ValueError):
            call({1}, k=k, positives=positives)
    np.testing.assert_array_equal(eng.probs, before)  # failed update leaves beliefs alone


# ---- hardening: priors -----------------------------------------------------
@pytest.mark.parametrize("kw", [{"p_no_rogue": -0.1}, {"p_no_rogue": 1.1}, {"p_obey": 2.0},
                                {"p_obey": float("nan")}])
def test_invalid_prior_parameters(kw):
    with pytest.raises(ValueError):
        uniform_prior(build_hypotheses(4), **kw)


@pytest.mark.parametrize("prior", [[-1, 1, 1], [0, 0, 0], [np.nan, 1, 1], [np.inf, 1, 1]])
def test_invalid_custom_prior(prior):
    hyps = build_hypotheses(1, d_values=(0.5,), include_disobedient=False)  # 2 hyps
    hyps.append(Hypothesis(1, 0.9))
    with pytest.raises(ValueError):
        BeliefEngine(1, hypotheses=hyps, prior=prior)


def test_prior_edge_cases_normalise_without_nan():
    cases = [
        (dict(include_no_rogue=False), dict(p_no_rogue=1.0)),   # no-rogue absent: mass to rogues
        (dict(include_disobedient=False), dict(p_obey=0.0)),    # disobedient absent: obedience known
        ({}, dict(p_no_rogue=1.0)),                             # rogue classes get zero
        ({}, dict(p_no_rogue=0.0, p_obey=0.0)),                 # only disobedient rogues
    ]
    for build_kw, prior_kw in cases:
        hyps = build_hypotheses(3, **build_kw)
        prior = uniform_prior(hyps, **prior_kw)
        assert np.all(np.isfinite(prior)) and np.all(prior >= 0)
        assert prior.sum() == pytest.approx(1.0)

    only_none = uniform_prior([Hypothesis(None)], p_no_rogue=0.0)
    assert only_none == pytest.approx([1.0])

    # Absent class keeps the ratio between the classes that are present.
    hyps = build_hypotheses(3, include_disobedient=False)
    eng = BeliefEngine(3, hypotheses=hyps, prior=uniform_prior(hyps, p_no_rogue=0.2, p_obey=0.0))
    assert eng.p_no_rogue() == pytest.approx(0.2)


def test_zero_prior_hypothesis_stays_zero_and_update_is_finite():
    eng = BeliefEngine(4, prior=uniform_prior(build_hypotheses(4), p_no_rogue=0.0))
    eng.update({1, 2}, k=20, positives=0)
    assert eng.p_no_rogue() == 0.0
    assert np.all(np.isfinite(eng.probs)) and eng.probs.sum() == pytest.approx(1.0)


# ---- hardening: numerical stability ----------------------------------------
def test_repeated_observations_match_one_combined_test():
    # 500 quiet tests of 4 windows == one quiet test of 2000 windows,
    # because (1-p)^4 multiplied 500 times is (1-p)^2000.
    a, b = worked_example_engine(), worked_example_engine()
    for _ in range(500):
        a.update({1, 2}, k=4, positives=0)
    b.update({1, 2}, k=2000, positives=0)
    np.testing.assert_allclose(a.log_probs, b.log_probs, rtol=1e-9)
    assert np.all(np.isfinite(a.probs)) and a.probs.sum() == pytest.approx(1.0)
    # ONUs 3 and 4 are ~1e-2000 in linear space, but finite in log space.
    assert a.probs[2] == 0.0 and np.isfinite(a.log_probs[2])


def test_update_survives_likelihood_underflow():
    # Every likelihood underflows to 0.0 in linear space, yet the update is well defined.
    hyps = [Hypothesis(1, 0.5), Hypothesis(None)]
    eng = BeliefEngine(1, eps=0.05, q=0.9, hypotheses=hyps, prior=[0.5, 0.5])
    k, x = 20000, 6000
    assert np.all(eng.likelihood(set(), k, x) == 0.0)
    eng.update(set(), k=k, positives=x)
    p_rogue = 1 - 0.95 * (1 - 0.45)
    log_ratio = x * math.log(p_rogue / 0.05) + (k - x) * math.log((1 - p_rogue) / 0.95)
    assert eng.log_probs[0] - eng.log_probs[1] == pytest.approx(log_ratio, rel=1e-9)
    assert np.all(np.isfinite(eng.probs)) and eng.probs.sum() == pytest.approx(1.0)
