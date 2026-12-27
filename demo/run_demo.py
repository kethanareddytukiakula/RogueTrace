"""Run the RogueTrace demonstration cases with the real simulator and the real V1.2 method.

    python demo/run_demo.py                    # all cases, as an engineer would see them
    python demo/run_demo.py --case 2           # one case
    python demo/run_demo.py --case 2 --reveal  # the same, then the hidden truth and the score
    python demo/run_demo.py --check            # compare every case with demo/expected.json

The diagnosis never reads the true cause. It is printed only with --reveal, after the
investigation has ended, under a line that says EVALUATION VIEW. All data is simulated.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from roguetrace.dashboard import lab_data as lab  # noqa: E402  (no Streamlit in there)

CASES = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))["cases"]


def run(case: dict) -> lab.LabCase:
    return lab.run_lab_case(lab.named_scenario(case["scenario"], case["n_onus"], case["seed"]))


def facts(result: lab.LabCase) -> dict:
    """What --check and the tests compare: the decision and its cost."""
    out, rec = result.outcome, result.record
    return {"alarm": rec["alarm"], "verdict": out.verdict, "named_onu": out.onu, "reason": out.reason, "lead": out.location_hint,
            "score": rec["result"], "tests": out.n_tests, "time_s": round(out.time_s, 3), "healthy_onu_s": round(rec["healthy_onu_s"], 3)}


def study_rates(case: dict) -> str:
    """How often V1.2 does this well in the committed evaluation, so one run is not mistaken for evidence."""
    kinds = lab.load_json("summary.json")["parts"]["main"]["kinds"]
    s = kinds[case["scenario"].replace("attack_", "probe_aware_")][str(case["n_onus"])]["roguetrace_v12"]
    one = lambda k: f"{s[k]['rate']:.0%} ({s[k]['lo']:.0%} to {s[k]['hi']:.0%})"
    return f"correct {one('correct')}, wrong ONU named {one('false_id')}, no ONU named although a rogue exists {s['inconclusive']['rate']:.0%}; {s['correct']['n']} seeds, 95% intervals"


def show(case: dict, reveal: bool) -> None:
    result = run(case)
    out = result.outcome
    print(f"\n=== Case {case['id']}: {case['n_onus']} ONUs, seed {case['seed']} (simulated data) ===")
    print("Alarm raised by the threshold rule." if result.record["alarm"] else "No alarm. The investigation was started by hand.")
    for step in out.steps:
        print(f"\nTest {step.index + 1}, {step.elapsed_s:.0f} s: {step.label} [{step.purpose}]")
        cands = [c for c in lab.explain_candidates(step.extra.get("candidates") or [], 1.0) if c["Score"] is not None]
        if cands:
            print(f"  why     expected {cands[0]['Information gain (bit)']:.2f} bit of information, cost {cands[0]['Cost']:.2f}")
            if len(cands) > 1:
                print(f"  not     {cands[1]['Test']}: {cands[1]['Reason'][0].lower()}{cands[1]['Reason'][1:]}")
        hit = ", ".join(f"ONU {k} x{v}" for k, v in step.extra["victims"].items()) or "none"
        print(f"  seen    interference in {step.errored_windows} of {step.windows} windows; damaged bursts: {hit}")
        print(f"  cost    {step.disrupted_onu_s:.0f} ONU-seconds without service")
        print("  belief  " + ", ".join(f"{c['explanation']} {c['probability']:.1%}" for c in lab.causes(result, step.index + 1, 3)))
    named = f"ONU {out.onu} is named as the rogue" if out.onu else {"no_rogue": "no ONU is accused"}.get(out.verdict, "no ONU is named, the case goes to a person")
    print(f"\nResult: {named}. Reason: {lab.reason_text(out.reason)}.")
    print(f"Lead: {out.location_hint or 'none'}. {out.n_tests} tests, {out.time_s:.0f} s, {out.disrupted_onu_s:.0f} ONU-seconds without service.")
    if reveal:
        sc = result.scenario
        truth = f"ONU {sc.rogue_onu} is the rogue" if sc.rogue_onu else "no rogue ONU"
        truth += "".join(f"; {f.location.value} fibre fault" + (f" at ONU {f.onu}" if f.onu else "") for f in sc.faults)
        print(f"\n--- EVALUATION VIEW (hidden from the method) ---\nCase: {case['title']}\nTruth: {truth}. Scored as: {result.record['result'].replace('_', ' ')}.")
        print(f"Healthy ONU-seconds lost: {result.record['healthy_onu_s']:.0f}.\nIn the study: {study_rates(case)}.")


def check(cases: list[dict]) -> int:
    want = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    bad = 0
    for case in cases:
        got, exp = facts(run(case)), want[str(case["id"])]
        diff = {k: (exp[k], got[k]) for k in exp if exp[k] != got[k]}
        bad += bool(diff)
        print(f"case {case['id']} {case['title']}: " + ("as expected" if not diff else f"DIFFERENT (expected, got) {diff}"))
    return bad


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", type=int, choices=[c["id"] for c in CASES])
    p.add_argument("--reveal", action="store_true", help="after each case, print the hidden truth and the score")
    p.add_argument("--check", action="store_true", help="compare with demo/expected.json; exit code 1 on a difference")
    a = p.parse_args()
    cases = [c for c in CASES if a.case in (None, c["id"])]
    if a.check:
        return 1 if check(cases) else 0
    for c in cases:
        show(c, a.reveal)
    return 0


if __name__ == "__main__":
    sys.exit(main())
