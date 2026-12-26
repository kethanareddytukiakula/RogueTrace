"""Reproducible evaluation (proposal section 8.3).

One *trial* = one scenario (kind, seed, N) and one method:

1. the alarm stage observes until it fires (detection metrics);
2. the method investigates on the same simulator, inside the shared safety
   filter and budgets;
3. the outcome is scored against the hidden truth.

Every method sees the same scenario and the same per-window random draws
(common random numbers), so differences come from the method alone.
Investigations run in every trial, even if the alarm did not fire, so that
identification metrics cover every scenario ("as if an operator had raised
the alarm"); detection is reported separately.

Seeds: tuning and reporting use disjoint seed ranges (``TUNING_SEEDS`` and
``REPORTING_SEEDS``). Nothing here invents numbers: every figure in a report
comes from trials run by this module.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterable, Sequence

import numpy as np

from .baselines import BaselineConfig, group_testing, sequential_isolation, timeslot_correlation
from .detection import DetectorConfig, run_detector
from .environment import Budget, SafetyFilter, SimEnvironment
from .investigation import RogueTraceConfig, run_roguetrace
from .outcome import NO_ROGUE, ROGUE, Outcome
from .sim import ALL_KINDS, NEGATIVE_KINDS, PonSimulator, generate_scenario

TUNING_SEEDS = range(0, 1000)          # draw tuning trials from here
REPORTING_SEEDS = range(100_000, 101_000)  # and reporting trials from here, never overlapping
METHODS = ("roguetrace", "sequential", "group_testing", "timeslot_correlation")
KINDS = tuple(k.value for k in ALL_KINDS)
NEGATIVE = tuple(k.value for k in NEGATIVE_KINDS)


@dataclass(frozen=True)
class MethodConfigs:
    roguetrace: RogueTraceConfig = field(default_factory=RogueTraceConfig)
    baseline: BaselineConfig = field(default_factory=BaselineConfig)
    budget: Budget = field(default_factory=Budget)
    safety: SafetyFilter = field(default_factory=SafetyFilter)
    detector: DetectorConfig = field(default_factory=DetectorConfig)


def run_method(method: str, env: SimEnvironment, cfgs: MethodConfigs) -> Outcome:
    if method == "roguetrace":
        return run_roguetrace(env, cfgs.roguetrace)
    if method == "sequential":
        return sequential_isolation(env, cfgs.baseline)
    if method == "group_testing":
        return group_testing(env, cfgs.baseline)
    if method == "timeslot_correlation":
        return timeslot_correlation(env, replace(cfgs.baseline, seed=env.sim.scenario.seed))
    raise ValueError(f"unknown method {method!r}")


def score(outcome: Outcome, rogue_onu: int | None) -> str:
    """'correct', 'false_id' (a wrong or non-existent rogue named), or 'inconclusive'.

    Rogue scenarios: correct only if the true ONU is named. Saying "no rogue"
    counts as inconclusive (missed), not as a false identification.
    Negative scenarios (fibre fault, no rogue): naming any ONU is a false
    identification; anything else is correct.
    """
    if outcome.verdict == ROGUE:
        return "correct" if outcome.onu == rogue_onu else "false_id"
    if rogue_onu is None:
        return "correct"
    return "inconclusive"


def run_trial(
    kind: str,
    seed: int,
    n_onus: int,
    method: str,
    cfgs: MethodConfigs = MethodConfigs(),
    sim_eps: float = 0.05,
    sim_q: float = 0.9,
    keep_outcome: bool = False,
) -> dict[str, Any]:
    """Run one trial and return a flat, JSON/CSV-friendly record."""
    sc = generate_scenario(kind, seed, n_onus=n_onus, eps=sim_eps, q=sim_q)
    sim = PonSimulator(sc, run_seed=seed)
    det = run_detector(sim, eps=cfgs.roguetrace.eps, cfg=cfgs.detector)
    env = SimEnvironment(sim, cfgs.budget, cfgs.safety)
    env.eps = cfgs.roguetrace.eps  # every method uses the same assumed noise level
    out = run_method(method, env, cfgs)
    rec: dict[str, Any] = {
        "kind": kind,
        "seed": seed,
        "n_onus": n_onus,
        "method": method,
        "sim_eps": sim_eps,
        "sim_q": sim_q,
        "rogue_onu": sc.rogue_onu,
        "rogue_mode": None if sc.rogue is None else sc.rogue.mode.value,
        "rogue_duty": None if sc.rogue is None else round(sc.rogue.activity.duty, 4),
        "alarm": det.alarm,
        "detection_time_s": det.time_s if det.alarm else None,
        "verdict": out.verdict,
        "named_onu": out.onu,
        "reason": out.reason,
        "result": score(out, sc.rogue_onu),
        "n_tests": out.n_tests,
        "time_to_decision_s": out.time_s,
        "disrupted_onu_s": out.disrupted_onu_s,
        "healthy_disrupted_onu_s": out.healthy_disrupted_onu_s,
        "confidence": out.confidence,
        # V1.1 Stage 2 additions (RogueTrace only, None for baselines):
        # the model version, and P(true culprit) in the final belief, where the
        # true culprit of a fibre-fault or no-rogue scenario is "no rogue".
        "model": cfgs.roguetrace.model if method == "roguetrace" else None,
        "p_truth": p_truth_at_stop(out, sc.rogue_onu, n_onus),
        # V1.1 Stage 3 additions: the hidden fault category (for scoring only) and
        # RogueTrace's location hint ("branch:i", "feeder" or "none"; V1.1 models only).
        "category": fault_category(sc),
        "fault_onu": sc.faults[0].onu if sc.faults else None,
        "location_hint": out.location_hint,
        "location_prob": out.location_prob,
    }
    if keep_outcome:
        rec["_outcome"] = out
        rec["_scenario"] = sc
    return rec


CATEGORIES = (
    "rogue_grant_independent",  # continuous, periodic, random intermittent, bursty with always-on / out-of-slot emission
    "rogue_grant_tied",         # the same kinds with grant-tied emission
    "rogue_non_obedient",
    "drop_fault",
    "feeder_fault",
    "no_rogue",
)


def fault_category(sc) -> str:
    """Hidden fault category of a scenario, finer than its kind (for reporting only)."""
    if sc.kind == "fibre_fault":
        return f"{sc.faults[0].location.value}_fault"
    if sc.rogue is None:
        return "no_rogue"
    if not sc.rogue.obeys_disable:
        return "rogue_non_obedient"
    return "rogue_grant_tied" if sc.rogue.mode.needs_grant else "rogue_grant_independent"


def p_truth_at_stop(outcome: Outcome, rogue_onu: int | None, n_onus: int) -> float | None:
    """P(true culprit) in the last recorded belief (ONU 1..N, then "no rogue").

    Defined for every RogueTrace trial, reported or not. For fibre-fault and
    no-rogue scenarios the true culprit is "no rogue" (no ONU at fault), the
    only V1 hypothesis that does not blame an ONU.
    """
    if not outcome.belief_history:
        return None
    final = outcome.belief_history[-1]
    return float(final[n_onus if rogue_onu is None else rogue_onu - 1])


def run_trials(
    cells: Iterable[tuple[str, int, int, str]],
    cfgs: MethodConfigs = MethodConfigs(),
    processes: int = 1,
    **kw: Any,
) -> list[dict[str, Any]]:
    """Run (kind, seed, n_onus, method) cells, optionally in parallel."""
    cells = list(cells)
    if processes <= 1:
        return [run_trial(*c, cfgs=cfgs, **kw) for c in cells]
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(processes) as pool:
        futures = [pool.submit(run_trial, *c, cfgs=cfgs, **kw) for c in cells]
        return [f.result() for f in futures]


# ---- statistics ------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def mean_ci(values: Sequence[float], z: float = 1.96) -> tuple[float, float, float]:
    """Mean and a normal-approximation 95% interval."""
    v = np.asarray([x for x in values if x is not None], dtype=float)
    if len(v) == 0:
        return (math.nan, math.nan, math.nan)
    m = float(v.mean())
    if len(v) < 2:
        return (m, math.nan, math.nan)
    h = z * float(v.std(ddof=1)) / math.sqrt(len(v))
    return (m, m - h, m + h)


def summarise(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Proposal metrics for one group of trials."""
    n = len(records)
    res = [r["result"] for r in records]
    out: dict[str, Any] = {"trials": n}
    for name in ("correct", "false_id", "inconclusive"):
        k = res.count(name)
        lo, hi = wilson(k, n)
        out[f"{name}_rate"] = k / n if n else math.nan
        out[f"{name}_ci"] = (lo, hi)
    for metric in ("n_tests", "time_to_decision_s", "disrupted_onu_s", "healthy_disrupted_onu_s"):
        m, lo, hi = mean_ci([r[metric] for r in records])
        out[metric] = m
        out[f"{metric}_ci"] = (lo, hi)
    return out


