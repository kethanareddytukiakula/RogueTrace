"""Sensitivity of RogueTrace v1.1 to its class prior (a Stage 3 GUESS).

    PYTHONPATH=. python tools/stage3_prior_sensitivity.py results/runs/v1.1 [out.md]

Re-runs RogueTrace v1.1 at 16 ONUs on the same reporting seeds and tuned
settings as the given run, with the fibre-fault prior mass halved and doubled
(the rogue classes absorb the difference, keeping their ratios), and reports
the metrics by fault category next to the default prior.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

from roguetrace.beliefs import ClassPrior
from roguetrace.evaluation import CATEGORIES, KINDS, MethodConfigs, run_trials, summarise
from roguetrace.experiments import roguetrace_grid


def scaled(fibre_each: float) -> ClassPrior:
    base = ClassPrior()
    rogue = base.rogue_tied + base.rogue_obey + base.rogue_disobey
    left = 1.0 - base.none - 2 * fibre_each
    f = left / rogue
    return ClassPrior(none=base.none, feeder=fibre_each, drop=fibre_each, rogue_tied=base.rogue_tied * f,
                      rogue_obey=base.rogue_obey * f, rogue_disobey=base.rogue_disobey * f)


def main(run_dir: str, out_path: str | None = None) -> None:
    meta = json.loads((Path(run_dir) / "summary.json").read_text())["meta"]
    assert meta["model"] == "v1.1"
    best = meta["tuning"]["roguetrace"]["best"]
    seeds = range(meta["reporting_seeds"][0], meta["reporting_seeds"][1] + 1)
    tuned: MethodConfigs = roguetrace_grid("v1.1")[best]
    priors = {"fibre 0.05 + 0.05": scaled(0.05), "default (fibre 0.10 + 0.10)": ClassPrior(), "fibre 0.20 + 0.20": scaled(0.20)}
    cells = [(k, s, 16, "roguetrace") for k in KINDS for s in seeds]
    md = [f"# RogueTrace v1.1: class-prior sensitivity (16 ONUs, seeds {seeds[0]}..{seeds[-1]}, tuned {best})\n",
          "| Prior | Category | Trials | Accuracy % | False ID % | Inconclusive % | Tests | Healthy ONU-s |",
          "|---|---|---|---|---|---|---|---|"]
    for name, prior in priors.items():
        cfg = replace(tuned, roguetrace=replace(tuned.roguetrace, class_masses=prior))
        recs = run_trials(cells, cfg, processes=4)
        for c in list(CATEGORIES) + ["all"]:
            g = recs if c == "all" else [r for r in recs if r["category"] == c]
            s = summarise(g)
            md.append(f"| {name} | {c} | {s['trials']} | {100 * s['correct_rate']:.1f} | {100 * s['false_id_rate']:.1f} | "
                      f"{100 * s['inconclusive_rate']:.1f} | {s['n_tests']:.1f} | {s['healthy_disrupted_onu_s']:.1f} |")
        print(name, "done", flush=True)
    text = "\n".join(md) + "\n"
    print(text)
    if out_path:
        Path(out_path).write_text(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
