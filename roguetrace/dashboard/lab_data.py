"""Data layer of the V1.2 dashboard. No Streamlit here, so it can be tested alone.

Every number comes from the real simulator, the real methods, or a saved
result file. Nothing is mocked. All of it is simulated data.
"""

from __future__ import annotations

import csv
import io
import json
import os
import platform
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import numpy as np

from ..adaptive import AdaptiveConfig, HypothesisSpace
from ..alarm import FEATURES, MIN_WINDOWS, load_alarm_model, passive_stream, stream_features, threshold_scores
from ..detection import DetectorConfig, noise_threshold
from ..outcome import Outcome
from ..sim import Bursty, Continuous, EmissionMode, FaultLocation, FibreFault, Periodic, PonSimulator, RandomIntermittent, RogueSpec, Scenario
from ..sim.suite import suite_scenario
from ..study import STUDY_METHODS, V12, StudyConfig, run_cell, run_scenario

RESULTS = Path(os.environ.get("ROGUETRACE_RESULTS_V12", Path(__file__).resolve().parents[2] / "results" / "v1.2"))
DEMO_SEED = 900_000  # outside every tuning, reporting, development and validation range

FAULT_TYPES = {
    "Rogue: transmits at random times": EmissionMode.OUT_OF_SLOT,
    "Rogue: overruns its own slot": EmissionMode.GRANT_TIED,
    "Rogue: laser stuck on": EmissionMode.ALWAYS_ON,
    "Fault on one drop fibre": FaultLocation.DROP,
    "Fault on the shared feeder fibre": FaultLocation.FEEDER,
    "Nothing wrong": None,
}
REASONS = {
    "confirmed": "the confirmation test agreed: switching the suspect off stopped the interference",
    "no_rogue_likely": "nothing seems wrong beyond normal noise",
    "fibre_fault_likely": "the evidence points to the fibre, not to an ONU",
    "non_obedient_likely": "the suspect seems to ignore disable commands, so no remote test can confirm it",
    "confirmation_failed_repeatedly": "the confirmation tests did not agree",
    "beliefs_stalled": "further tests would teach too little",
    "budget_used_up": "a safety limit or budget was reached",
    "no_permitted_test": "no permitted test was left",
    "model_mismatch": "the data do not fit any explanation the model knows",
    "onu_or_drop_fibre": "it is this ONU or its drop fibre, and the tests cannot tell which",
}
ACTIVITIES = ("random", "bursty", "periodic", "continuous")


@dataclass
class LabCase:
    scenario: Scenario
    outcome: Outcome
    record: dict[str, Any]


def make_activity(kind: str, duty: float, burst: float = 6.0):
    """An activity pattern that is on for about ``duty`` of the time."""
    if kind == "continuous":
        return Continuous()
    if kind == "random":
        return RandomIntermittent(duty)
    if kind == "bursty":
        return Bursty(p_enter=min(1.0, duty / (burst * (1.0 - duty))), p_exit=1.0 / burst)
    if kind == "periodic":
        on = max(1, round(burst / 2))
        return Periodic(period=max(on + 1, round(on / duty)), on_windows=on)
    raise ValueError(f"unknown activity {kind!r}")


def custom_scenario(fault: str, onu: int, activity: str, duty: float, burst: float, compliance: float, n_onus: int, seed: int,
                    eps: float = 0.05, q: float = 0.9) -> Scenario:
    """A scenario built by hand in the dashboard."""
    what = FAULT_TYPES[fault]
    act = make_activity(activity, duty, burst)
    rogue, faults = None, ()
    if isinstance(what, EmissionMode):
        rogue = RogueSpec(onu, act, what, obeys_disable=compliance > 0, disable_compliance=None if compliance in (0.0, 1.0) else compliance)
    elif isinstance(what, FaultLocation):
        faults = (FibreFault(what, 0.9, act, onu if what is FaultLocation.DROP else None),)
    return Scenario(name=f"custom-n{n_onus}-s{seed}", kind="custom", seed=seed, n_onus=n_onus, rogue=rogue, faults=faults, eps=eps, q=q)


