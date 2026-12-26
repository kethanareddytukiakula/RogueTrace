"""Turn V1.2 study rows into metrics, paired tests and a Markdown report.

Definitions (the same for every method):

  correct        the true rogue is named; with no rogue present, no ONU is named
  false ID       a wrong ONU, or any ONU when there is no rogue, is named
  inconclusive   a rogue exists and no ONU is named
  right decision the case is *closed* with the right answer. Escalating a fibre
                 fault to a person counts as correct (nobody was accused) but
                 not as a right decision, so this is the stricter number.
  lead right     the final hint points at the true place, named or not (RogueTrace V1.1 and V1.2)
  disruption     healthy ONU-seconds without upstream service
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

import numpy as np

from .calibration import ece, reliability_bins
from .evaluation import mean_ci, wilson
from .sim.suite import CORE, MISMATCH
from .stats import holm, mcnemar, paired_bootstrap

Row = dict[str, Any]
V12 = "roguetrace_v12"
METHOD_NAMES = {
    "roguetrace_v12": "RogueTrace V1.2", "roguetrace_v1.1": "RogueTrace V1.1", "roguetrace_v1.0.1": "RogueTrace V1.0.1",
    "roguetrace_v1": "RogueTrace V1", "sequential": "Sequential isolation", "group_testing": "Group testing",
    "timeslot_correlation": "Timeslot correlation",
}
FIBRE_KINDS = ("drop_fault", "feeder_fault", "bursty_feeder")
TOP_EDGES = (0.0, 0.2, 0.5, 0.8, 0.95, 0.99, 1.0 + 1e-9)
_INT = {"seed", "n_onus", "rogue_onu", "fault_onu", "named_onu", "n_tests", "windows", "healthy_onus_affected"}
_TEXT = {"kind", "method", "mode", "verdict", "reason", "result", "location_hint", "config"}


def _cast(key: str, v: str) -> Any:
    if v == "":
        return None
    if key in _TEXT:
        return v
    if v in ("True", "False"):
        return v == "True"
    return int(v) if key in _INT or key.startswith("n_") else float(v)


def load_rows(path: Path) -> list[Row]:
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: _cast(k, v) for k, v in r.items()} for r in csv.DictReader(f)]


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")  # LF on Windows too


def scenario_group(kind: str) -> str:
    return "core" if kind in CORE else "mismatch" if kind in MISMATCH else "attack"


def _rate(rows: Sequence[Row], f: Callable[[Row], bool]) -> dict[str, Any]:
    k, n = sum(bool(f(r)) for r in rows), len(rows)
    lo, hi = wilson(k, n) if n else (float("nan"),) * 2
    return {"rate": k / n if n else None, "lo": lo, "hi": hi, "k": k, "n": n}


def _mean(rows: Sequence[Row], key: str) -> dict[str, float]:
    v = [float(r[key]) for r in rows]
    m, lo, hi = mean_ci(v)
    return {"mean": m, "lo": lo, "hi": hi, "median": float(np.median(v)), "p95": float(np.quantile(v, 0.95))}


def metrics(rows: Sequence[Row]) -> dict[str, Any]:
    rogue = [r for r in rows if r["rogue_onu"] is not None]
    clear = [r for r in rows if r["rogue_onu"] is None]
    named = [r for r in rows if r["verdict"] == "rogue"]
    beliefs = [r for r in rows if r["top_p"] is not None]
    hinted = [r for r in rows if r["lead_correct"] is not None]
    bins = reliability_bins([r["top_p"] for r in beliefs], [r["top_correct"] for r in beliefs], TOP_EDGES) if beliefs else []
    return {
        "n": len(rows),
        "correct": _rate(rows, lambda r: r["result"] == "correct"),
        "false_id": _rate(rows, lambda r: r["result"] == "false_id"),
        "inconclusive": _rate(rows, lambda r: r["result"] == "inconclusive"),
        "right_decision": _rate(rows, lambda r: r["decision_correct"] is True),
        "wrong_decision": _rate(rows, lambda r: r["decision_correct"] is False),
        "identified": _rate(rogue, lambda r: r["result"] == "correct"),
        "missed_as_no_rogue": _rate(rogue, lambda r: r["verdict"] == "no_rogue"),
        "wrong_onu": _rate(rogue, lambda r: r["result"] == "false_id"),
        "falsely_accused": _rate(clear, lambda r: r["result"] == "false_id"),
        "precision": _rate(named, lambda r: r["result"] == "correct"),
        "lead_right": _rate(hinted, lambda r: r["lead_correct"]) if hinted else None,
        "mismatch_flag": _rate(rows, lambda r: bool(r["mismatch_flag"])),
        **{k: _mean(rows, k) for k in ("n_tests", "time_s", "healthy_onu_s", "worst_test_onu_s", "healthy_onus_affected")},
        "brier": float(np.mean([r["brier"] for r in beliefs])) if beliefs else None,
        "ece": ece(bins) if beliefs else None,
        "reliability": bins,
    }


def _group(rows: Iterable[Row], key: Callable[[Row], Any]) -> dict[Any, list[Row]]:
    out: dict[Any, list[Row]] = {}
    for r in rows:
        out.setdefault(key(r), []).append(r)
    return out


def compare(rows: Sequence[Row], other: str, ours: str = V12) -> dict[str, Any]:
    """Paired comparison on exactly the same (scenario, seed, size) cells."""
    cell = lambda r: (r["kind"], r["seed"], r["n_onus"])
    a = {cell(r): r for r in rows if r["method"] == ours}
    b = {cell(r): r for r in rows if r["method"] == other}
    cells = sorted(a.keys() & b.keys())
    if len(cells) != len(a) or len(cells) != len(b):
        raise ValueError(f"{ours} and {other} did not run on the same scenarios")
    x, y = [a[c] for c in cells], [b[c] for c in cells]
    strata = [f"{c[0]}|{c[2]}" for c in cells]
    out: dict[str, Any] = {"other": other, "n": len(cells)}
    for name, f in (("correct", lambda r: r["result"] == "correct"), ("false_id", lambda r: r["result"] == "false_id"),
                    ("right_decision", lambda r: r["decision_correct"] is True)):
        i, j, p = mcnemar([f(r) for r in x], [f(r) for r in y])
        d, lo, hi = paired_bootstrap([f(r) for r in x], [f(r) for r in y], strata)
        out[name] = {"only_ours": i, "only_other": j, "p": p, "diff": d, "lo": lo, "hi": hi}
    for name in ("healthy_onu_s", "time_s", "n_tests"):
        d, lo, hi = paired_bootstrap([r[name] for r in x], [r[name] for r in y], strata)
        out[name] = {"diff": d, "lo": lo, "hi": hi}
    return out


def weaknesses(rows: Sequence[Row], measure: str = "correct") -> list[dict[str, Any]]:
    """Every (scenario, size) in which another method did significantly better than
    V1.2: right more often (``correct``) or accusing the wrong ONU less often
    (``false_id``). Exact McNemar, Holm over all cells."""
    found = []
    for (kind, n), g in _group(rows, lambda r: (r["kind"], r["n_onus"])).items():
        by = {m: metrics(rs) for m, rs in _group(g, lambda r: r["method"]).items()}
        for m in sorted(by.keys() - {V12}):
            found.append({"kind": kind, "n_onus": n, "other": m, "ours": by[V12][measure]["rate"], "theirs": by[m][measure]["rate"],
                          "p": compare(g, m)[measure]["p"]})
    for f, p in zip(found, holm([f["p"] for f in found])):
        f["p_holm"] = p
    worse = (lambda f: f["theirs"] > f["ours"]) if measure == "correct" else (lambda f: f["theirs"] < f["ours"])
    return [f for f in found if worse(f) and f["p_holm"] <= 0.05]


def build_summary(parts: dict[str, list[Row]]) -> dict[str, Any]:
    out: dict[str, Any] = {"data": "simulated", "parts": {}}
    for part, rows in parts.items():
        by: dict[str, Any] = {}
        for r in rows:
            r["group"] = scenario_group(r["kind"])
        for (g, n, m), rs in _group(rows, lambda r: (r["group"], r["n_onus"], r["method"])).items():
            by.setdefault(g, {}).setdefault(str(n), {})[m] = metrics(rs)
        kinds: dict[str, Any] = {}
        for (k, n, m), rs in _group(rows, lambda r: (r["kind"], r["n_onus"], r["method"])).items():
            kinds.setdefault(k, {}).setdefault(str(n), {})[m] = metrics(rs)
        paired = [{"group": g, "n_onus": n, **compare(rs, m)}
                  for (g, n), rs in _group(rows, lambda r: (r["group"], r["n_onus"])).items() for m in sorted({r["method"] for r in rs} - {V12})]
        tests = [(c, k) for c in paired for k in ("correct", "false_id", "right_decision")]
        for (c, k), p in zip(tests, holm([c[k]["p"] for c, k in tests])):
            c[k]["p_holm"] = p
        out["parts"][part] = {
            "trials": len(rows), "seeds": sorted({r["seed"] for r in rows})[:: max(1, len({r["seed"] for r in rows}) - 1)],
            "seeds_per_cell": len({r["seed"] for r in rows}), "groups": by, "kinds": kinds, "paired": paired, "weaknesses": weaknesses(rows),
            "false_id_weaknesses": weaknesses(rows, "false_id"),
            "reasons": {m: dict(sorted(_counts(rs).items(), key=lambda t: -t[1])) for m, rs in _group(rows, lambda r: r["method"]).items()},
        }
    return out


def _counts(rows: Sequence[Row]) -> dict[str, int]:
    return {k: len(v) for k, v in _group(rows, lambda r: r["reason"]).items()}


# ---- Markdown ------------------------------------------------------------------
def _pc(d: dict | None, ci: bool = True) -> str:
    if d is None or d["rate"] is None:
        return "-"
    return f"{100 * d['rate']:.1f}" + (f" ({100 * d['lo']:.0f}-{100 * d['hi']:.0f})" if ci else "")


def _num(v: float | None, digits: int = 3) -> str:
    return "-" if v is None else f"{v:.{digits}f}"


def _p(v: float) -> str:
    return "<0.001" if v < 0.001 else f"{v:.3f}"


def _diff(d: dict, scale: float = 1.0, digits: int = 1) -> str:
    return f"{scale * d['diff']:+.{digits}f} ({scale * d['lo']:+.{digits}f} to {scale * d['hi']:+.{digits}f})"


GROUP_TITLES = {"core": "Core scenarios (the V1.2 model has a hypothesis for each mechanism)",
                "mismatch": "Model-mismatch scenarios (each breaks a V1.2 assumption on purpose)",
                "attack": "Probe-aware attackers (adversarial stress test, separate from the main result)"}
PART_TITLES = {"main": "Main study", "large": "128 ONUs", "shared": "Same hard limits for every method"}


def render_report(s: dict[str, Any]) -> str:
    md = ["# RogueTrace V1.2: final evaluation", "",
          "**Simulated data only.** Generated by `python tools/v12_evaluate.py report` from the `trials-*.csv` files next to it.", "",
          "Rates in %, 95% Wilson intervals in brackets. Every method ran on the same scenarios with the same random draws, "
          "alarm stage, safety filter and budgets. Definitions:", "", "```", (__doc__ or "").split("method):\n\n")[1].rstrip(), "```", ""]
    for part, d in s["parts"].items():
        md += [f"# {PART_TITLES.get(part, part)}", "", f"{d['trials']:,} trials; {d['seeds_per_cell']} seeds per cell ({d['seeds'][0]} to {d['seeds'][-1]}).", ""]
        for g, sizes in d["groups"].items():
            md += [f"## {GROUP_TITLES[g]}", ""]
            for n, ms in sizes.items():
                md += [f"### {n} ONUs", "",
                       "| Method | Correct | False ID | Inconclusive | Right decision | Precision when naming | Lead right | Tests | Time s | Healthy ONU-s | p95 ONU-s | Worst test ONU-s | ONUs hit | Brier | ECE |",
                       "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
                for m in METHOD_NAMES:
                    if m in ms:
                        x = ms[m]
                        md.append(f"| {METHOD_NAMES[m]} | {_pc(x['correct'])} | {_pc(x['false_id'])} | {_pc(x['inconclusive'], False)} | {_pc(x['right_decision'])} | "
                                  f"{_pc(x['precision'], False)} | {_pc(x['lead_right'], False)} | {x['n_tests']['mean']:.1f} | {x['time_s']['mean']:.0f} | "
                                  f"{x['healthy_onu_s']['mean']:.0f} | {x['healthy_onu_s']['p95']:.0f} | {x['worst_test_onu_s']['mean']:.0f} | "
                                  f"{x['healthy_onus_affected']['mean']:.1f} | {_num(x['brier'])} | {_num(x['ece'])} |")
                md.append("")
        md += ["## V1.2 against each method, paired", "",
               "Difference = V1.2 minus the other method, with a 95% bootstrap interval. p: exact McNemar, Holm-adjusted over all tests in this part. "
               "For false IDs and for disruption, time and tests a negative difference favours V1.2.", "",
               "| Group | ONUs | Against | Correct, points | p | False ID, points | p | Right decision, points | p | Healthy ONU-s | Time s | Tests |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for c in d["paired"]:
            md.append(f"| {c['group']} | {c['n_onus']} | {METHOD_NAMES[c['other']]} | {_diff(c['correct'], 100)} | {_p(c['correct']['p_holm'])} | "
                      f"{_diff(c['false_id'], 100)} | {_p(c['false_id']['p_holm'])} | {_diff(c['right_decision'], 100)} | {_p(c['right_decision']['p_holm'])} | "
                      f"{_diff(c['healthy_onu_s'], digits=0)} | {_diff(c['time_s'], digits=0)} | {_diff(c['n_tests'])} |")
        md += ["", "## By scenario: correct % / false ID %", ""]
        for n in sorted({n for k in d["kinds"].values() for n in k}, key=int):
            ms = [m for m in METHOD_NAMES if any(m in k.get(n, {}) for k in d["kinds"].values())]
            md += [f"### {n} ONUs", "", "| Scenario | " + " | ".join(METHOD_NAMES[m] for m in ms) + " |", "|---|" + "---|" * len(ms)]
            for k, sizes in d["kinds"].items():
                if n in sizes:
                    md.append(f"| {k} | " + " | ".join(f"{100 * sizes[n][m]['correct']['rate']:.0f} / {100 * sizes[n][m]['false_id']['rate']:.0f}" for m in ms) + " |")
            md.append("")
        md += ["## V1.2 by scenario", "", "| Scenario | ONUs | Correct | Right decision | Lead right | False ID | Tests | Time s | Healthy ONU-s | Mismatch flag |", "|---|---|---|---|---|---|---|---|---|---|"]
        for k, sizes in d["kinds"].items():
            for n, ms in sizes.items():
                x = ms[V12]
                md.append(f"| {k} | {n} | {_pc(x['correct'])} | {_pc(x['right_decision'], False)} | {_pc(x['lead_right'], False)} | {_pc(x['false_id'], False)} | "
                          f"{x['n_tests']['mean']:.1f} | {x['time_s']['mean']:.0f} | {x['healthy_onu_s']['mean']:.0f} | {_pc(x['mismatch_flag'], False)} |")
        for key, title, col in (("weaknesses", "Where another method was right significantly more often than V1.2", "correct"),
                                ("false_id_weaknesses", "Where another method accused a wrong ONU significantly less often than V1.2", "false ID")):
            md += ["", f"## {title}", ""]
            if d[key]:
                md += [f"| Scenario | ONUs | Method | V1.2 {col} | Its {col} | p (Holm) |", "|---|---|---|---|---|---|"]
                md += [f"| {w['kind']} | {w['n_onus']} | {METHOD_NAMES[w['other']]} | {100 * w['ours']:.0f} | {100 * w['theirs']:.0f} | {_p(w['p_holm'])} |" for w in d[key]]
            else:
                md.append("None at this sample size.")
        md += ["", "## Calibration of V1.2: probability of the leading explanation at the end", "", "| Group | ONUs | Stated | Trials | Mean stated | Observed |", "|---|---|---|---|---|---|"]
        for g, sizes in d["groups"].items():
            for n, ms in sizes.items():
                md += [f"| {g} | {n} | {b['bin']} | {b['n']} | {b['mean_stated']:.3f} | {b['observed']:.3f} |" for b in ms[V12]["reliability"] if b["n"]]
        md += ["", "## Why investigations ended (all scenarios)", "", "| Method | Reasons |", "|---|---|"]
        md += [f"| {METHOD_NAMES[m]} | " + ", ".join(f"{k} {v}" for k, v in d["reasons"][m].items()) + " |" for m in METHOD_NAMES if m in d["reasons"]]
        md.append("")
    return "\n".join(md) + "\n"
