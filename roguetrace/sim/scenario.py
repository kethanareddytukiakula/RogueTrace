"""Scenarios: the hidden ground truth of one simulated PON, and a seeded generator.

A scenario says which ONU (if any) is rogue, how and when it misbehaves, and
which ordinary faults are present. Detection and planning code must never read
it; they see only the observations the simulator returns.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Iterable

import numpy as np

from .activity import (
    ActivitySpec,
    Bursty,
    Continuous,
    Periodic,
    RandomIntermittent,
    activity_from_dict,
)


class EmissionMode(str, Enum):
    """How a rogue's stray light lands on the upstream timeline.

    ALWAYS_ON:   laser stuck on. While active it corrupts every granted burst
                 and is visible in any idle period. Needs no grant.
    OUT_OF_SLOT: emits at a time unrelated to its own grant. While active it
                 corrupts one other ONU's burst (uniformly chosen), or shows as
                 idle light when nothing is granted. Needs no grant.
    GRANT_TIED:  overruns its own grant (for example a late laser turn-off), so
                 it only misbehaves when it is granted, and the damage lands on
                 whatever follows its slot: the next ONU's burst, or idle light
                 when a guard gap or the end of the map follows.
    """

    ALWAYS_ON = "always_on"
    OUT_OF_SLOT = "out_of_slot"
    GRANT_TIED = "grant_tied"

    @property
    def needs_grant(self) -> bool:
        return self is EmissionMode.GRANT_TIED


class FaultLocation(str, Enum):
    """Where an ordinary (non-rogue) optical fault sits.

    FEEDER: shared fibre between splitter and OLT. Errors land on any burst.
    DROP:   one ONU's own drop fibre or connector. Errors land only on that
            ONU's bursts. Disabling that ONU removes them, so it can look like
            a rogue in disable tests; it emits no light, so silent windows stay
            dark.
    """

    FEEDER = "feeder"
    DROP = "drop"


@dataclass(frozen=True)
class RogueSpec:
    """The rogue ONU and how it behaves.

    target_onu: for OUT_OF_SLOT emissions, the ONU whose burst it lands on
                when that ONU is granted (slot mimicry: errors appear in the
                victim's slot). None means a uniformly random other burst.
    """

    onu: int
    activity: ActivitySpec
    mode: EmissionMode = EmissionMode.OUT_OF_SLOT
    obeys_disable: bool = True
    target_onu: int | None = None

    def __post_init__(self) -> None:
        if self.target_onu is not None and self.target_onu == self.onu:
            raise ValueError("target_onu must differ from the rogue itself")

    def to_dict(self) -> dict[str, Any]:
        return {
            "onu": self.onu,
            "activity": self.activity.to_dict(),
            "mode": self.mode.value,
            "obeys_disable": self.obeys_disable,
            "target_onu": self.target_onu,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RogueSpec":
        return cls(
            onu=int(d["onu"]),
            activity=activity_from_dict(d["activity"]),
            mode=EmissionMode(d["mode"]),
            obeys_disable=bool(d["obeys_disable"]),
            target_onu=None if d.get("target_onu") is None else int(d["target_onu"]),
        )


@dataclass(frozen=True)
class FibreFault:
    """An ordinary fault that causes bit errors but emits no light.

    While its activity is on, each window errors with probability ``error_prob``.
    """

    location: FaultLocation
    error_prob: float
    activity: ActivitySpec = field(default_factory=Continuous)
    onu: int | None = None  # required for DROP faults

    def __post_init__(self) -> None:
        if not 0.0 <= self.error_prob <= 1.0:
            raise ValueError("error_prob must be in [0, 1]")
        if self.location is FaultLocation.DROP and self.onu is None:
            raise ValueError("a DROP fault needs an onu")
        if self.location is FaultLocation.FEEDER and self.onu is not None:
            raise ValueError("a FEEDER fault has no onu")

    def to_dict(self) -> dict[str, Any]:
        return {
            "location": self.location.value,
            "error_prob": self.error_prob,
            "activity": self.activity.to_dict(),
            "onu": self.onu,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FibreFault":
        return cls(
            location=FaultLocation(d["location"]),
            error_prob=float(d["error_prob"]),
            activity=activity_from_dict(d["activity"]),
            onu=None if d.get("onu") is None else int(d["onu"]),
        )


@dataclass(frozen=True)
class Scenario:
    """Hidden ground truth plus the physical-layer parameters of one run.

    eps:      chance that a window shows a spurious error with no fault present
              (background bit errors, measurement noise).
    q:        chance that an active rogue emission in a window is detected.
    window_s: length of one observation window in seconds (used for time and
              disruption accounting only).
    """

    name: str
    kind: str
    seed: int
    n_onus: int
    rogue: RogueSpec | None = None
    faults: tuple[FibreFault, ...] = ()
    eps: float = 0.05
    q: float = 0.9
    window_s: float = 1.0

    def __post_init__(self) -> None:
        if self.n_onus < 2:
            raise ValueError("need at least 2 ONUs")
        if not 0.0 <= self.eps < 1.0:
            raise ValueError("eps must be in [0, 1)")
        if not 0.0 <= self.q <= 1.0:
            raise ValueError("q must be in [0, 1]")
        if self.window_s <= 0:
            raise ValueError("window_s must be positive")
        if self.rogue is not None:
            if not 1 <= self.rogue.onu <= self.n_onus:
                raise ValueError("rogue onu out of range")
            t = self.rogue.target_onu
            if t is not None and not 1 <= t <= self.n_onus:
                raise ValueError("rogue target_onu out of range")
        for f in self.faults:
            if f.onu is not None and not 1 <= f.onu <= self.n_onus:
                raise ValueError("fault onu out of range")

    @property
    def rogue_onu(self) -> int | None:
        return None if self.rogue is None else self.rogue.onu

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "seed": self.seed,
            "n_onus": self.n_onus,
            "rogue": None if self.rogue is None else self.rogue.to_dict(),
            "faults": [f.to_dict() for f in self.faults],
            "eps": self.eps,
            "q": self.q,
            "window_s": self.window_s,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Scenario":
        return cls(
            name=d["name"],
            kind=d["kind"],
            seed=int(d["seed"]),
            n_onus=int(d["n_onus"]),
            rogue=None if d["rogue"] is None else RogueSpec.from_dict(d["rogue"]),
            faults=tuple(FibreFault.from_dict(f) for f in d["faults"]),
            eps=float(d["eps"]),
            q=float(d["q"]),
            window_s=float(d["window_s"]),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, s: str) -> "Scenario":
        return cls.from_dict(json.loads(s))


class ScenarioKind(str, Enum):
    CONTINUOUS = "continuous"
    PERIODIC = "periodic"
    RANDOM_INTERMITTENT = "random_intermittent"
    BURSTY = "bursty"
    NON_OBEDIENT = "non_obedient"
    FIBRE_FAULT = "fibre_fault"
    NO_ROGUE = "no_rogue"


ROGUE_KINDS = (
    ScenarioKind.CONTINUOUS,
    ScenarioKind.PERIODIC,
    ScenarioKind.RANDOM_INTERMITTENT,
    ScenarioKind.BURSTY,
    ScenarioKind.NON_OBEDIENT,
)
NEGATIVE_KINDS = (ScenarioKind.FIBRE_FAULT, ScenarioKind.NO_ROGUE)
ALL_KINDS = ROGUE_KINDS + NEGATIVE_KINDS

# Parameter ranges for randomly drawn scenarios. GUESS: none of these come from
# measured data; they were chosen to give a spread of easy and hard cases and
# should be revisited with a PON expert.
DUTY_RANGE = (0.1, 0.6)
PERIOD_RANGE = (4, 20)  # windows
BURST_LENGTH_RANGE = (2.0, 10.0)  # mean windows per burst
BURSTY_DUTY_RANGE = (0.1, 0.4)
FAULT_ERROR_RANGE = (0.3, 0.9)
_INTERMITTENT_MODES = (EmissionMode.OUT_OF_SLOT, EmissionMode.GRANT_TIED)


def generate_scenario(
    kind: ScenarioKind | str,
    seed: int,
    *,
    n_onus: int = 16,
    eps: float = 0.05,
    q: float = 0.9,
    window_s: float = 1.0,
    mode: EmissionMode | str | None = None,
) -> Scenario:
    """Draw one reproducible scenario of the given kind.

    The same (kind, seed, n_onus) always gives the same scenario. ``mode``
    fixes the rogue's emission mode; by default intermittent kinds pick
    OUT_OF_SLOT or GRANT_TIED at random, continuous uses ALWAYS_ON and
    non-obedient uses OUT_OF_SLOT (a grant-tied rogue stops anyway once the OLT
    withdraws its grants, so disobedience would not show).
    """
    kind = ScenarioKind(kind)
    mode = None if mode is None else EmissionMode(mode)
    rng = np.random.default_rng([seed, n_onus, ALL_KINDS.index(kind)])

    def pick_mode(default: EmissionMode | None = None) -> EmissionMode:
        if mode is not None:
            return mode
        if default is not None:
            return default
        return _INTERMITTENT_MODES[int(rng.integers(len(_INTERMITTENT_MODES)))]

    rogue: RogueSpec | None = None
    faults: tuple[FibreFault, ...] = ()
    onu = int(rng.integers(n_onus)) + 1  # ONU ids are 1..N

    if kind is ScenarioKind.CONTINUOUS:
        rogue = RogueSpec(onu, Continuous(), pick_mode(EmissionMode.ALWAYS_ON))
    elif kind is ScenarioKind.PERIODIC:
        period = int(rng.integers(PERIOD_RANGE[0], PERIOD_RANGE[1] + 1))
        on = int(rng.integers(1, max(1, period // 2) + 1))
        phase = int(rng.integers(period))
        rogue = RogueSpec(onu, Periodic(period, on, phase), pick_mode())
    elif kind is ScenarioKind.RANDOM_INTERMITTENT:
        d = float(rng.uniform(*DUTY_RANGE))
        rogue = RogueSpec(onu, RandomIntermittent(d), pick_mode())
    elif kind is ScenarioKind.BURSTY:
        duty = float(rng.uniform(*BURSTY_DUTY_RANGE))
        length = float(rng.uniform(*BURST_LENGTH_RANGE))
        rogue = RogueSpec(onu, Bursty.from_duty(duty, length), pick_mode())
    elif kind is ScenarioKind.NON_OBEDIENT:
        d = float(rng.uniform(*DUTY_RANGE))
        rogue = RogueSpec(onu, RandomIntermittent(d), pick_mode(EmissionMode.OUT_OF_SLOT), obeys_disable=False)
    elif kind is ScenarioKind.FIBRE_FAULT:
        location = FaultLocation.DROP if rng.random() < 0.5 else FaultLocation.FEEDER
        err = float(rng.uniform(*FAULT_ERROR_RANGE))
        d = float(rng.uniform(*DUTY_RANGE))
        faults = (
            FibreFault(
                location=location,
                error_prob=err,
                activity=RandomIntermittent(d),
                onu=onu if location is FaultLocation.DROP else None,
            ),
        )
    # NO_ROGUE: nothing to add.

    return Scenario(
        name=f"{kind.value}-n{n_onus}-s{seed}",
        kind=kind.value,
        seed=seed,
        n_onus=n_onus,
        rogue=rogue,
        faults=faults,
        eps=eps,
        q=q,
        window_s=window_s,
    )


def scenario_library(
    seeds: Iterable[int],
    kinds: Iterable[ScenarioKind | str] = ALL_KINDS,
    **kwargs: Any,
) -> list[Scenario]:
    """Every combination of kind and seed, in a stable order."""
    kinds = [ScenarioKind(k) for k in kinds]
    seeds = list(seeds)
    return [generate_scenario(k, s, **kwargs) for k in kinds for s in seeds]


def with_params(scenario: Scenario, **changes: Any) -> Scenario:
    """Copy a scenario with some fields changed (for model-mismatch studies)."""
    return replace(scenario, **changes)