def named_scenario(name: str, n_onus: int, seed: int, eps: float | None = None, q: float | None = None) -> Scenario:
    sc = suite_scenario(name, seed, n_onus)
    changes = {k: v for k, v in (("eps", eps), ("q", q)) if v is not None}
    return replace(sc, **changes) if changes else sc


def study_config(lam: float | None = None, group_fraction: float | None = None, per_test: float | None = None,
                 per_onu: float | None = None, max_time_s: float | None = None) -> StudyConfig:
    """The default configuration with the operator's cost weight and limits. Only
    V1.2 reads the planner limits; the time budget applies to every method."""
    base = AdaptiveConfig()
    lim = base.planner.limits
    lim = replace(lim, max_group_fraction=group_fraction or lim.max_group_fraction, max_test_disruption_onu_s=per_test or lim.max_test_disruption_onu_s,
                  disruption_budget_per_onu_s=per_onu or lim.disruption_budget_per_onu_s)
    planner = replace(base.planner, limits=lim, lam=base.planner.lam if lam is None else lam)
    cfg = StudyConfig(adaptive=replace(base, planner=planner))
    return cfg if max_time_s is None else replace(cfg, budget=replace(cfg.budget, max_time_s=max_time_s))


def run_lab_case(sc: Scenario, method: str = V12, cfg: StudyConfig | None = None) -> LabCase:
    """Alarm stage, then one investigation, exactly as in the evaluation, with every planner decision logged."""
    out, rec, _ = run_scenario(sc, method, cfg, trace=True)
    return LabCase(sc, out, rec)


def reason_text(reason: str) -> str:
    return REASONS.get(reason, reason.replace("_", " "))


# ---- diagnosis read-outs --------------------------------------------------------
def causes(case: LabCase, step: int, top: int = 8) -> list[dict[str, Any]]:
    """The most probable explanations after ``step`` tests (V1.2)."""
    p = np.array(case.outcome.cause_history[step])
    space = HypothesisSpace(case.scenario.n_onus)
    return [{"explanation": space.cause_name(int(c)), "probability": float(p[c])} for c in np.argsort(-p, kind="stable")[:top]]


def belief_change(case: LabCase, step: int, top: int = 5) -> list[dict[str, Any]]:
    """Largest probability changes caused by test ``step`` (1 = first test)."""
    h = np.array(case.outcome.cause_history)
    d = h[step] - h[step - 1]
    space = HypothesisSpace(case.scenario.n_onus)
    return [{"explanation": space.cause_name(int(c)), "before": float(h[step - 1][c]), "after": float(h[step][c]), "change": float(d[c])}
            for c in np.argsort(-np.abs(d), kind="stable")[:top]]


def onu_states(case: LabCase, step: int) -> list[dict[str, Any]]:
    """Per-ONU view for the topology after ``step`` tests."""
    n, steps = case.scenario.n_onus, case.outcome.steps
    cur = steps[step - 1] if step else None
    tested = {o for s in steps[:step] for o in s.group}
    victims: dict[int, int] = {}
    for s in steps[:step]:
        for v, c in s.extra.get("victims", {}).items():
            victims[int(v)] = victims.get(int(v), 0) + c
    hist = case.outcome.belief_history
    rows = []
    for i in range(1, n + 1):
        state = "in service"
        if cur and cur.kind == "silent_window":
            state = "silenced"
        elif cur and i in cur.group:
            state = {"disable_group": "disabled", "pause_grants": "paused"}.get(cur.kind, "in service")
        rows.append({"ONU": i, "Status": state, "Tested": i in tested, "Damaged bursts seen": victims.get(i, 0),
                     "P(rogue)": None if hist is None else hist[step][i - 1]})
    return rows


