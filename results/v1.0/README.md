# Frozen V1.0 results

These three files are byte-for-byte copies of `results/` as merged to `main`
in PR 1 (commit `05b3cd9`, tag `v1.0.0`). They are the baseline every V1.1
result is compared against. **Do not edit or regenerate them.**
`python -m roguetrace.experiments` refuses to write into this folder.

| File | SHA-256 |
|---|---|
| REPORT.md | 6c9fa06ea68d9b3f2c6d8ca542fadd0e90c87875321ec1ee58a0ef56499cc0af |
| summary.json | b4493d6032de334b78d1d2667c498369fdbfd33074de01800d1af18c7ef5ff8c |
| trials.csv | 859bf3efc9c31e04676e3fd7bde7fa4341e8ea17b0e305cabf10d0410794b3a7 |

To reproduce them: check out `v1.0.0` (or run this branch with `--model v1`),
then `python -m roguetrace.experiments --out <folder>`. Same seeds (tuning
0..29, reporting 100000..100099), same 8,400 + 1,200 trials.
`tests/test_reproducibility.py` re-runs a fixed sample of rows and checks
they match `trials.csv` exactly.

## Line endings (Windows)

`.gitattributes` marks `results/**` as binary-safe (`-text`) so Git never
converts line endings here. A checkout made before that file existed, with
`core.autocrlf=true`, has CRLF line endings in `REPORT.md` and
`summary.json` and fails the hash test (the test says so). Fix the working
copy without touching the repository:

```bash
git rm --cached -r -q results/v1.0 && git checkout -- results/v1.0
```

## Numerical environment (known limitation)

The trial rows reproduce exactly in the environment that produced them
(Linux x86-64, Python 3.13.18, SciPy 1.18.1, NumPy 2.5.x; checked again with
NumPy 2.5.3). They may not reproduce on another CPU or library build. V1's
planner and suspect ranking break exact or near-exact ties between scores by
whichever value comes out larger in the last bit. Rounding at that level
differs between builds, so some trials take a different path elsewhere. For
example, periodic seed 100003 at 16 ONUs ends `beliefs_stalled` here and
`budget_used_up` on another machine.

Measured here (diagnostic): adding ~1e-16 relative noise to the beliefs
changed the path of 242 of 700 RogueTrace trials at 16 ONUs and the scored
result of 60. Breaking ties explicitly (scores within 1e-12 count as equal)
removes that sensitivity (0 of 700), but it changes 459 of the 2,100 frozen
RogueTrace rows in this environment. It would therefore define a new
baseline, not reproduce this one. It has not been applied.
