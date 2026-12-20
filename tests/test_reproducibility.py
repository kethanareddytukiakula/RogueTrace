"""V1.1 Stage 1: the frozen V1.0 results stay byte-identical and reproducible."""

import csv
import hashlib
import json
import math
from pathlib import Path

import pytest

from roguetrace.evaluation import run_trial
from roguetrace.experiments import FROZEN_RESULTS, baseline_grid, roguetrace_grid

FROZEN_SHA256 = {
    "REPORT.md": "6c9fa06ea68d9b3f2c6d8ca542fadd0e90c87875321ec1ee58a0ef56499cc0af",
    "summary.json": "b4493d6032de334b78d1d2667c498369fdbfd33074de01800d1af18c7ef5ff8c",
    "trials.csv": "859bf3efc9c31e04676e3fd7bde7fa4341e8ea17b0e305cabf10d0410794b3a7",
}
V1_COLUMNS = (
    "kind,seed,n_onus,method,sim_eps,sim_q,rogue_onu,rogue_mode,rogue_duty,alarm,detection_time_s,verdict,"
    "named_onu,reason,result,n_tests,time_to_decision_s,disrupted_onu_s,healthy_disrupted_onu_s,confidence"
).split(",")


@pytest.mark.parametrize("name", sorted(FROZEN_SHA256))
def test_frozen_files_unchanged(name):
    data = (FROZEN_RESULTS / name).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != FROZEN_SHA256[name]:
        lf = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
        hint = (
            " The file differs only by CRLF line endings: Git converted it on checkout. "
            "Re-check it out with .gitattributes in place (see results/v1.0/README.md)."
            if lf == FROZEN_SHA256[name] else ""
        )
        pytest.fail(f"{name}: SHA-256 {digest} != frozen {FROZEN_SHA256[name]}.{hint}")


def _tuned():
    meta = json.loads((FROZEN_RESULTS / "summary.json").read_text())["meta"]
    rt, bl = roguetrace_grid("v1"), baseline_grid()
    return {m: (rt if m == "roguetrace" else bl)[t["best"]] for m, t in meta["tuning"].items()}


def _rows():
    with open(FROZEN_RESULTS / "trials.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    # A fixed, cheap sample: every method and kind at 16 ONUs, two methods at 32 ONUs, two mismatch rows.
    picked, seen = [], set()
    for r in rows:
        key = (r["method"], r["kind"], r["n_onus"], r["sim_eps"])
        want = (r["n_onus"] == "16" and r["sim_eps"] == "0.05") or (
            r["n_onus"] == "32" and r["method"] in ("roguetrace", "group_testing")) or r["sim_eps"] == "0.1"
        if want and key not in seen and int(r["seed"]) in (100003, 100004):
            seen.add(key)
            picked.append(r)
    return picked


def _same(old: str, new) -> bool:
    """Compare a CSV cell with a freshly computed value, exactly (floats round-trip through str)."""
    if new is None:
        return old == ""
    if isinstance(new, bool) or not isinstance(new, (int, float)):
        return old == str(new)
    return old != "" and float(old) == float(new)


def test_v1_rows_reproduce_exactly():
    tuned = _tuned()
    rows = _rows()
    assert len(rows) >= 40
    for r in rows:
        rec = run_trial(r["kind"], int(r["seed"]), int(r["n_onus"]), r["method"], tuned[r["method"]],
                        sim_eps=float(r["sim_eps"]), sim_q=float(r["sim_q"]))
        for col in V1_COLUMNS:
            assert _same(r[col], rec[col]), (r["kind"], r["seed"], r["n_onus"], r["method"], col, r[col], rec[col])
