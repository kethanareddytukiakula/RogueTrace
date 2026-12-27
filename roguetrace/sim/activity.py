"""Activity patterns: in which observation windows a fault source misbehaves.

An activity spec is an immutable, serialisable description. Calling
``spec.process()`` returns a fresh stateful process whose ``step(u, ctx)`` is
called once per window, in window order, with one uniform draw ``u`` in [0, 1)
and a :class:`~roguetrace.sim.control.WindowContext` describing the control
state broadcast for that window (grant map, silent window, pauses, disables).

The draw comes from a per-window random stream, so for the built-in patterns
the activity timeline depends only on the seed, never on which tests are run.
They ignore ``ctx``. ``ctx`` is an extension point only: V1 has no
behaviour that reacts to the control state (probe-aware rogues are future
work, outside V1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

if TYPE_CHECKING:
    from .control import WindowContext


class ActivityProcess(Protocol):
    def step(self, u: float, ctx: "WindowContext | None" = None) -> bool:
        """Advance one window and return True if the source is active in it."""


class ActivitySpec(Protocol):
    kind: ClassVar[str]

    def process(self) -> ActivityProcess: ...

    @property
    def duty(self) -> float:
        """Long-run fraction of active windows."""

    def to_dict(self) -> dict[str, Any]: ...


def _check_prob(name: str, value: float, *, open_low: bool = False) -> None:
    low_ok = value > 0.0 if open_low else value >= 0.0
    if not (low_ok and value <= 1.0):
        raise ValueError(f"{name} must be in {'(0' if open_low else '[0'}, 1], got {value}")


class _Stateless:
    def __init__(self, fn):
        self._fn = fn
        self._w = 0

    def step(self, u: float, ctx: "WindowContext | None" = None) -> bool:
        active = self._fn(self._w, u)
        self._w += 1
        return active


@dataclass(frozen=True)
class Continuous:
    """Active in every window (for example a laser stuck on)."""

    kind: ClassVar[str] = "continuous"

    def process(self) -> ActivityProcess:
        return _Stateless(lambda w, u: True)

    @property
    def duty(self) -> float:
        return 1.0

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind}


@dataclass(frozen=True)
class Periodic:
    """Active for ``on_windows`` out of every ``period`` windows, shifted by ``phase``."""

    period: int
    on_windows: int
    phase: int = 0
    kind: ClassVar[str] = "periodic"

    def __post_init__(self) -> None:
        if self.period < 1:
            raise ValueError("period must be >= 1")
        if not 1 <= self.on_windows <= self.period:
            raise ValueError("on_windows must be in [1, period]")
        if not 0 <= self.phase < self.period:
            raise ValueError("phase must be in [0, period)")

    def process(self) -> ActivityProcess:
        p, on, ph = self.period, self.on_windows, self.phase
        return _Stateless(lambda w, u: (w + ph) % p < on)

    @property
    def duty(self) -> float:
        return self.on_windows / self.period

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "period": self.period, "on_windows": self.on_windows, "phase": self.phase}


@dataclass(frozen=True)
class RandomIntermittent:
    """Active independently in each window with probability ``d``.

    This is the model the proposal's likelihood formula assumes.
    """

    d: float
    kind: ClassVar[str] = "random_intermittent"

    def __post_init__(self) -> None:
        _check_prob("d", self.d)

    def process(self) -> ActivityProcess:
        d = self.d
        return _Stateless(lambda w, u: u < d)

    @property
    def duty(self) -> float:
        return self.d

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "d": self.d}


@dataclass
class _GilbertProcess:
    p_enter: float
    p_exit: float
    on: bool

    def step(self, u: float, ctx: "WindowContext | None" = None) -> bool:
        if self.on:
            self.on = u >= self.p_exit
        else:
            self.on = u < self.p_enter
        return self.on


@dataclass(frozen=True)
class Bursty:
    """Two-state (Gilbert) Markov chain: bursts of activity separated by quiet spells.

    ``p_enter`` is the chance an idle window is followed by an active one and
    ``p_exit`` the chance an active window is followed by an idle one. Mean
    burst length is ``1 / p_exit`` windows. Successive windows are correlated,
    which breaks the independent-window assumption on purpose.
    """

    p_enter: float
    p_exit: float
    start_on: bool = False
    kind: ClassVar[str] = "bursty"

    def __post_init__(self) -> None:
        _check_prob("p_enter", self.p_enter, open_low=True)
        _check_prob("p_exit", self.p_exit, open_low=True)

    @classmethod
    def from_duty(cls, duty: float, mean_burst: float, start_on: bool = False) -> "Bursty":
        """Build a chain with a given long-run duty cycle and mean burst length (windows)."""
        if not 0.0 < duty < 1.0:
            raise ValueError("duty must be in (0, 1)")
        if mean_burst < 1.0:
            raise ValueError("mean_burst must be >= 1 window")
        p_exit = 1.0 / mean_burst
        p_enter = duty * p_exit / (1.0 - duty)
        if p_enter > 1.0:
            raise ValueError("duty too high for this burst length")
        return cls(p_enter=p_enter, p_exit=p_exit, start_on=start_on)

    def process(self) -> ActivityProcess:
        return _GilbertProcess(self.p_enter, self.p_exit, self.start_on)

    @property
    def duty(self) -> float:
        return self.p_enter / (self.p_enter + self.p_exit)

    @property
    def mean_burst(self) -> float:
        return 1.0 / self.p_exit

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "p_enter": self.p_enter, "p_exit": self.p_exit, "start_on": self.start_on}


class _WeibullProcess:
    """Alternating ON / OFF spells with Weibull lengths, one uniform per window.

    A uniform is consumed at every window; it sets the length of a new spell
    only in the window where the previous spell has run out."""

    def __init__(self, on_scale: float, off_scale: float, shape: float):
        self._scale = {True: on_scale, False: off_scale}
        self._shape = shape
        self._on = True  # flipped to OFF on the first window
        self._left = 0

    def step(self, u: float, ctx: "WindowContext | None" = None) -> bool:
        if self._left <= 0:
            self._on = not self._on
            length = self._scale[self._on] * (-math.log(max(1.0 - u, 1e-300))) ** (1.0 / self._shape)
            self._left = max(1, math.ceil(length))
        self._left -= 1
        return self._on


@dataclass(frozen=True)
class HeavyTailBursty:
    """Bursts and quiet spells with Weibull-distributed lengths (V1.2).

    ``shape`` < 1 gives heavy tails (a few very long spells), > 1 gives nearly
    regular spells. This is deliberately NOT a Markov chain: it is held out
    from the V1.2 inference model to check how that model copes with burst
    families it was not built for. ``duty`` is nominal: lengths are rounded up
    to whole windows, so the realised duty differs slightly.
    """

    nominal_duty: float
    mean_burst: float
    shape: float = 0.6
    kind: ClassVar[str] = "heavy_tail_bursty"

    def __post_init__(self) -> None:
        if not 0.0 < self.nominal_duty < 1.0 or self.mean_burst < 1.0 or self.shape <= 0:
            raise ValueError("need 0 < nominal_duty < 1, mean_burst >= 1 and shape > 0")

    def process(self) -> ActivityProcess:
        g = math.gamma(1.0 + 1.0 / self.shape)
        off = self.mean_burst * (1.0 - self.nominal_duty) / self.nominal_duty
        return _WeibullProcess(self.mean_burst / g, off / g, self.shape)

    @property
    def duty(self) -> float:
        return self.nominal_duty

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "nominal_duty": self.nominal_duty, "mean_burst": self.mean_burst, "shape": self.shape}


_REGISTRY: dict[str, type] = {c.kind: c for c in (Continuous, Periodic, RandomIntermittent, Bursty, HeavyTailBursty)}


def register_activity(cls: type) -> type:
    """Register a custom activity spec class (with a ``kind`` and ``to_dict``) for ``activity_from_dict``."""
    _REGISTRY[cls.kind] = cls
    return cls


def activity_from_dict(data: dict[str, Any]) -> ActivitySpec:
    data = dict(data)
    kind = data.pop("kind")
    try:
        cls = _REGISTRY[kind]
    except KeyError:
        raise ValueError(f"unknown activity kind {kind!r}") from None
    return cls(**data)
