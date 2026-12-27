"""Scenario suite for the V1.2 evaluation.

:func:`roguetrace.sim.generate_scenario` is unchanged, so V1 results stay
reproducible. This module adds the finer fault types the full evaluation
needs: grant-tied rogues as their own type, partial compliance, noisy links,
compound faults, held-out burst families and deliberate model mismatch. As in
V1, every parameter range is a GUESS and nothing comes from a real network.
"""

from __future__ import annotations

import zlib
from typing import Callable

import numpy as np

from .activity import Bursty, Continuous, HeavyTailBursty, Periodic, RandomIntermittent
from .probe_aware import ProbeAwareLevel, generate_probe_aware_scenario
from .scenario import (
    BURST_LENGTH_RANGE,
    BURSTY_DUTY_RANGE,
    DUTY_RANGE,
    FAULT_ERROR_RANGE,
    PERIOD_RANGE,
    EmissionMode,
    FaultLocation,
    FibreFault,
    RogueSpec,
    Scenario,
)

Rng = np.random.Generator


def _periodic(rng: Rng) -> Periodic:
    period = int(rng.integers(PERIOD_RANGE[0], PERIOD_RANGE[1] + 1))
    return Periodic(period, int(rng.integers(1, max(1, period // 2) + 1)), int(rng.integers(period)))


def _random(rng: Rng) -> RandomIntermittent:
    return RandomIntermittent(float(rng.uniform(*DUTY_RANGE)))


def _bursty(rng: Rng) -> Bursty:
    return Bursty.from_duty(float(rng.uniform(*BURSTY_DUTY_RANGE)), float(rng.uniform(*BURST_LENGTH_RANGE)))


def _heavy(rng: Rng) -> HeavyTailBursty:
    return HeavyTailBursty(float(rng.uniform(*BURSTY_DUTY_RANGE)), float(rng.uniform(*BURST_LENGTH_RANGE)))


def _any_activity(rng: Rng):
    return (_periodic, _random, _bursty)[int(rng.integers(3))](rng)


def _rogue(activity: Callable[[Rng], object], mode: EmissionMode, **kw) -> Callable[[Rng, int], dict]:
    def build(rng: Rng, n: int) -> dict:
        return {"rogue": RogueSpec(int(rng.integers(n)) + 1, activity(rng), mode, **kw)}
    return build


def _fault(location: FaultLocation, activity: Callable[[Rng], object] = _random) -> Callable[[Rng, int], dict]:
    def build(rng: Rng, n: int) -> dict:
        onu = int(rng.integers(n)) + 1 if location is FaultLocation.DROP else None
        return {"faults": (FibreFault(location, float(rng.uniform(*FAULT_ERROR_RANGE)), activity(rng), onu),)}
    return build


def _compound(rng: Rng, n: int) -> dict:
    a, b = rng.choice(n, 2, replace=False)
    return {"rogue": RogueSpec(int(a) + 1, _random(rng), EmissionMode.OUT_OF_SLOT),
            "faults": (FibreFault(FaultLocation.DROP, float(rng.uniform(*FAULT_ERROR_RANGE)), _random(rng), int(b) + 1),)}


def _with(build: Callable[[Rng, int], dict], **changes) -> Callable[[Rng, int], dict]:
    return lambda rng, n: {**build(rng, n), **changes}


OUT = EmissionMode.OUT_OF_SLOT

# The model has a hypothesis for the mechanism of each of these.
CORE: dict[str, Callable[[Rng, int], dict]] = {
    "continuous": _rogue(lambda r: Continuous(), EmissionMode.ALWAYS_ON),
    "periodic": _rogue(_periodic, OUT),
    "random_intermittent": _rogue(_random, OUT),
    "bursty": _rogue(_bursty, OUT),
    "grant_tied": _rogue(_any_activity, EmissionMode.GRANT_TIED),
    "partly_obedient": _rogue(_random, OUT, disable_compliance=0.5),
    "non_obedient": _rogue(_random, OUT, obeys_disable=False),
    "drop_fault": _fault(FaultLocation.DROP),
    "feeder_fault": _fault(FaultLocation.FEEDER),
    "no_rogue": lambda rng, n: {},
}
# Something in each of these contradicts the model on purpose.
MISMATCH: dict[str, Callable[[Rng, int], dict]] = {
    "noisy_rogue": _with(_rogue(_random, OUT), eps=0.10, q=0.7),        # more noise, weaker detection
    "noisy_link": lambda rng, n: {"eps": float(rng.uniform(0.12, 0.25))},  # ordinary degradation, no culprit
    "bursty_feeder": _fault(FaultLocation.FEEDER, _heavy),              # ordinary fault, unusual timing
    "heavy_tail_burst": _rogue(_heavy, OUT),                            # held-out burst family
    "skewed_victims": _rogue(_random, OUT, victim_skew=1.0),            # victims not uniform
    "light_traffic": _with(_rogue(_random, OUT), traffic_load=0.5),     # half the bursts missing
    "rogue_plus_drop": _compound,                                       # two faults at once
}
ATTACKERS = tuple(f"attack_{lv.value}" for lv in ProbeAwareLevel)
SUITE = tuple(CORE) + tuple(MISMATCH) + ATTACKERS


def suite_scenario(name: str, seed: int, n_onus: int = 16) -> Scenario:
    """The scenario for (name, seed, n_onus). Always the same one."""
    if name in ATTACKERS:
        return generate_probe_aware_scenario(name.removeprefix("attack_"), seed, n_onus=n_onus)
    build = CORE.get(name) or MISMATCH.get(name)
    if build is None:
        raise ValueError(f"unknown suite scenario {name!r}; choose one of {SUITE}")
    rng = np.random.default_rng([seed, n_onus, zlib.crc32(f"suite:{name}".encode())])
    return Scenario(name=f"suite-{name}-n{n_onus}-s{seed}", kind=name, seed=seed, n_onus=n_onus, **build(rng, n_onus))
