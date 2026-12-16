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

### Where each number comes from

| Item | Source |
|---|---|
| Hypotheses: ONU *i* × activity rate *d* × obeys / does not obey, plus "no rogue" | Proposal |
| Disable-test window probability (table above) | Proposal |
| Binomial count over *k* independent windows; Bayes' rule | Proposal |
| ε = 0.05, *q* = 0.9 (defaults) | Proposal worked example |
| *d* grid {0.1, 0.3, 0.5, 0.9} | **Assumption** (`GUESS` in code) |
| P(no rogue) = 0.05 before any test | **Assumption** |
| P(rogue obeys) = 0.9 before any test | **Assumption** |
| ONUs and *d* values equally likely before any test | **Assumption** |
| Watching with nobody disabled = disable test with *S* empty | **Assumption** (follows from the formula) |
| Log-space update | Implementation detail; same maths |

If the hypothesis list leaves out a class (no "no rogue", or no disobedient
rogues), its prior mass goes to the classes that remain. For example, without
disobedient hypotheses obedience is treated as known, as in the worked example.

### Limitations of the observation model

- **Windows are independent.** Bursty rogues or bursty background errors
  break this, and the engine then becomes over-confident.
- **ε and *q* are fixed and known.** A wrong ε or *q* can give confident wrong
  answers; the proposal asks for model-mismatch tests later.
- **At most one rogue**, and its *d* is one of the grid values. A real *d*
  between grid points is approximated by the nearest ones.
- **"Obeys" is all or nothing.** A rogue that obeys only sometimes is not
  modelled.
- **Only disable / observe tests.** Slot-based tests need their own
  likelihood tables (proposal section 6) and are not in V1 module 1.
- **A hypothesis with prior 0 stays at 0 forever**, whatever is observed.
- **Disobedient rogues are hard to clear by design.** A disable test that
  fails to stop interference cannot tell "not in the group" from "in the group
  but ignoring commands", so the engine keeps both possibilities open.

### Input checks

The engine raises `ValueError` for: `n_onus` < 1 or not an integer; ε, *q*,
*d*, P(no rogue) or P(obey) outside [0, 1] or not finite; hypothesis or
disabled ONU ids outside 1..N; duplicate hypotheses or *d* values; `k` < 1;
`positives` outside 0..k; a custom prior that is negative, NaN, infinite or
all zero; and an observation that every hypothesis says is impossible. A
failed update leaves the beliefs unchanged.

### Numerical stability

Beliefs are kept as log-probabilities. Each update adds
`scipy.stats.binom.logpmf` and normalises with `scipy.special.logsumexp`, so a
long series of tests, or one test with thousands of windows, never underflows
to all zeros. `engine.probs` gives ordinary probabilities when needed.

**Tests** (`tests/test_beliefs.py`, 50 tests): the proposal's worked example
(4 ONUs, d = 0.5, q = 0.9, ε = 0.05, disable ONUs 1 and 2 for 4 quiet windows
gives 45.8 / 45.8 / 4.2 / 4.2 %), probabilities always sum to 1, a rogue that
ignores the disable command is not cleared, "no rogue" wins when nothing is
ever seen, every input check above, prior edge cases, 500 repeated tests
matching one combined test, and an update where every likelihood underflows
in ordinary floating point.

**Not in this module:** choosing the next test (planner), deciding when to
stop, the simulator, baselines and the dashboard. Those are later modules.
