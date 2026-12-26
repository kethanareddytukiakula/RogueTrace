"""Data layer for the dashboard. Everything here comes from the real
RogueTrace code: the simulator, the methods, and saved experiment results.
No mock or made-up data. Kept free of Streamlit so it can be unit-tested."""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..beliefs import BeliefEngine
from ..detection import DetectionResult, run_detector
from ..environment import SimEnvironment
from ..evaluation import MethodConfigs, run_method, score
from ..investigation import RogueTraceConfig, make_belief
from ..outcome import Outcome
from ..planner import GreedyPlanner, ScoredTest
from ..sim import PonSimulator, Scenario, generate_scenario

DEFAULT_RESULTS = Path(__file__).resolve().parents[2] / "results"


@dataclass
class Case:
    scenario: Scenario
    detection: DetectionResult
    outcome: Outcome
    result: str          # correct / false_id / inconclusive
    configs: MethodConfigs


def tuned_configs(results_dir: Path | None = None) -> dict[str, MethodConfigs]:
    """Method settings chosen by the last experiment run, if it is available."""
    summary = load_summary(results_dir)
    out: dict[str, MethodConfigs] = {}
    if not summary:
        return out
    from ..baselines import BaselineConfig
    from ..planner import PlannerConfig
    from ..stopping import StoppingConfig

    for method, cfg in summary["meta"].get("tuned_configs", {}).items():
        rt = cfg["roguetrace"]
        rtc = RogueTraceConfig(
            eps=rt["eps"], q=rt["q"], d_values=tuple(rt["d_values"]), p_no_rogue=rt["p_no_rogue"], p_obey=rt["p_obey"],
            planner=PlannerConfig(lam=rt["planner"]["lam"]),
            stopping=StoppingConfig(stall_tests=rt["stopping"]["stall_tests"]),
        )
        bl = cfg["baseline"]
        out[method] = MethodConfigs(roguetrace=rtc, baseline=BaselineConfig(windows=bl["windows"], alpha=bl["alpha"]))
    return out


def run_case(
    kind: str, seed: int, n_onus: int, method: str, sim_eps: float = 0.05, sim_q: float = 0.9,
    configs: MethodConfigs | None = None,
) -> Case:
    """Alarm stage then one investigation, exactly as in the evaluation."""
    cfgs = configs or MethodConfigs()
    sc = generate_scenario(kind, seed, n_onus=n_onus, eps=sim_eps, q=sim_q)
    sim = PonSimulator(sc, run_seed=seed)
    det = run_detector(sim, eps=cfgs.roguetrace.eps, cfg=cfgs.detector)
    env = SimEnvironment(sim, cfgs.budget, cfgs.safety)
    env.eps = cfgs.roguetrace.eps
    out = run_method(method, env, cfgs)
    return Case(sc, det, out, score(out, sc.rogue_onu), cfgs)


def belief_at(case: Case, step: int) -> BeliefEngine:
    """RogueTrace beliefs after ``step`` tests, rebuilt by replaying the logged evidence."""
    b = make_belief(case.scenario.n_onus, case.configs.roguetrace)
    for s in case.outcome.steps[:step]:
        if s.kind == "disable_group":
            b.update(s.group, s.windows, s.errored_windows)
        elif s.kind == "observe":
            b.update(set(), s.windows, s.errored_windows)
    return b


def ranked_candidates(case: Case, step: int, top: int = 8) -> list[ScoredTest]:
    """The planner's view at a step: best candidate tests with gain, cost and score."""
    return GreedyPlanner(case.configs.roguetrace.planner).rank(belief_at(case, step))[:top]


def onu_status(case: Case, step: int) -> list[dict[str, Any]]:
    """Per-ONU table for the network overview after ``step`` tests (1 = first test)."""
    n = case.scenario.n_onus
    steps = case.outcome.steps
    current = steps[step - 1] if step > 0 else None
    tested = {o for s in steps[:step] for o in s.group}
    hist = case.outcome.belief_history
    rows = []
    for i in range(1, n + 1):
        if current and i in current.group:
            state = {"disable_group": "disabled", "pause_grants": "paused"}.get(current.kind, "in service")
        elif current and current.kind == "silent_window":
            state = "silent window"
        else:
            state = "in service"
        rows.append({
            "ONU": i,
            "Status": state,
            "Tested so far": i in tested,
            "P(rogue)": None if hist is None else hist[step][i - 1],
        })
    return rows


def load_summary(results_dir: Path | None = None) -> dict[str, Any] | None:
    path = Path(results_dir or os.environ.get("ROGUETRACE_RESULTS", DEFAULT_RESULTS)) / "summary.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_trials(results_dir: Path | None = None) -> list[dict[str, str]]:
    path = Path(results_dir or os.environ.get("ROGUETRACE_RESULTS", DEFAULT_RESULTS)) / "trials.csv"
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
