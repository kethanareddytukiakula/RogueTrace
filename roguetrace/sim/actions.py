"""Test actions the OLT can take, each lasting a number of observation windows.

These follow Table 2 of the proposal. Whether a real OLT can perform each one
safely is still to be confirmed with a PON expert.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Union


def _group(onus: Iterable[int]) -> frozenset[int]:
    g = frozenset(int(o) for o in onus)
    if not g:
        raise ValueError("group must not be empty")
    return g


def _check_windows(windows: int) -> None:
    if windows < 1:
        raise ValueError("windows must be >= 1")


@dataclass(frozen=True)
class PassiveObserve:
    """Watch normal traffic. No disruption."""

    windows: int = 1

    def __post_init__(self) -> None:
        _check_windows(self.windows)


@dataclass(frozen=True)
class SilentWindow:
    """Grant nothing to anyone and measure light on the fibre.

    Shows that something transmits out of turn, not who. Every ONU loses
    upstream for the duration.
    """

    windows: int = 1

    def __post_init__(self) -> None:
        _check_windows(self.windows)


@dataclass(frozen=True)
class SlotReassignment:
    """Change the upstream slot order, and optionally leave idle guard gaps.

    ``order`` is a permutation of all ONU ids giving the slot sequence.
    ``gap_after`` lists ONUs whose slot is followed by an idle guard gap, so an
    overrun from that ONU shows as idle light instead of corrupting a neighbour.
    Faults tied to a device's own slot move with it. Treated as non-disruptive.
    """

    order: tuple[int, ...]
    gap_after: frozenset[int] = frozenset()
    windows: int = 1

    def __init__(self, order: Iterable[int], gap_after: Iterable[int] = (), windows: int = 1):
        object.__setattr__(self, "order", tuple(int(o) for o in order))
        object.__setattr__(self, "gap_after", frozenset(int(o) for o in gap_after))
        object.__setattr__(self, "windows", windows)
        _check_windows(windows)
        if len(set(self.order)) != len(self.order):
            raise ValueError("order must not repeat ONUs")
        if not self.gap_after <= set(self.order):
            raise ValueError("gap_after must be a subset of order")


@dataclass(frozen=True)
class PauseGrants:
    """Grant nothing to a group; they stay enabled and ranged.

    Removes faults triggered by the group's own transmissions. A rogue that
    emits regardless of grants is unaffected. The group loses upstream.
    """

    group: frozenset[int]
    windows: int = 1

    def __init__(self, group: Iterable[int], windows: int = 1):
        object.__setattr__(self, "group", _group(group))
        object.__setattr__(self, "windows", windows)
        _check_windows(windows)


@dataclass(frozen=True)
class DisableGroup:
    """Disable a group by serial number (laser off) for ``windows`` windows.

    An obedient rogue in the group goes fully dark. A non-obedient one keeps
    emitting if its emission does not depend on grants. The group loses service.
    """

    group: frozenset[int]
    windows: int = 1

    def __init__(self, group: Iterable[int], windows: int = 1):
        object.__setattr__(self, "group", _group(group))
        object.__setattr__(self, "windows", windows)
        _check_windows(windows)


Action = Union[PassiveObserve, SilentWindow, SlotReassignment, PauseGrants, DisableGroup]
