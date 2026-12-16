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