def detection_summary(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Alarm-stage metrics: detection rate on fault scenarios, false-alarm rate on no-rogue."""
    pos = [r for r in records if r["kind"] != "no_rogue"]
    neg = [r for r in records if r["kind"] == "no_rogue"]
    k_pos = sum(r["alarm"] for r in pos)
    k_neg = sum(r["alarm"] for r in neg)
    t, lo, hi = mean_ci([r["detection_time_s"] for r in pos if r["alarm"]])
    return {
        "fault_scenarios": len(pos),
        "detection_rate": k_pos / len(pos) if pos else math.nan,
        "detection_rate_ci": wilson(k_pos, len(pos)),
        "no_rogue_scenarios": len(neg),
        "false_alarm_rate": k_neg / len(neg) if neg else math.nan,
        "false_alarm_rate_ci": wilson(k_neg, len(neg)),
        "detection_time_s": t,
        "detection_time_s_ci": (lo, hi),
    }


def calibration(records: Sequence[dict[str, Any]], bins: Sequence[float] = (0.95, 0.99, 0.999, 1.0000001)) -> dict[str, Any]:
    """Confidence calibration of RogueTrace reports: stated P(named ONU) vs how often it was right."""
    reps = [r for r in records if r["verdict"] == ROGUE and r["confidence"] is not None]
    rows = []
    lo = 0.0
    for hi in bins:
        grp = [r for r in reps if lo <= r["confidence"] < hi]
        if grp:
            k = sum(r["result"] == "correct" for r in grp)
            rows.append({
                "bin": f"[{lo:.3f}, {min(hi, 1.0):.3f}]",
                "reports": len(grp),
                "mean_confidence": float(np.mean([r["confidence"] for r in grp])),
                "observed_accuracy": k / len(grp),
                "accuracy_ci": wilson(k, len(grp)),
            })
        lo = hi
    brier = float(np.mean([(r["confidence"] - (r["result"] == "correct")) ** 2 for r in reps])) if reps else math.nan
    return {"reports": len(reps), "brier": brier, "bins": rows}


def group_by(records: Sequence[dict[str, Any]], *keys: str) -> dict[tuple, list[dict[str, Any]]]:
    out: dict[tuple, list[dict[str, Any]]] = {}
    for r in records:
        out.setdefault(tuple(r[k] for k in keys), []).append(r)
    return out


def objective(records: Sequence[dict[str, Any]], false_id_weight: float = 3.0) -> float:
    """Tuning objective (ASSUMPTION): accuracy - 3 x false-identification rate,
    minus a small charge for tests so ties prefer cheaper settings."""
    s = summarise(records)
    return s["correct_rate"] - false_id_weight * s["false_id_rate"] - 0.001 * s["n_tests"]


def tune(
    method: str,
    candidates: dict[str, MethodConfigs],
    seeds: Sequence[int],
    n_onus: int = 16,
    kinds: Sequence[str] = KINDS,
    processes: int = 1,
    progress: Callable[[str], None] | None = None,
) -> tuple[str, dict[str, float]]:
    """Pick the candidate configuration with the best objective on tuning seeds."""
    if set(seeds) & set(REPORTING_SEEDS):
        raise ValueError("tuning seeds must not overlap reporting seeds")
    scores = {}
    for name, cfgs in candidates.items():
        cells = [(k, s, n_onus, method) for k in kinds for s in seeds]
        recs = run_trials(cells, cfgs, processes)
        scores[name] = objective(recs)
        if progress:
            progress(f"tune {method} {name}: objective {scores[name]:.3f}")
    best = max(scores, key=scores.get)
    return best, scores
