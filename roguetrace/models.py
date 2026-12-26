"""Explicit RogueTrace model versions.

Every RogueTrace run names the model it uses, so V1 results stay reproducible
while V1.1 changes are added stage by stage (see docs/v1.1-plan.md).

- ``"v1"``:   the V1.0.0 model exactly as merged in PR 1 (tag ``v1.0.0``):
              proposal hypotheses (ONU x d x obeys, plus "no rogue"),
              binomial disable/observe likelihood, greedy planner, tau = 0.95
              with confirmation.
- ``"v1.0.1"``: V1.0 with explicit tie-breaking. V1.0 broke exact and
              near-exact ties (planner scores, suspect probabilities) by
              last-bit rounding, which differs between machines. v1.0.1
              treats values within 1e-12 as tied and breaks ties by a fixed
              order. Its results (results/v1.0.1) are the baseline for V1.1.
- ``"v1.1"``: the V1.1 reliability model: v1.0.1 plus the stage changes
              listed in docs/v1.1-plan.md, behind this name only.

``COVERED_KINDS`` lists the scenario kinds whose fault mechanism the model's
hypotheses describe. It is used to split calibration results into
"mechanism covered" and "mechanism not covered". Covered does not mean the
likelihood is exact: periodic activity is deterministic and continuous
activity has d = 1 (the d grid stops at 0.9), so both only approximate the
independent-window binomial model. Random intermittent and no rogue are the
only kinds that match the V1 likelihood exactly.
"""

from __future__ import annotations

from dataclasses import dataclass

MODEL_V1 = "v1"
MODEL_V101 = "v1.0.1"
MODEL_V11 = "v1.1"
DEFAULT_MODEL = MODEL_V1


@dataclass(frozen=True)
class ModelSpec:
    name: str
    description: str
    covered_kinds: tuple[str, ...]
    stage: int  # last V1.1 stage whose changes this model contains (0 = none)
    tie_tol: float = 0.0  # 0 = V1.0 rounding-dependent tie-breaking; >0 = explicit (V1.0.1)


_V1_COVERED = ("continuous", "periodic", "random_intermittent", "non_obedient", "no_rogue")
# Stage 3 adds fibre-fault mechanisms; bursty activity (correlated windows) is still not covered.
_V11_COVERED = _V1_COVERED + ("fibre_fault",)

MODELS: dict[str, ModelSpec] = {
    MODEL_V1: ModelSpec(
        MODEL_V1,
        "V1.0.0 as merged in PR 1: proposal hypotheses and binomial disable/observe likelihood",
        _V1_COVERED,
        stage=0,
    ),
    MODEL_V101: ModelSpec(
        MODEL_V101,
        "V1.0 with explicit, platform-independent tie-breaking (scores within 1e-12 tie; "
        "lower ONU id / earlier candidate wins). Baseline for V1.1 Stage 3 onwards",
        _V1_COVERED,
        stage=0,
        tie_tol=1e-12,
    ),
    MODEL_V11: ModelSpec(
        MODEL_V11,
        "V1.1 reliability model: v1.0.1 plus Stage 3 (drop, feeder and grant-tied hypotheses; "
        "pause-grant and silent-window tests; 'ONU or its drop fibre' escalation)",
        _V11_COVERED,
        stage=3,
        tie_tol=1e-12,
    ),
}


def get_model(name: str) -> ModelSpec:
    try:
        return MODELS[name]
    except KeyError:
        raise ValueError(f"unknown RogueTrace model {name!r}; choose one of {sorted(MODELS)}") from None
