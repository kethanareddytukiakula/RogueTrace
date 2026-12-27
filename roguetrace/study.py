"""Trial runner for the V1.2 study: every method on identical suite scenarios.

Kept apart from :mod:`roguetrace.evaluation`, whose functions reproduce the
frozen V1 results. A trial is (scenario name, seed, N, method). All methods
get the same scenario, the same per-window random draws, the same alarm stage
before the investigation, and the same shared safety filter and budgets.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from .adaptive import AdaptiveConfig, run_adaptive
from .baselines import BaselineConfig
from .detection import DetectorConfig, run_detector
from .environment import Budget, SafetyFilter, SimEnvironment
from .evaluation import MethodConfigs, run_method, score
from .investigation import RogueTraceConfig
from .outcome import NO_ROGUE, ROGUE, Outcome
from .planner import PlannerConfig
from .sim import PonSimulator, Scenario
from .sim.suite import suite_scenario
from .stopping import StoppingConfig

RESULTS = Path(__file__).resolve().parent.parent / "results"

# Seed ranges, never overlapping. The V1 studies used 0..999 and 100000..100999.
DEV_SEEDS = range(200_000, 201_000)         # design, tuning, ablations, sensitivity
VALIDATION_SEEDS = range(300_000, 301_000)  # final evaluation only

V12 = "roguetrace_v12"
BASELINES = ("sequential", "group_testing", "timeslot_correlation")
STUDY_METHODS = (V12, "roguetrace_v1.1", "roguetrace_v1.0.1", "roguetrace_v1") + BASELINES


@dataclass(frozen=True)
class StudyConfig:
    adaptive: AdaptiveConfig = field(default_factory=AdaptiveConfig)
    budget: Budget = field(default_factory=Budget)
    safety: SafetyFilter = field(default_factory=SafetyFilter)
    detector: DetectorConfig = field(default_factory=DetectorConfig)


@lru_cache(maxsize=1)
def frozen_settings() -> dict[str, MethodConfigs]:
    """The settings earlier versions and the baselines were tuned to in their own
    published runs. They are reused as they are, never re-tuned here."""
    out: dict[str, MethodConfigs] = {}
    for model, folder in (("v1", "v1.0"), ("v1.0.1", "v1.0.1"), ("v1.1", "runs/v1.1")):
        tuned = json.loads((RESULTS / folder / "summary.json").read_text(encoding="utf-8"))["meta"]["tuned_configs"]
        rt = tuned["roguetrace"]["roguetrace"]
        out[f"roguetrace_{model}"] = MethodConfigs(roguetrace=RogueTraceConfig(
            planner=PlannerConfig(lam=rt["planner"]["lam"]), stopping=StoppingConfig(stall_tests=rt["stopping"]["stall_tests"]), model=model))
        if model == "v1.0.1":
            for b in BASELINES:
                c = tuned[b]["baseline"]
                out[b] = MethodConfigs(baseline=BaselineConfig(windows=c["windows"], alpha=c["alpha"]))
    return out


def investigate(method: str, env: SimEnvironment, cfg: StudyConfig, trace: bool = False) -> Outcome:
    if method == V12:
        return run_adaptive(env, cfg.adaptive, trace=trace)
    settings = frozen_settings()[method]
    env.eps = settings.roguetrace.eps  # the noise level every method assumes
    return run_method("roguetrace" if method.startswith("roguetrace") else method, env, settings)


def lead(out: Outcome, sc: Scenario) -> bool | None:
    """Does the final location hint point at the true place? None if the method gives no hint."""
    hint = out.location_hint
    if hint is None:
        return None
    kind, _, where = hint.partition(":")
    if sc.rogue is not None:
        return kind in ("rogue", "branch") and int(where) == sc.rogue.onu
    if not sc.faults:
        return hint == "none"
    f = sc.faults[0]
    return hint == "feeder" if f.onu is None else kind in ("drop", "branch") and int(where) == f.onu


def run_scenario(sc: Scenario, method: str, cfg: StudyConfig | None = None, trace: bool = False) -> tuple[Outcome, dict[str, Any], PonSimulator]:
    cfg = cfg or StudyConfig()
    sim = PonSimulator(sc, run_seed=sc.seed)
    det = run_detector(sim, eps=0.05, cfg=cfg.detector)
    env = SimEnvironment(sim, cfg.budget, cfg.safety)
    out = investigate(method, env, cfg, trace)
    healthy = [t.healthy_disrupted_onu_s for t in sim.truth[env.start_window:]]
    per_step, at = [], 0
    hit: set[int] = set()
    for st in out.steps:
        per_step.append(sum(healthy[at: at + st.windows]))
        at += st.windows
        if st.kind in ("disable_group", "pause_grants"):
            hit |= set(st.group)
        elif st.kind == "silent_window":
            hit |= set(range(1, sc.n_onus + 1))
    hit.discard(sc.rogue_onu)
    kinds = [st.kind for st in out.steps]
    result = score(out, sc.rogue_onu)
    final = out.belief_history[-1] if out.belief_history else None
    truth = sc.n_onus if sc.rogue_onu is None else sc.rogue_onu - 1
    rec = {
        "kind": sc.kind, "seed": sc.seed, "n_onus": sc.n_onus, "method": method,
        "rogue_onu": sc.rogue_onu, "fault_onu": sc.faults[0].onu if sc.faults else None,
        "mode": sc.rogue.mode.value if sc.rogue else None,
        "alarm": det.alarm, "verdict": out.verdict, "named_onu": out.onu, "reason": out.reason, "result": result,
        "decided": out.verdict in (ROGUE, NO_ROGUE),
        "decision_correct": None if out.verdict not in (ROGUE, NO_ROGUE) else (
            out.onu == sc.rogue_onu if out.verdict == ROGUE else sc.rogue_onu is None),
        "location_hint": out.location_hint, "lead_correct": lead(out, sc),
        "confidence": out.confidence, "p_truth": None if final is None else float(final[truth]),
        "brier": None if final is None else float(np.sum((np.array(final) - np.eye(sc.n_onus + 1)[truth]) ** 2)),
        "top_p": None if final is None else float(max(final)), "top_correct": None if final is None else int(np.argmax(final)) == truth,
        "mismatch_z": out.mismatch_z, "mismatch_flag": out.mismatch_flag if method == V12 else None,
        "n_tests": out.n_tests, "windows": at, "time_s": out.time_s,
        "healthy_onu_s": out.healthy_disrupted_onu_s, "total_onu_s": out.disrupted_onu_s,
        "healthy_onus_affected": len(hit), "worst_test_onu_s": max(per_step, default=0.0),
        **{f"n_{k}": kinds.count(k) for k in ("observe", "slot_move", "silent_window", "pause_grants", "disable_group")},
    }
    return out, rec, sim


def run_cell(cell: tuple[str, int, int, str], cfg: StudyConfig | None = None) -> dict[str, Any]:
    name, seed, n, method = cell
    return run_scenario(suite_scenario(name, seed, n), method, cfg)[1]


def _run_labelled(args: tuple) -> dict[str, Any]:
    label, cell, cfg = args
    return {**run_cell(cell, cfg), "config": label}


def run_study(cells: Iterable[tuple[str, int, int, str]], cfgs: Mapping[str, StudyConfig] | None = None,
              processes: int | None = None) -> list[dict[str, Any]]:
    """Run every cell under every named configuration. The result order is fixed."""
    cells = list(cells)
    jobs = [(label, c, cfg) for label, cfg in (cfgs or {"default": StudyConfig()}).items() for c in cells]
    processes = processes or os.cpu_count() or 1
    if processes <= 1 or len(jobs) < 4:
        return [_run_labelled(j) for j in jobs]
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(_run_labelled, jobs, chunksize=max(1, min(16, len(jobs) // (processes * 8)))))
