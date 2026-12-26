# V1.0.1 baseline: V1 with explicit, platform-independent tie-breaking

Generated once with

```bash
python -m roguetrace.experiments --model v1.0.1 --out results/v1.0.1
python -m roguetrace.compare results/v1.0 results/v1.0.1 --labels v1.0 v1.0.1 --out results/v1.0.1/COMPARISON.md
```

and then kept fixed: `python -m roguetrace.experiments` refuses to write here,
and `tests/test_reproducibility_v101.py` checks the SHA-256 of every file and
re-runs a sample of rows. **V1.1 Stage 3 and later are compared against this
folder.** The original V1.0 baseline in `results/v1.0/` is unchanged and stays
the historical record of V1 as merged in PR 1.

| File | SHA-256 |
|---|---|
| REPORT.md | 9279c9ff4ea7c3a638996162c20e9584250b655f0c529497a5a4e66ba321e1f6 |
| summary.json | 09d6ed36dd3bfb5b2013c917dab37ed7c554f0dbdb4ed634484919425fcb0145 |
| trials.csv | 1cbca643bd8a071d92247cb7cb7dbcd79fdb94c82b2b19d48f032358e99d3a93 |
| COMPARISON.md | 62a0bcaed325da0f081307f0ddc7f2a0625c97fcd99b5ccc8f07ee9b2ee62825 |

## What changed from V1.0

Only tie-breaking (`roguetrace.beliefs.order_desc`, model field `tie_tol`).
V1 ranks planner scores and suspect probabilities with `np.argsort` /
`np.argmax` / Python `sort`. When two candidates are equal in exact arithmetic
(for example disabling ONU 3 or ONU 7 when both are equally suspect) their
computed values can differ in the last bit, and that bit decides which test
runs. The last bit depends on the CPU, the NumPy/SciPy build and the order of
floating-point operations, so V1's test sequence is not portable. That is why
periodic seed 100003 at 16 ONUs ends `beliefs_stalled` here and
`budget_used_up` on another machine.

v1.0.1 treats values within `1e-12` of the leading value as tied and then picks
the lowest index (the first candidate in a fixed generation order; for suspects,
the lowest ONU number). Everything else is the V1 model: same hypotheses,
likelihood, prior, planner score, costs, stopping thresholds, budgets, tuning
grid and seeds. The tuned settings came out the same (`lam=1.0, stall_tests=8`).
`1e-12` is far above last-bit noise (about 1e-16 relative) and far below any
real difference between candidates (see the gaps below).

## Which rows change, and why

The README in `results/v1.0/` and earlier messages said "459 of the 2,100
RogueTrace rows". That is wrong in one detail: 459 is the total over **2,400**
RogueTrace rows, **408 of the 2,100 main-study rows plus 51 of the 300
model-mismatch rows**. Every one of the 7,200 baseline-method rows is identical.
`tests/test_reproducibility_v101.py` asserts these counts.

A row counts as changed if any decision column differs (verdict, named ONU,
stopping reason, result, tests, time, disruption, final confidence). Of the 459:

- 71 change the scored result (correct / false ID / inconclusive);
- 97 change the stopping reason, 210 the number of tests;
- 217 change only time, disruption or final confidence (same verdict, same
  reason, same number of tests), 20 of those only the final confidence.

Mechanism. We re-ran every changed row under v1 with each ranking call
instrumented, and recorded the first call where tie-breaking at 1e-12 would
have picked differently, with the gap between the two candidates:

- **All 459** changed rows contain such a call; it is the only difference
  between the models, so it is the cause.
- 435 first diverge in the **planner's choice of test** (two tests' scores
  within 1e-12, for example disabling either of two equally suspect halves),
  6 in the **top suspect** (two ONUs equally probable) and 18 in the
  **suspect ordering** used to build candidate groups.
- The gap is tiny: median 4.4e-16 (about two units in the last place of a
  score near 1), 453 of 459 at or below 1e-14, none exactly zero. These are
  equal-in-theory values separated by rounding, exactly what makes V1
  platform-dependent.
- The 6 gaps above 1e-14 (largest 8.1e-13) are all in the suspect ordering,
  deep in the list (positions 12 to 61), among ONUs already cleared to
  probabilities far below the 1e-3 suspect cut-off. v1.0.1's tolerance is
  absolute, so such near-zero probabilities count as tied and keep ONU order.
  That reorder is the first difference the instrument sees in those rows; the
  decisive one comes later in the path.
- Ties also occur in rows that do not change: in a random sample of 150
  unchanged 16-ONU rows, 54 contain a differently broken tie whose two choices
  happened to lead to the same outcome.

Once one test differs, the rest of the investigation differs (different
evidence, different beliefs), which is why a single tie can change the tests,
the stopping reason or the verdict. Neither choice is "the right one": both
candidates were equally good by the model's own score. The changes are
therefore not improvements or regressions of the method but a different,
equally valid sample path. The aggregate effect (COMPARISON.md) is within
noise: at 16 ONUs accuracy 59.1% → 59.0%, false identification 4.1% → 3.9%,
inconclusive 36.7% → 37.1%, tests −0.04 (95% CI −0.15 to +0.07), healthy-ONU
disruption −0.74 ONU-s (−2.03 to +0.55).

## Reproducibility checks

- **Repeated runs**: an independent full run on 2026-12-20 (same code, before
  the model was named v1.0.1) and this run on 2026-12-22 agree on all 9,600
  rows.
- **Last-bit noise**: adding ~1e-16 relative noise to the beliefs changes no
  v1.0.1 path (0 of 700 trials at 16 ONUs), against 242 of 700 for v1
  (`tests/test_tie_breaking.py`).
- **Other numerical environments**: the 350 RogueTrace trials at 16 ONUs for
  seeds 100000..100049 (all 7 kinds) were run under v1 and v1.0.1 in three
  environments on this Linux x86-64 machine: NumPy 2.5.3 / SciPy 1.18.1 (the
  one that produced this folder), NumPy 2.1.3 / SciPy 1.14.1 (different
  builds, different OpenBLAS), and the same with NumPy's AVX2, FMA3 and
  AVX-512 kernels disabled (`NPY_DISABLE_CPU_FEATURES`, which changes the
  rounding of vectorised sums). Under **v1, 40 of 350 trials** end with a
  different verdict, reason, test count or disruption in each alternative
  environment. Under **v1.0.1, 0 of 350** do. In v1.0.1 only the final
  confidence differs, in the last bits (at most 9e-16 relative), so a
  regenerated `trials.csv` can differ byte-wise in that column on another
  machine. The row test therefore compares every decision column exactly and
  the final confidence to a relative 1e-12.

`tools/envcheck.py` repeats this check on any machine (`dump` there,
`compare` against a dump from here).

What is still not proven: we have not run on a non-x86 CPU (ARM, Apple
silicon) or on Windows here. The tie tolerance removes the known cause of
divergence, but a genuine (non-tie) difference larger than 1e-12 between
platforms would still change a path; none was seen in the environments above.

## Line endings

`.gitattributes` covers this folder too (`results/** -text`). See
`results/v1.0/README.md` for fixing an old CRLF checkout.
