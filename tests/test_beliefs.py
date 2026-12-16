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
