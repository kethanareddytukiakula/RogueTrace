"""V1.2 final evaluation on the validation seeds (300000..300999).

    python tools/v12_evaluate.py run  [--part main|large|shared] [--seeds N] [--processes P]
    python tools/v12_evaluate.py report

Parts (each writes results/v1.2/trials-<part>.csv, seed by seed, and resumes
where it stopped if it is interrupted):

  main    every scenario of the suite, 16 / 32 / 64 ONUs, all seven methods
  large   the core scenarios at 128 ONUs, without V1 and V1.1 (V1.1 is slow there)
  shared  the core scenarios at 16 / 64 ONUs with V1.2's hard limits imposed on
          every method, not only on V1.2

``report`` turns the rows into summary.json and REPORT.md. No setting is
chosen here: the configuration was fixed on development seeds before the first
validation seed was run.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roguetrace.environment import Budget, SafetyFilter  # noqa: E402
from roguetrace.sim.suite import CORE, SUITE  # noqa: E402
from roguetrace.study import BASELINES, STUDY_METHODS, V12, VALIDATION_SEEDS, StudyConfig, run_cell  # noqa: E402
from roguetrace.study_report import build_summary, load_rows, render_report, write_text  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "results" / "v1.2"
SHARED = StudyConfig(budget=Budget(disruption_per_onu_s=10.0), safety=SafetyFilter(max_ungranted_fraction=0.25))
PARTS = {
    # name: (scenarios, sizes, methods, seeds, offset into the validation range, configuration)
    "main": (SUITE, (16, 32, 64), STUDY_METHODS, 100, 0, StudyConfig()),
    "large": (tuple(CORE), (128,), (V12, "roguetrace_v1.0.1", *BASELINES), 40, 0, StudyConfig()),
    "shared": (tuple(CORE), (16, 64), STUDY_METHODS, 50, 500, SHARED),
}


def run_part(part: str, seeds: int | None, processes: int, out: Path = OUT) -> Path:
    kinds, sizes, methods, default, offset, cfg = PARTS[part]
    path = out / f"trials-{part}.csv"
    out.mkdir(parents=True, exist_ok=True)
    done = {(r["kind"], int(r["seed"]), int(r["n_onus"]), r["method"]) for r in csv.DictReader(open(path, newline="", encoding="utf-8"))} if path.exists() else set()
    # Attack scenarios are stored under their scenario kind (probe_aware_*).
    key = lambda c: (c[0].replace("attack_", "probe_aware_"), c[1], c[2], c[3])
    t = time.time()
    with ProcessPoolExecutor(processes) as pool, open(path, "a", newline="", encoding="utf-8") as f:
        writer = None
        for i in range(seeds or default):
            seed = VALIDATION_SEEDS[offset + i]
            cells = [c for n in sizes for k in kinds for m in methods if key(c := (k, seed, n, m)) not in done]
            for rec in pool.map(partial(run_cell, cfg=cfg), cells, chunksize=4):
                if writer is None:
                    writer = csv.DictWriter(f, list(rec), lineterminator="\n")
                    if not done:
                        writer.writeheader()
                writer.writerow(rec)
            f.flush()
            print(f"{part}: seed {i + 1}/{seeds or default}, {time.time() - t:.0f} s", flush=True)
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("run", "report"))
    p.add_argument("--part", choices=tuple(PARTS), default="main")
    p.add_argument("--seeds", type=int)
    p.add_argument("--processes", type=int, default=os.cpu_count() or 1)
    a = p.parse_args()
    if a.command == "run":
        run_part(a.part, a.seeds, a.processes)
        return
    parts = {k: load_rows(OUT / f"trials-{k}.csv") for k in PARTS if (OUT / f"trials-{k}.csv").exists()}
    summary = build_summary(parts)
    import json
    write_text(OUT / "summary.json", json.dumps(summary, indent=1) + "\n")
    write_text(OUT / "REPORT.md", render_report(summary))
    print(render_report(summary))


if __name__ == "__main__":
    main()
