"""The v1.0.1 baseline (results/v1.0.1) stays fixed, reproduces, and differs from
the frozen V1.0 baseline exactly where documented.

These checks are added next to tests/test_reproducibility.py, which still
guards results/v1.0 unchanged.
"""

import csv
import hashlib
import json
import math
from pathlib import Path

import pytest

from roguetrace import experiments
from roguetrace.compare import compare
from roguetrace.evaluation import run_trial
from roguetrace.experiments import BASELINE_V101, FROZEN_RESULTS, baseline_grid, roguetrace_grid

V101_SHA256 = {
    "REPORT.md": "9279c9ff4ea7c3a638996162c20e9584250b655f0c529497a5a4e66ba321e1f6",
    "summary.json": "09d6ed36dd3bfb5b2013c917dab37ed7c554f0dbdb4ed634484919425fcb0145",
    "trials.csv": "1cbca643bd8a071d92247cb7cb7dbcd79fdb94c82b2b19d48f032358e99d3a93",
    "COMPARISON.md": "62a0bcaed325da0f081307f0ddc7f2a0625c97fcd99b5ccc8f07ee9b2ee62825",
}
DECISION_COLUMNS = (
    "kind,seed,n_onus,method,sim_eps,sim_q,rogue_onu,rogue_mode,rogue_duty,alarm,detection_time_s,verdict,"
    "named_onu,reason,result,n_tests,time_to_decision_s,disrupted_onu_s,healthy_disrupted_onu_s,confidence,model"
).split(",")
KEY = ("kind", "seed", "n_onus", "method", "sim_eps", "sim_q")


