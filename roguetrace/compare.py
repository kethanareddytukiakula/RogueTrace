"""Paired comparison of two experiment runs (same seeds, same trials).

    python -m roguetrace.compare results/v1.0 results/v1.0.1 --out results/v1.0.1/COMPARISON.md

Both runs must contain the same (kind, seed, n_onus, method, sim_eps, sim_q)
rows, as ``python -m roguetrace.experiments`` writes them for any model.
Rows are paired by that key, so differences are measured on identical
scenarios and noise, not on separate samples. Reported per method of
interest (default: roguetrace) and for the main study (sim_eps = model eps)
and the model-mismatch study separately.

Nothing here tunes or filters: every paired row counts.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd

KEY = ["kind", "seed", "n_onus", "method", "sim_eps", "sim_q"]
RESULTS = ("correct", "false_id", "inconclusive")
MEANS = ("n_tests", "time_to_decision_s", "healthy_disrupted_onu_s", "disrupted_onu_s")


def load(folder: Path) -> pd.DataFrame:
    df = pd.read_csv(Path(folder) / "trials.csv", dtype={"named_onu": "string"}, keep_default_na=False)
    return add_category(df)


def add_category(df: pd.DataFrame) -> pd.DataFrame:
    """Add the hidden fault category (and fibre-fault ONU) for runs made before
    V1.1 Stage 3 recorded them. Rebuilt from the scenario generator (same kind and
    seed give the same scenario); scoring only, never seen by any method."""
    if "category" in df.columns and "fault_onu" in df.columns:
        return df
    from .evaluation import fault_category
    from .sim import generate_scenario

    cache: dict[tuple, tuple[str, str]] = {}

    def lookup(kind: str, seed: int, n: int) -> tuple[str, str]:
        k = (kind, seed, n)
        if k not in cache:
            sc = generate_scenario(kind, seed, n_onus=n)
            onu = sc.faults[0].onu if sc.faults else None
            cache[k] = (fault_category(sc), "" if onu is None else str(onu))
        return cache[k]

    pairs = [lookup(k, int(s), int(n)) for k, s, n in zip(df.kind, df.seed, df.n_onus)]
    df = df.copy()
    df["category"] = [c for c, _ in pairs]
    df["fault_onu"] = [o for _, o in pairs]
    return df


def pair(a: pd.DataFrame, b: pd.DataFrame, method: str) -> pd.DataFrame:
    a, b = a[a.method == method], b[b.method == method]
    if len(a) != len(b):
        raise ValueError(f"runs have {len(a)} and {len(b)} {method} rows; they must cover the same trials")
    m = a.merge(b, on=KEY, suffixes=("_a", "_b"), validate="one_to_one")
    if len(m) != len(a):
        raise ValueError("runs do not cover the same trials")
    return m


def _paired_ci(d: pd.Series) -> tuple[float, float, float]:
    """Mean of paired differences with a normal 95% interval."""
    n = len(d)
    mu = float(d.mean())
    se = float(d.std(ddof=1)) / math.sqrt(n) if n > 1 else 0.0
    return mu, mu - 1.96 * se, mu + 1.96 * se


def _changed(m: pd.DataFrame) -> pd.Series:
    cols = ["verdict", "named_onu", "reason", "result", "n_tests", "time_to_decision_s", "disrupted_onu_s",
            "healthy_disrupted_onu_s", "confidence"]
    return pd.concat([m[f"{c}_a"].astype(str) != m[f"{c}_b"].astype(str) for c in cols], axis=1).any(axis=1)


def _fmt(x: float, nd: int = 1) -> str:
    return f"{x:+.{nd}f}" if x else f"{0:.{nd}f}"


def section(m: pd.DataFrame, label_a: str, label_b: str, by: str) -> list[str]:
    out = []
    ch = _changed(m)
    out.append(f"{int(ch.sum())} of {len(m)} paired rows differ in at least one decision column.\n")
    hdr = (f"| {by} | trials | rows changed | correct {label_a} → {label_b} | false ID {label_a} → {label_b} | "
           f"inconclusive {label_a} → {label_b} | Δ tests (95% CI) | Δ healthy ONU-s (95% CI) |")
    out += [hdr, "|" + "---|" * 8]
    col = by if by in m.columns else f"{by}_a"
    groups = [(str(k), g) for k, g in m.groupby(col, sort=True)] + [("all", m)]
    for name, g in groups:
        n = len(g)
        cells = [name, str(n), str(int(_changed(g).sum()))]
        for r in RESULTS:
            pa, pb = (g.result_a == r).mean(), (g.result_b == r).mean()
            cells.append(f"{pa:.1%} → {pb:.1%}")
        for col in ("n_tests", "healthy_disrupted_onu_s"):
            mu, lo, hi = _paired_ci(g[f"{col}_b"].astype(float) - g[f"{col}_a"].astype(float))
            cells.append(f"{_fmt(mu, 2)} ({lo:+.2f}, {hi:+.2f})")
        out.append("| " + " | ".join(cells) + " |")
    out.append("")
    fib = m[m.category_a.isin(["drop_fault", "feeder_fault"])] if by == "category" else m.iloc[:0]
    if len(fib):
        out.append("Fibre faults: share of trials where an ONU was blamed (misattribution), and for drop faults "
                   "the share that named the ONU on the faulty drop:\n")
        out += [f"| fault | trials | ONU blamed {label_a} → {label_b} | named the drop's own ONU {label_a} → {label_b} |",
                "|---|---|---|---|"]
        for cat, g in fib.groupby("category_a"):
            blamed = [(g[f"verdict_{x}"] == "rogue").mean() for x in "ab"]
            own = [((g[f"named_onu_{x}"].astype(str) == g.fault_onu_a.astype(str)) & (g.fault_onu_a.astype(str) != "")).mean()
                   for x in "ab"]
            own_s = f"{own[0]:.1%} → {own[1]:.1%}" if cat == "drop_fault" else "-"
            out.append(f"| {cat} | {len(g)} | {blamed[0]:.1%} → {blamed[1]:.1%} | {own_s} |")
        out.append("")
    # Outcome transitions.
    t = pd.crosstab(m.result_a, m.result_b)
    out.append(f"Result transitions (rows: {label_a}, columns: {label_b}):\n")
    cols = [c for c in RESULTS if c in t.columns]
    out += ["| | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for r in RESULTS:
        if r in t.index:
            out.append(f"| {r} | " + " | ".join(str(int(t.loc[r].get(c, 0))) for c in cols) + " |")
    out.append("")
    # Stopping reasons.
    ra, rb = m.reason_a.value_counts(), m.reason_b.value_counts()
    reasons = sorted(set(ra.index) | set(rb.index))
    out += [f"| stopping reason | {label_a} | {label_b} |", "|---|---|---|"]
    out += [f"| {r} | {int(ra.get(r, 0))} | {int(rb.get(r, 0))} |" for r in reasons]
    out.append("")
    return out


def compare(a_dir: Path, b_dir: Path, label_a: str, label_b: str, method: str = "roguetrace", eps: float = 0.05,
            by: str = "kind") -> str:
    a, b = load(a_dir), load(b_dir)
    m = pair(a, b, method)
    main = m[m.sim_eps.astype(float) == eps]
    mis = m[m.sim_eps.astype(float) != eps]
    md = [f"# {method}: {label_a} vs {label_b} (paired)\n",
          f"Generated by `python -m roguetrace.compare {a_dir.as_posix()} {b_dir.as_posix()}`. Each row of `{a_dir.as_posix()}/trials.csv` "
          f"is paired with the row of `{b_dir.as_posix()}/trials.csv` that has the same scenario, seed and noise. "
          "Δ = second minus first; intervals are normal 95% intervals of the paired mean difference.\n"]
    for n_onus, g in main.groupby("n_onus", sort=True):
        md.append(f"## Main study, {n_onus} ONUs\n")
        md += section(g, label_a, label_b, by)
    if len(mis):
        md.append("## Model-mismatch study (simulator eps/q differ from the model), 16 ONUs\n")
        md += section(mis, label_a, label_b, by)
    others = sorted(set(a.method) - {method})
    if others:
        same = all(not _changed(pair(a, b, o)).any() for o in others)
        md.append(f"Other methods ({', '.join(others)}): "
                  + ("every row is identical in both runs." if same else "**some rows differ** (see trials.csv).") + "\n")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p.add_argument("--labels", nargs=2, default=None)
    p.add_argument("--method", default="roguetrace")
    p.add_argument("--by", default="kind", help="kind or category")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    la, lb = args.labels or (args.a.name, args.b.name)
    text = compare(args.a, args.b, la, lb, args.method, by=args.by)
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
