"""Probe-aware rogue behaviours (attacker levels A1 to A5).

A probe-aware rogue watches the control state the OLT broadcasts and changes
when it emits so that tests mislead the investigator. The levels follow the
evaluation plan ("RogueTrace: probe-aware attackers and evaluation plan"):

    A1 QUIET      goes quiet during any probe, and for ``hold`` windows after it.
    A2 FRAMER     goes quiet only when a disable or pause targets a group that
                  does not contain it, so that group looks guilty. When its own
                  group is targeted it behaves normally (and obeys if obedient).
    A2b FRAMER_B  framer that also ignores disable commands, so its own group
                  keeps showing errors and looks innocent. Built with
                  ``obeys_disable=False`` by :func:`generate_probe_aware_scenario`.
    A3 MIMIC      lands its emissions on a victim ONU's burst (``target_onu``)
                  and goes quiet whenever the victim is not granted, so taking
                  the victim off the air seems to remove the errors.
    A4 LOW_SLOW   drops its activity rate to ``d_min`` while reacting, so bad
                  windows sit close to the noise rate.

    A5 SCAPEGOAT  aimed at V1.2's victim-location evidence: never spoils the
                  bursts of one innocent ONU (``target_onu``), spoils its own
                  now and then instead, and goes quiet whenever that innocent
                  ONU has no grant, so the innocent ONU looks like the source
                  and the confirmation test agrees.

A0 (naive) is the existing set of scenario kinds and needs nothing here.

Reaction model. A *probe* is any control state other than plain passive
operation: a silent window, paused or disabled ONUs, or a slot order or guard
gap different from the default. On the first window of each probe action the
rogue notices it with probability ``p_det`` (its own seeded stream,
``ctx.rng``). Once noticed it starts reacting ``latency`` windows later, keeps
reacting while that probe lasts, and for ``hold`` windows after the control
state returns to passive. A new probe action is noticed afresh.

The base activity process is stepped every window whatever the reaction, so
the underlying activity timeline stays the same across strategies (common
random numbers); the reaction only masks or thins it.

GUESS: all of this, including which signals the rogue can see (the simulator
assumes it sees disables aimed at other ONUs), is an attacker model chosen for
the evaluation, not measured behaviour.

This module is an adversarial stress test. Nothing in the default evaluation
or in :func:`roguetrace.sim.generate_scenario` uses it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, ClassVar

import numpy as np

from .activity import ActivitySpec, RandomIntermittent, activity_from_dict, register_activity
from .scenario import DUTY_RANGE, EmissionMode, RogueSpec, Scenario

if TYPE_CHECKING:
    from .control import ControlState, WindowContext


class ProbeAwareLevel(str, Enum):
    QUIET = "quiet"  # A1
    FRAMER = "framer"  # A2
    FRAMER_B = "framer_b"  # A2b
    MIMIC = "mimic"  # A3
    LOW_SLOW = "low_slow"  # A4
    SCAPEGOAT = "scapegoat"  # A5

    @property
    def code(self) -> str:
        return {"quiet": "A1", "framer": "A2", "framer_b": "A2b", "mimic": "A3", "low_slow": "A4", "scapegoat": "A5"}[self.value]


def is_probe(control: "ControlState") -> bool:
    """True if the broadcast control state differs from plain passive operation."""
    return (
        control.silent
        or bool(control.disabled)
        or bool(control.paused)
        or bool(control.gap_after)
        or control.order != tuple(range(1, len(control.order) + 1))
    )


def _check_prob(name: str, v: float) -> None:
    if not 0.0 <= v <= 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {v}")


@register_activity
@dataclass(frozen=True)
class ProbeAware:
    """Wrap a base activity pattern with a probe-aware reaction.

    onu:        the rogue's own ONU id (needed to tell "my group" from "another group").
    target_onu: the victim for MIMIC (must match ``RogueSpec.target_onu``).
    d_min:      activity rate while reacting, for LOW_SLOW.
    """

    base: ActivitySpec
    level: ProbeAwareLevel
    onu: int
    p_det: float = 1.0
    latency: int = 0
    hold: int = 0
    d_min: float = 0.05
    target_onu: int | None = None
    kind: ClassVar[str] = "probe_aware"

    def __post_init__(self) -> None:
        if isinstance(self.base, dict):
            object.__setattr__(self, "base", activity_from_dict(self.base))
        object.__setattr__(self, "level", ProbeAwareLevel(self.level))
        _check_prob("p_det", self.p_det)
        _check_prob("d_min", self.d_min)
        if self.latency < 0 or self.hold < 0:
            raise ValueError("latency and hold must be >= 0")
        if self.level in (ProbeAwareLevel.MIMIC, ProbeAwareLevel.SCAPEGOAT) and self.target_onu is None:
            raise ValueError(f"{self.level.name} needs a target_onu")

    def process(self) -> "_ProbeAwareProcess":
        return _ProbeAwareProcess(self, self.base.process())

    @property
    def duty(self) -> float:
        """Long-run duty with no probing (reactions only lower it)."""
        return self.base.duty

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "base": self.base.to_dict(),
            "level": self.level.value,
            "onu": self.onu,
            "p_det": self.p_det,
            "latency": self.latency,
            "hold": self.hold,
            "d_min": self.d_min,
            "target_onu": self.target_onu,
        }


class _ProbeAwareProcess:
    def __init__(self, spec: ProbeAware, base):
        self.spec = spec
        self.base = base
        self._noticed_action: int | None = None  # action index of the probe it noticed
        self._react_from = 0  # first window the reaction may start
        self._hold_left = 0
        # Snapshot fields for the truth log.
        self.noticed = False
        self.reacting = False
        self.suppressed = False

    def step(self, u: float, ctx: "WindowContext | None" = None) -> bool:
        active = self.base.step(u, ctx)
        self.noticed = self.reacting = self.suppressed = False
        if ctx is None:
            return active
        s = self.spec
        probe = is_probe(ctx.control)

        if probe and ctx.window_in_action == 0 and ctx.action_index != self._noticed_action:
            if s.p_det >= 1.0 or ctx.rng.random() < s.p_det:
                self._noticed_action = ctx.action_index
                self._react_from = ctx.window + s.latency
                self.noticed = True

        aware_now = probe and self._noticed_action == ctx.action_index
        if aware_now:
            self._hold_left = s.hold
            self.reacting = ctx.window >= self._react_from
        elif self._hold_left > 0:
            self._hold_left -= 1
            self.reacting = True

        if self.reacting:
            new = self._react(active, ctx)
            self.suppressed = active and not new
            active = new
        return active

    def _react(self, active: bool, ctx: "WindowContext") -> bool:
        s, c = self.spec, ctx.control
        lv = s.level
        if lv is ProbeAwareLevel.QUIET:
            return False
        if lv in (ProbeAwareLevel.FRAMER, ProbeAwareLevel.FRAMER_B):
            targeted = c.disabled | c.paused
            if targeted and s.onu in targeted:
                return active  # own group: behave normally (obedience is up to RogueSpec)
            return False  # another group, a silent window or a slot move: hide
        if lv in (ProbeAwareLevel.MIMIC, ProbeAwareLevel.SCAPEGOAT):
            return active and s.target_onu in c.granted
        if lv is ProbeAwareLevel.LOW_SLOW:
            # Thin the base activity to a rate of d_min, using the behaviour stream.
            keep = s.d_min / s.base.duty if s.base.duty > 0 else 0.0
            return active and (keep >= 1.0 or float(ctx.rng.random()) < keep)
        raise AssertionError(lv)

    def truth_state(self) -> dict[str, Any]:
        return {
            "level": self.spec.level.code,
            "noticed": self.noticed,
            "reacting": self.reacting,
            "suppressed": self.suppressed,
        }


# GUESS: default reaction parameters for the evaluation grid.
DEFAULT_P_DET = (0.5, 0.9, 1.0)
DEFAULT_LATENCY = 0
LOW_SLOW_D_MIN = 0.05


def generate_probe_aware_scenario(
    level: ProbeAwareLevel | str,
    seed: int,
    *,
    n_onus: int = 16,
    p_det: float = 1.0,
    latency: int = DEFAULT_LATENCY,
    hold: int = 8,
    d_min: float = LOW_SLOW_D_MIN,
    eps: float = 0.05,
    q: float = 0.9,
    window_s: float = 1.0,
) -> Scenario:
    """Draw one reproducible probe-aware scenario.

    The rogue is out-of-slot with a random-intermittent base rate drawn from
    the same range as the naive scenarios. ``hold`` defaults to 8 windows
    (GUESS: about two test lengths). The same (level, seed, n_onus) gives the
    same rogue identity, base rate and victim whatever the reaction
    parameters, so a p_det sweep changes only the reaction.
    """
    level = ProbeAwareLevel(level)
    rng = np.random.default_rng([seed, n_onus, 1000 + list(ProbeAwareLevel).index(level)])
    onu = int(rng.integers(n_onus)) + 1
    d = float(rng.uniform(*DUTY_RANGE))
    victim = int(rng.integers(n_onus - 1)) + 1
    victim = victim + 1 if victim >= onu else victim
    target = victim if level in (ProbeAwareLevel.MIMIC, ProbeAwareLevel.SCAPEGOAT) else None
    activity = ProbeAware(
        base=RandomIntermittent(d),
        level=level,
        onu=onu,
        p_det=p_det,
        latency=latency,
        hold=hold,
        d_min=min(d_min, d),
        target_onu=target,
    )
    rogue = RogueSpec(
        onu=onu,
        activity=activity,
        mode=EmissionMode.OUT_OF_SLOT,
        obeys_disable=level is not ProbeAwareLevel.FRAMER_B,
        target_onu=target if level is ProbeAwareLevel.MIMIC else None,
        scapegoat=target if level is ProbeAwareLevel.SCAPEGOAT else None,
    )
    kind = f"probe_aware_{level.value}"
    return Scenario(
        name=f"{kind}-n{n_onus}-s{seed}-p{p_det:g}-L{latency}-h{hold}",
        kind=kind,
        seed=seed,
        n_onus=n_onus,
        rogue=rogue,
        eps=eps,
        q=q,
        window_s=window_s,
    )
