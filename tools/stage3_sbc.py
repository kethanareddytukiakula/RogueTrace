"""Simulation-based calibration of the V1.1 (Stage 3) belief engine, with every
Stage 3 test type (disable, pause grants, silent window, observe).

    PYTHONPATH=. python tools/stage3_sbc.py [out.json]   # from the repository root

Data are drawn from the engine's own prior and likelihood (drop, feeder,
grant-tied and grant-independent hypotheses), so for a correct Bayesian
engine the observed coverage of credible sets equals their mean mass.
Fixed seeds; disjoint from the V1 SBC seeds.
"""
import json
import sys

from roguetrace.calibration import SBCConfig, run_sbc
from roguetrace.investigation import RogueTraceConfig, make_belief

RUNS = {
    "v1.1 random tests (disable/pause/silent/observe), N=4": SBCConfig(
        n_onus=4, draws=2000, mode="random", seed=20261222, actions=("disable", "pause", "silent", "observe")),
    "v1.1 greedy planner incl. pause/silent + tau stop, N=8": SBCConfig(
        n_onus=8, draws=500, mode="planner", max_tests=20, seed=20261223),
}

if __name__ == "__main__":
    cfg = RogueTraceConfig(model="v1.1")
    out = {name: run_sbc(lambda c=c: make_belief(c.n_onus, cfg), c) for name, c in RUNS.items()}
    for name, r in out.items():
        print(name)
        for lv, c in r["coverage"].items():
            print(f"  {lv} credible set: observed {c['observed']:.4f} predicted {c['expected']:.4f} z {c['z']:+.2f}")
        c = r["top_suspect"]
        print(f"  top suspect is truth: observed {c['observed']:.4f} predicted {c['expected']:.4f} z {c['z']:+.2f}")
    if len(sys.argv) > 1:
        json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
