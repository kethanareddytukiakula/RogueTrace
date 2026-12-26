"""Calibration measurement (V1.1 Stage 2). Measures; changes no decision.

Two separate questions, kept apart on purpose:

1. **Is the engine calibrated on its own model?** Simulation-based
   calibration (SBC): draw a hypothesis from the engine's prior, simulate test
   outcomes from the engine's own likelihood, update, and check the exact
   identities that hold for any correct Bayesian posterior, even when tests
   are chosen adaptively and stopping depends on the data:

       P(truth in S(D)) = E[ P(S(D) | D) ]    for any set S chosen from the data D
       P(top suspect is the truth) = E[ P(top suspect | D) ]

   A failure here is a bug in the engine (likelihood, update, read-outs), not
   model mismatch.

2. **How well do stated confidences match reality in the simulator?**
   :func:`calibration_report` scores RogueTrace trial records by scenario kind
   and by whether the model's hypotheses describe the fault mechanism
   (``roguetrace.models.COVERED_KINDS``). Failures here are model mismatch.

Nothing here alters the raw Bayesian posterior. Post-hoc recalibration, if
ever added, must be reported beside it, never instead of it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Sequence

import numpy as np

from .beliefs import BeliefEngine
from .evaluation import wilson
from .planner import GreedyPlanner, PlannerConfig, action_evidence

# Confidence bins on a log-odds-like scale: each bin is one more "nine".
CONFIDENCE_EDGES = (0.5, 0.9, 0.99, 0.999, 0.9999, 0.99999, 1.0)
MIN_SBC_DRAWS_FOR_Z = 200
P_FLOOR = 1e-12  # P(truth) below this is scored as 1e-12 for log-loss (counted separately)


# ---- scoring rules ---------------------------------------------------------------
def log_loss_bits(p_true: Sequence[float]) -> tuple[float, int]:
    """Mean -log2 P(what happened), and how many values were below P_FLOOR."""
    p = np.asarray(p_true, dtype=float)
    if p.size == 0:
        return math.nan, 0
    floored = int(np.sum(p < P_FLOOR))
    return float(np.mean(-np.log2(np.maximum(p, P_FLOOR)))), floored


def brier(conf: Sequence[float], hit: Sequence[bool]) -> float:
    c, h = np.asarray(conf, float), np.asarray(hit, float)
    return float(np.mean((c - h) ** 2)) if c.size else math.nan


def reliability_bins(conf: Sequence[float], hit: Sequence[bool], edges: Sequence[float] = CONFIDENCE_EDGES) -> list[dict[str, Any]]:
    """Stated confidence vs observed frequency per bin, with 95% Wilson intervals.

    Bins are [edges[i], edges[i+1]); the last bin includes 1.0. A bin's
    expected number of misses is sum(1 - confidence), so a reader can see
    whether the observed misses are plausible.
    """
    c, h = np.asarray(conf, float), np.asarray(hit, bool)
    rows = []
    for i, (lo, hi) in enumerate(zip(edges[:-1], edges[1:])):
        last = i == len(edges) - 2
        m = (c >= lo) & ((c <= hi) if last else (c < hi))
        n = int(m.sum())
        if n == 0:
            continue
        k = int(h[m].sum())
        rows.append({
            "bin": f"[{lo}, {hi}]" if last else f"[{lo}, {hi})",
            "n": n,
            "mean_stated": float(c[m].mean()),
            "observed": k / n,
            "observed_ci": wilson(k, n),
            "misses": n - k,
            "expected_misses": float(np.sum(1.0 - c[m])),
        })
    return rows


def ece(rows: Sequence[dict[str, Any]]) -> float:
    """Expected calibration error: bin-size-weighted |stated - observed|."""
    n = sum(r["n"] for r in rows)
    return sum(r["n"] * abs(r["mean_stated"] - r["observed"]) for r in rows) / n if n else math.nan


# ---- trial records -----------------------------------------------------------------
def _report_block(recs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    reps = [r for r in recs if r["verdict"] == "rogue" and r["confidence"] is not None]
    conf = [r["confidence"] for r in reps]
    hit = [r["result"] == "correct" for r in reps]
    k = sum(hit)
    rows = reliability_bins(conf, hit)
    ll, floored = log_loss_bits([c if h else 1.0 - c for c, h in zip(conf, hit)])
    pt = [r["p_truth"] for r in recs if r.get("p_truth") is not None]
    ll_all, floored_all = log_loss_bits(pt)
    return {
        "trials": len(recs),
        "reports": len(reps),
        "correct_reports": k,
        "report_accuracy": k / len(reps) if reps else math.nan,
        "report_accuracy_ci": wilson(k, len(reps)),
        "mean_stated": float(np.mean(conf)) if conf else math.nan,
        "expected_wrong": float(np.sum(1.0 - np.asarray(conf))) if conf else 0.0,
        "brier": brier(conf, hit),
        "log_loss_bits": ll,
        "log_loss_floored": floored,
        "ece": ece(rows),
        "bins": rows,
        # every trial, reported or not: how much belief the truth held at the end
        "p_truth_trials": len(pt),
        "p_truth_mean": float(np.mean(pt)) if pt else math.nan,
        "p_truth_median": float(np.median(pt)) if pt else math.nan,
        "p_truth_log_loss_bits": ll_all,
        "p_truth_log_loss_floored": floored_all,
    }


def calibration_report(records: Sequence[dict[str, Any]], covered_kinds: Sequence[str]) -> dict[str, Any]:
    """Calibration of RogueTrace trial records: overall, covered vs not covered, per kind.

    ``records`` are run_trial rows for method "roguetrace" (others are ignored).
    """
    rt = [r for r in records if r["method"] == "roguetrace"]
    covered = set(covered_kinds)
    kinds = sorted({r["kind"] for r in rt})
    return {
        "covered_kinds": sorted(covered),
        "overall": _report_block(rt),
        "covered": _report_block([r for r in rt if r["kind"] in covered]),
        "not_covered": _report_block([r for r in rt if r["kind"] not in covered]),
        "by_kind": {k: _report_block([r for r in rt if r["kind"] == k]) for k in kinds},
    }


# ---- simulation-based calibration ------------------------------------------------
@dataclass(frozen=True)
class SBCConfig:
    n_onus: int = 4
    draws: int = 2000
    max_tests: int = 12
    windows: int = 4                 # k per test in "random" mode
    mode: str = "random"             # "random" disable groups, or "planner" (greedy planner + tau stop)
    tau: float = 0.95                # planner mode: stop once the top culprit reaches tau
    levels: tuple[float, ...] = (0.5, 0.8, 0.9, 0.95)
    seed: int = 20261216
    # "random" mode test types: any of "disable", "pause", "silent", "observe".
    # pause and silent need an engine with the V1.1 hypotheses.
    actions: tuple[str, ...] = ("disable",)


def _random_group(rng: np.random.Generator, n: int) -> frozenset[int]:
    size = int(rng.integers(1, max(1, n // 2) + 1))
    return frozenset(int(x) + 1 for x in rng.choice(n, size=size, replace=False))


def _random_evidence(rng: np.random.Generator, n: int, cfg: SBCConfig) -> dict:
    kind = cfg.actions[int(rng.integers(len(cfg.actions)))] if len(cfg.actions) > 1 else cfg.actions[0]
    ev = {"disabled": frozenset(), "k": cfg.windows, "paused": frozenset(), "silent": False}
    if kind == "disable":
        ev["disabled"] = _random_group(rng, n)
    elif kind == "pause":
        ev["paused"] = _random_group(rng, n)
    elif kind == "silent":
        ev["silent"] = True
    elif kind != "observe":
        raise ValueError(f"unknown SBC action {kind!r}")
    return ev


def credible_set(dist: np.ndarray, level: float) -> np.ndarray:
    """Indices of the smallest set of culprits whose total probability reaches ``level``."""
    order = np.argsort(-dist, kind="stable")
    cum = np.cumsum(dist[order])
    m = int(np.searchsorted(cum, level - 1e-12)) + 1
    return order[: min(m, len(order))]


def run_sbc(
    make_engine: Callable[[], BeliefEngine],
    cfg: SBCConfig = SBCConfig(),
    make_data_engine: Callable[[], BeliefEngine] | None = None,
) -> dict[str, Any]:
    """Simulation-based calibration of a belief engine against its own model.

    Each draw: pick a hypothesis from the engine's prior, then run up to
    ``max_tests`` tests whose outcomes are Binomial(k, p_window) under that
    hypothesis, updating the engine after each. Record the final culprit
    distribution. Returns coverage of credible sets and top-suspect
    reliability, each with the value the identity predicts and a z-score.

    ``make_data_engine`` (optional) generates the data from a *different*
    engine with the same hypotheses (for example other eps or q). That is not
    SBC any more: it is a power check showing that the identities fail, as
    they should, when data and model disagree.
    """
    if cfg.mode not in ("random", "planner"):
        raise ValueError("mode must be 'random' or 'planner'")
    rng = np.random.default_rng(cfg.seed)
    template = make_engine()
    data_engine = make_data_engine() if make_data_engine is not None else template
    if data_engine.hypotheses != template.hypotheses:
        raise ValueError("the data engine must use the same hypotheses")
    prior = template.probs
    fault = template.has_fault_hypotheses
    if not fault and set(cfg.actions) - {"disable", "observe"}:
        raise ValueError("pause and silent tests need an engine with the V1.1 hypotheses")
    planner = GreedyPlanner(PlannerConfig(include_pause=fault, include_silent=fault)) if cfg.mode == "planner" else None
    n_culprits = template.n_onus + 1
    cover = {lv: [] for lv in cfg.levels}
    mass = {lv: [] for lv in cfg.levels}
    top_hit, top_p, tests_used = [], [], []
    for _ in range(cfg.draws):
        b = template.copy()
        h = int(rng.choice(len(prior), p=prior))
        hyp = b.hypotheses[h]
        truth = hyp.onu - 1 if hyp.blames_onu else n_culprits - 1
        t = 0
        while t < cfg.max_tests:
            if planner is not None:
                if b.culprit_distribution().max() >= cfg.tau:
                    break
                best = planner.propose(b)
                if best is None:
                    break
                ev = action_evidence(best.action)
            else:
                ev = _random_evidence(rng, b.n_onus, cfg)
            p_window = data_engine.window_probabilities(ev["disabled"], paused=ev["paused"], silent=ev["silent"])[h]
            x = int(rng.binomial(ev["k"], p_window))
            b.update(ev["disabled"], ev["k"], x, paused=ev["paused"], silent=ev["silent"])
            t += 1
        dist = b.culprit_distribution()
        for lv in cfg.levels:
            s = credible_set(dist, lv)
            cover[lv].append(truth in s)
            mass[lv].append(float(dist[s].sum()))
        top = int(np.argmax(dist))
        top_hit.append(top == truth)
        top_p.append(float(dist[top]))
        tests_used.append(t)

    def check(hits: list[bool], probs: list[float]) -> dict[str, float]:
        hits_a, p = np.asarray(hits, float), np.asarray(probs, float)
        observed, expected = float(hits_a.mean()), float(p.mean())
        # SE of the mean difference (hit - p) across independent draws
        se = float(np.std(hits_a - p, ddof=1) / math.sqrt(len(p))) if len(p) > 1 else math.nan
        # z is only meaningful with enough draws for the normal approximation
        z = (observed - expected) / se if len(p) >= MIN_SBC_DRAWS_FOR_Z and se and se > 0 else math.nan
        return {"observed": observed, "expected": expected, "se": se, "z": z}

    return {
        "config": cfg.__dict__ | {"levels": list(cfg.levels)},
        "coverage": {str(lv): check(cover[lv], mass[lv]) for lv in cfg.levels},
        "top_suspect": check(top_hit, top_p),
        "top_reliability": reliability_bins(top_p, top_hit),
        "mean_tests": float(np.mean(tests_used)),
    }
