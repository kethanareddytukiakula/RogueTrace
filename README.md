# RogueTrace

RogueTrace finds a rogue ONU (an Optical Network Unit that transmits when it
should not) on a Passive Optical Network. It treats the search as a series of
small experiments: keep a probability for every ONU, run the test that teaches
the most, and stop when the evidence is strong enough. This repository is the
V1 implementation of the Nokia Ideathon 2026 proposal, built one module at a
time.

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Module 1: belief engine (`roguetrace/beliefs.py`)

The belief engine answers one question: given the tests run so far, how likely
is each explanation of the alarm?

**Hypotheses.** Each one reads "ONU *i* is the rogue, it interferes in a
fraction *d* of windows, and it does / does not obey commands". One extra
hypothesis says "no rogue" (for example, a fibre fault).

**Observation model** (proposal section 6). For a disable test on group *S*,
with false-error rate ε and detection chance *q*, one window shows
interference with probability

| Situation | Probability |
|---|---|
| no rogue | ε |
| rogue is in *S* and obeys | ε |
| otherwise | 1 − (1 − ε)(1 − *d q*) |

Over *k* independent windows the number of bad windows is binomial. Bayes'
rule, P(H | E) = P(E | H) P(H) / P(E), then gives the new beliefs. Watching
without disabling anyone is the same test with *S* empty.

```python
from roguetrace.beliefs import BeliefEngine

eng = BeliefEngine(n_onus=4, eps=0.05, q=0.9)
eng.update(disabled={1, 2}, k=4, positives=0)   # 4 quiet windows
print(eng.onu_probabilities(), eng.p_no_rogue(), eng.p_disobedient())
```

**Guesses, not from the proposal** (marked `GUESS` in the code, to be tuned
on simulated scenarios later):

- activity-rate grid *d* ∈ {0.1, 0.3, 0.5, 0.9}
- prior P(no rogue) = 0.05
- prior P(rogue obeys) = 0.9
- ONUs and *d* values equally likely a priori

**Tests** (`tests/test_beliefs.py`): the proposal's worked example (4 ONUs,
d = 0.5, q = 0.9, ε = 0.05, disable ONUs 1 and 2 for 4 quiet windows gives
45.8 / 45.8 / 4.2 / 4.2 %), probabilities always sum to 1, a rogue that ignores
the disable command is not cleared, and "no rogue" wins when nothing is ever
seen.

**Not in this module:** choosing the next test (planner), deciding when to
stop, the simulator, baselines and the dashboard. Those are later modules.
