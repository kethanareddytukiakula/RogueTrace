"""The demonstration cases: reproducible, and the truth stays hidden until it is asked for."""

import importlib.util
import json
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1] / "demo"
_spec = importlib.util.spec_from_file_location("run_demo", DEMO / "run_demo.py")
demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(demo)


@pytest.mark.parametrize("case", demo.CASES, ids=lambda c: c["scenario"])
def test_case_gives_the_documented_outcome(case):
    want = json.loads((DEMO / "expected.json").read_text(encoding="utf-8"))[str(case["id"])]
    assert demo.facts(demo.run(case)) == want


@pytest.mark.parametrize("case", demo.CASES, ids=lambda c: c["scenario"])
def test_truth_is_printed_only_on_request(case, capsys):
    demo.show(case, reveal=False)
    hidden = capsys.readouterr().out
    assert "Truth" not in hidden and "EVALUATION VIEW" not in hidden
    assert case["title"] not in hidden and case["scenario"] not in hidden
    demo.show(case, reveal=True)
    shown = capsys.readouterr().out
    assert shown.startswith(hidden)  # the diagnosis itself does not change
    assert "Truth" in shown[len(hidden):].split("EVALUATION VIEW", 1)[1]


def test_demo_seeds_are_reserved_for_demonstrations():
    assert all(c["seed"] >= 900_000 for c in demo.CASES)
