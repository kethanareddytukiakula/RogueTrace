"""V1.2 development runs: cost-weight sweep, safety-limit sweep, ablations, prior
sensitivity, the mismatch threshold and a comparison of test types. Development seeds only (200000..200999).

    python tools/v12_dev.py lambda|limits|ablation|prior|mismatch|actions [--seeds 40]

Writes results/v1.2/dev/<name>.csv (one row per trial) and <name>.md.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roguetrace.adaptive import AdaptiveConfig, AdaptivePlannerConfig, MismatchConfig, SafetyLimits, SpacePrior  # noqa: E402
from roguetrace.sim.suite import CORE, MISMATCH  # noqa: E402
from roguetrace.study import DEV_SEEDS, V12, StudyConfig, run_study  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "results" / "v1.2" / "dev"
BASE = AdaptiveConfig()


def planner(**kw) -> StudyConfig:
    return StudyConfig(adaptive=replace(BASE, planner=replace(BASE.planner, **kw)))


def experiments(name: str) -> tuple[dict[str, StudyConfig], tuple[str, ...], tuple[int, ...], int]:
    """(configurations, scenarios, sizes, first seed offset). Offsets keep the experiments' seeds apart."""
    core = tuple(CORE)
    if name == "lambda":
        return {f"lambda={v:g}": planner(lam=v) for v in (0.0, 0.25, 0.5, 1.0, 2.0, 4.0)}, core, (16, 64), 300
    if name == "limits":
        lim = {
            "default": SafetyLimits(),
            "no own limits": SafetyLimits(max_group_fraction=0.5, max_group_size=10**6, max_test_disruption_onu_s=1e9,
                                          disruption_budget_per_onu_s=20.0, avoidable_share=1e9),
            "single ONU only": SafetyLimits(max_group_size=1, prohibited=frozenset({"silent_window"})),
            "half budget": SafetyLimits(disruption_budget_per_onu_s=5.0),
            "no silent windows": SafetyLimits(prohibited=frozenset({"silent_window"})),
        }
        return {k: planner(limits=v) for k, v in lim.items()}, core, (16, 64), 400
    if name == "ablation":
        off = MismatchConfig(enabled=False)
        return {
            "full V1.2": StudyConfig(),
            "no burst model": StudyConfig(adaptive=replace(BASE, use_bursts=False)),
            "no victim location": StudyConfig(adaptive=replace(BASE, use_location=False)),
            "no slot moves": planner(slot_moves=False),
            "no mismatch check": StudyConfig(adaptive=replace(BASE, mismatch=off)),
        }, core + tuple(MISMATCH), (16, 32), 500
    if name == "prior":
        return {
            "default": StudyConfig(),
            "fibre x2": StudyConfig(adaptive=replace(BASE, prior=SpacePrior(feeder=0.2, drop=0.2, tied=0.22, oos=0.22, stuck=0.11))),
            "ignores x3": StudyConfig(adaptive=replace(BASE, prior=SpacePrior(compliance=((1.0, 0.5), (0.5, 0.2), (0.0, 0.3))))),
            "bursty 20%": StudyConfig(adaptive=replace(BASE, prior=SpacePrior(independent=0.7, bursty=0.2))),
        }, core, (16,), 600
    if name == "mismatch":
        never = MismatchConfig(threshold=-1e9)  # record Z, never act on it
        return {"observe only": StudyConfig(adaptive=replace(BASE, mismatch=never))}, core + tuple(MISMATCH), (16, 64), 700
    if name == "actions":
        # Which active test helps with which fault? Watching is always allowed. Where
        # disable is prohibited no ONU can be confirmed, so read "right location lead".
        kinds = {"disable_group", "pause_grants", "silent_window"}
        only = lambda keep, slots: planner(limits=SafetyLimits(prohibited=frozenset(kinds - keep)), slot_moves=slots)
        return {
            "watch only": only(set(), False), "watch + slot moves": only(set(), True), "watch + silent window": only({"silent_window"}, False),
            "watch + pause": only({"pause_grants"}, False), "watch + disable": only({"disable_group"}, False), "all tests": StudyConfig(),
        }, ("continuous", "random_intermittent", "bursty", "grant_tied", "non_obedient", "drop_fault", "feeder_fault"), (16, 64), 800
    raise SystemExit(f"unknown experiment {name!r}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", choices=("lambda", "limits", "ablation", "prior", "mismatch", "actions"))
    p.add_argument("--seeds", type=int, default=40)
    p.add_argument("--processes", type=int, default=None)
    a = p.parse_args()
    cfgs, kinds, sizes, offset = experiments(a.name)
    seeds = DEV_SEEDS[offset: offset + a.seeds]
    t = time.time()
    recs = run_study([(k, s, n, V12) for n in sizes for k in kinds for s in seeds], cfgs, a.processes)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{a.name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(recs[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(recs)
    md = [f"# V1.2 development run: {a.name}", "",
          f"`python tools/v12_dev.py {a.name} --seeds {a.seeds}`; seeds {seeds[0]}..{seeds[-1]}; {len(recs)} simulated trials. "
          f"Scenarios: {', '.join(kinds)}.", ""]
    mean = lambda rows, f: float(np.mean([f(r) for r in rows]))
    for n in sizes:
        md += [f"## {n} ONUs", "", "| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |",
               "|---|---|---|---|---|---|---|---|---|---|"]
        for c in cfgs:
            g = [r for r in recs if r["config"] == c and r["n_onus"] == n]
            pct = lambda f: f"{100 * mean(g, f):.1f}"
            md.append(f"| {c} | {pct(lambda r: r['result'] == 'correct')} | {pct(lambda r: r['result'] == 'false_id')} | {pct(lambda r: r['result'] == 'inconclusive')} | "
                      f"{pct(lambda r: bool(r['lead_correct']))} | {mean(g, lambda r: r['n_tests']):.1f} | {mean(g, lambda r: r['time_s']):.0f} | "
                      f"{mean(g, lambda r: r['healthy_onu_s']):.1f} | {mean(g, lambda r: r['worst_test_onu_s']):.1f} | {pct(lambda r: bool(r['mismatch_flag']))} |")
        md += ["", f"Correct % by scenario, {n} ONUs:", "", "| Scenario | " + " | ".join(cfgs) + " |", "|---|" + "---|" * len(cfgs)]
        for k in kinds:
            md.append(f"| {k} | " + " | ".join(
                f"{100 * mean([r for r in recs if r['config'] == c and r['n_onus'] == n and r['kind'] == k], lambda r: r['result'] == 'correct'):.0f}" for c in cfgs) + " |")
        md += ["", f"Right location lead % by scenario, {n} ONUs:", "", "| Scenario | " + " | ".join(cfgs) + " |", "|---|" + "---|" * len(cfgs)]
        for k in kinds:
            md.append(f"| {k} | " + " | ".join(
                f"{100 * mean([r for r in recs if r['config'] == c and r['n_onus'] == n and r['kind'] == k], lambda r: bool(r['lead_correct'])):.0f}" for c in cfgs) + " |")
        md.append("")
    (OUT / f"{a.name}.md").write_text("\n".join(md), encoding="utf-8", newline="\n")
    print("\n".join(md), f"\n{time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