def _read(folder):
    with open(folder / "trials.csv", newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("name", sorted(V101_SHA256))
def test_v101_files_unchanged(name):
    data = (BASELINE_V101 / name).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != V101_SHA256[name]:
        lf = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
        hint = " The file differs only by CRLF line endings: see results/v1.0/README.md." if lf == V101_SHA256[name] else ""
        pytest.fail(f"{name}: SHA-256 {digest} != v1.0.1 baseline {V101_SHA256[name]}.{hint}")


def test_v101_is_labelled_and_distinct_from_v10():
    meta = json.loads((BASELINE_V101 / "summary.json").read_text())["meta"]
    assert meta["model"] == "v1.0.1"
    assert "model v1.0.1" in (BASELINE_V101 / "REPORT.md").read_text(encoding="utf-8").splitlines()[0]
    rt = [r for r in _read(BASELINE_V101) if r["method"] == "roguetrace"]
    assert rt and {r["model"] for r in rt} == {"v1.0.1"}
    assert "model" not in _read(FROZEN_RESULTS)[0]  # V1.0 predates the column


def test_v101_differs_from_v10_only_in_roguetrace_rows_documented():
    """408 of 2,100 main-study and 51 of 300 model-mismatch RogueTrace rows change;
    every baseline row is identical. Same tuned settings, seeds and noise."""
    old = {tuple(r[k] for k in KEY): r for r in _read(FROZEN_RESULTS)}
    new = {tuple(r[k] for k in KEY): r for r in _read(BASELINE_V101)}
    assert old.keys() == new.keys() and len(old) == 9600
    cols = [c for c in DECISION_COLUMNS if c != "model"]
    changed = {k for k in old if any(old[k][c] != new[k][c] for c in cols)}
    assert {k[3] for k in changed} == {"roguetrace"}
    main = [k for k in changed if k[4] == "0.05"]
    mismatch = [k for k in changed if k[4] != "0.05"]
    assert (len(main), len(mismatch)) == (408, 51)
    m_old = json.loads((FROZEN_RESULTS / "summary.json").read_text())["meta"]["tuning"]
    m_new = json.loads((BASELINE_V101 / "summary.json").read_text())["meta"]["tuning"]
    assert {k: v["best"] for k, v in m_old.items()} == {k: v["best"] for k, v in m_new.items()}


def test_comparison_report_regenerates_exactly(monkeypatch):
    """results/v1.0.1/COMPARISON.md is exactly what `python -m roguetrace.compare` writes."""
    monkeypatch.chdir(BASELINE_V101.parent.parent)
    text = compare(Path("results/v1.0"), Path("results/v1.0.1"), "v1.0", "v1.0.1")
    assert text == (BASELINE_V101 / "COMPARISON.md").read_text(encoding="utf-8")


def test_comparison_report_does_not_depend_on_the_operating_system(monkeypatch):
    """Windows prints paths with backslashes; the report must not."""
    class BackslashPath(type(Path())):
        def __str__(self):
            return super().__str__().replace("/", "\\")

        def __fspath__(self):
            return self.as_posix()

        def as_posix(self):
            return super().__str__().replace("\\", "/")

    monkeypatch.chdir(BASELINE_V101.parent.parent)
    text = compare(BackslashPath("results/v1.0"), BackslashPath("results/v1.0.1"), "v1.0", "v1.0.1")
    assert text == (BASELINE_V101 / "COMPARISON.md").read_text(encoding="utf-8")


def _tuned():
    meta = json.loads((BASELINE_V101 / "summary.json").read_text())["meta"]
    rt, bl = roguetrace_grid("v1.0.1"), baseline_grid()
    return {m: (rt if m == "roguetrace" else bl)[t["best"]] for m, t in meta["tuning"].items()}


def _sample():
    """Every method and kind at 16 ONUs, RogueTrace and group testing at 32 ONUs, the
    mismatch rows, for two seeds; plus every changed RogueTrace row at 16 ONUs for one seed."""
    picked, seen = [], set()
    for r in _read(BASELINE_V101):
        key = (r["method"], r["kind"], r["n_onus"], r["sim_eps"])
        want = (r["n_onus"] == "16" and r["sim_eps"] == "0.05") or (
            r["n_onus"] == "32" and r["method"] in ("roguetrace", "group_testing")) or r["sim_eps"] == "0.1"
        if want and key not in seen and int(r["seed"]) in (100003, 100004):
            seen.add(key)
            picked.append(r)
    return picked


def _same(old, new, col=""):
    """Exact, except the final confidence: it is a posterior probability whose last
    bits differ between NumPy/SciPy builds (up to ~9e-16 relative seen, about 4 ULP),
    while every decision column matches exactly. 1e-12 is the v1.0.1 tie tolerance."""
    if col == "confidence" and old != "" and new is not None:
        return math.isclose(float(old), float(new), rel_tol=1e-12, abs_tol=0.0)
    if new is None:
        return old == ""
    if isinstance(new, bool) or not isinstance(new, (int, float)):
        return old == str(new)
    return old != "" and float(old) == float(new)


def test_v101_rows_reproduce_exactly():
    tuned = _tuned()
    rows = _sample()
    assert len(rows) >= 40
    for r in rows:
        rec = run_trial(r["kind"], int(r["seed"]), int(r["n_onus"]), r["method"], tuned[r["method"]],
                        sim_eps=float(r["sim_eps"]), sim_q=float(r["sim_q"]))
        for col in DECISION_COLUMNS:
            assert _same(r[col], rec[col], col), (r["kind"], r["seed"], r["n_onus"], r["method"], col, r[col], rec[col])


def test_seed_100003_periodic_is_the_same_on_every_platform_under_v101():
    """The row that failed on Boss's machine under v1: under v1.0.1 it no longer depends on
    last-bit rounding (tests/test_tie_breaking.py adds noise to show it)."""
    row = next(r for r in _read(BASELINE_V101) if (r["kind"], r["seed"], r["n_onus"], r["method"], r["sim_eps"]) ==
               ("periodic", "100003", "16", "roguetrace", "0.05"))
    rec = run_trial("periodic", 100003, 16, "roguetrace", _tuned()["roguetrace"])
    assert all(_same(row[c], rec[c], c) for c in DECISION_COLUMNS)


def test_experiments_refuse_to_write_v101_baseline():
    with pytest.raises(SystemExit):
        experiments.main(["--out", str(BASELINE_V101), "--quick", "--processes", "1"])
    with pytest.raises(SystemExit):
        experiments.main(["--out", str(BASELINE_V101 / "sub"), "--quick", "--processes", "1"])