def explain_candidates(candidates: Sequence[dict[str, Any]], lam: float) -> list[dict[str, Any]]:
    """The planner's ranking with one plain reason per test that was not chosen."""
    if not candidates:
        return []
    best = candidates[0]
    rows = []
    for i, c in enumerate(candidates):
        if i == 0:
            why = "CHOSEN: highest information gain after cost"
        elif c["refused"]:
            why = "Not allowed: " + c["refused"]
        else:
            gain, cost = best["info_gain"] - c["info_gain"], lam * (c["cost"] - best["cost"])
            why = f"Teaches {gain:.2f} bit less" if gain >= cost else f"Costs {cost:.2f} bit more"
            if gain > 0 and cost > 0:
                why = f"Teaches {gain:.2f} bit less and costs {cost:.2f} bit more"
        rows.append({"Test": c["test"], "Information gain (bit)": None if np.isnan(c["info_gain"]) else c["info_gain"], "Cost": c["cost"],
                     "Score": None if np.isinf(c["score"]) else c["score"], "Healthy ONU-s": c["healthy_onu_s"], "Reason": why})
    return rows


# ---- alarms ----------------------------------------------------------------------
def alarm_traces(sc: Scenario, horizon: int = 200) -> dict[str, Any]:
    """Both alarms on the same stretch of ordinary traffic."""
    v, light = passive_stream(PonSimulator(sc, run_seed=sc.seed), horizon)
    x, model, cfg = stream_features(v, light), load_alarm_model(), DetectorConfig()
    count, prob = threshold_scores(v, light), model.probability(x)
    m = noise_threshold(cfg.window, 0.05, cfg.alpha)
    first = lambda hit: int(hit.argmax()) + MIN_WINDOWS if hit.any() else None
    at_t, at_ml = first(count >= m), first(prob >= model.threshold)
    row = (at_ml or horizon) - MIN_WINDOWS
    return {"window": list(range(MIN_WINDOWS, horizon + 1)), "count": count.tolist(), "count_limit": m, "probability": prob.tolist(),
            "probability_limit": model.threshold, "threshold_alarm_at": at_t, "ml_alarm_at": at_ml, "bad": (v.any(1) | light).tolist(),
            "explain_at": row + MIN_WINDOWS, "features": dict(zip(FEATURES, map(float, x[row]))), "contributions": model.contributions(x[row]),
            "something_wrong": sc.rogue is not None or bool(sc.faults)}


# ---- batches ----------------------------------------------------------------------
def run_batch(kinds: Iterable[str], sizes: Iterable[int], methods: Iterable[str], first_seed: int, seeds: int,
              cfg: StudyConfig | None = None) -> Iterator[dict[str, Any]]:
    """One row per trial, in a fixed order, in this process (works the same on Windows)."""
    kinds, sizes, methods = list(kinds), list(sizes), list(methods)
    if not (kinds and sizes and methods) or seeds < 1:
        raise ValueError("choose at least one scenario, size, method and seed")
    if set(methods) - set(STUDY_METHODS):
        raise ValueError(f"unknown method in {methods}")
    for n in sizes:
        for k in kinds:
            for s in range(first_seed, first_seed + seeds):
                for m in methods:
                    yield run_cell((k, s, n, m), cfg)


def to_csv(rows: Sequence[dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, list(rows[0]) + ["data"], lineterminator="\n")
    w.writeheader()
    w.writerows({**r, "data": "simulated"} for r in rows)
    return buf.getvalue()


def to_json(rows: Sequence[dict[str, Any]], setup: dict[str, Any]) -> str:
    return json.dumps({"data": "simulated", "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "python": platform.python_version(), "numpy": np.__version__, "setup": setup, "trials": list(rows)}, indent=1)


def case_log(case: LabCase) -> str:
    """The investigation as readable text."""
    out = case.outcome
    lines = [f"# {case.scenario.name}   method {out.method}   SIMULATED DATA"]
    for s in out.steps:
        lines.append(f"{s.elapsed_s:6.0f} s  test {s.index + 1:>2} [{s.purpose}] {s.label}: interference in {s.errored_windows}/{s.windows} windows, "
                     f"stray light in {s.idle_light_windows}, {s.disrupted_onu_s:.0f} ONU-s without service")
    lines.append(f"Result: {out.verdict}{'' if out.onu is None else f' ONU {out.onu}'} ({out.reason}); lead {out.location_hint}")
    return "\n".join(lines) + "\n"


def load_json(name: str, folder: Path | None = None) -> dict[str, Any] | None:
    path = (folder or RESULTS) / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
