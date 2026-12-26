"""The result of one investigation, in the same shape for every method."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .environment import SimEnvironment, StepRecord

ROGUE = "rogue"              # an ONU is named
NO_ROGUE = "no_rogue"        # "no ONU is at fault" (e.g. fibre fault or noise)
INCONCLUSIVE = "inconclusive"  # escalate to a person without naming an ONU


@dataclass
class Outcome:
    method: str
    verdict: str
    onu: int | None
    reason: str
    n_tests: int
    time_s: float
    disrupted_onu_s: float
    healthy_disrupted_onu_s: float
    confidence: float | None = None           # P(named ONU) at the end, RogueTrace only
    steps: list[StepRecord] = field(default_factory=list)
    # RogueTrace only: culprit distribution (ONU 1..N, then no rogue) before any test and after each.
    belief_history: list[list[float]] | None = None
    # RogueTrace V1.1 only: where the evidence points ("branch:i", "feeder" or "none") and its probability.
    location_hint: str | None = None
    location_prob: float | None = None
    # RogueTrace V1.2 only: P(cause) after every test (rogue 1..N, drop fibre 1..N,
    # feeder, nothing), the lowest model-fit statistic, and whether it raised a flag.
    cause_history: list[list[float]] | None = None
    mismatch_z: float | None = None
    mismatch_flag: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


def finish(env: SimEnvironment, method: str, verdict: str, onu: int | None, reason: str, **kw: Any) -> Outcome:
    if verdict not in (ROGUE, NO_ROGUE, INCONCLUSIVE):
        raise ValueError(f"unknown verdict {verdict!r}")
    if (verdict == ROGUE) != (onu is not None):
        raise ValueError("an ONU is named exactly when the verdict is 'rogue'")
    return Outcome(
        method=method,
        verdict=verdict,
        onu=onu,
        reason=reason,
        n_tests=env.tests_run,
        time_s=env.elapsed_s,
        disrupted_onu_s=env.disrupted_onu_s,
        healthy_disrupted_onu_s=env.healthy_disrupted_onu_s(),
        steps=list(env.steps),
        **kw,
    )
