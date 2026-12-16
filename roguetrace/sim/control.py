"""Control state the OLT broadcasts for a window, derived from the test action.

Every ONU (including the rogue) can see this: the bandwidth map, silent
windows, grant pauses and disable commands are all sent downstream.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .actions import Action, DisableGroup, PassiveObserve, PauseGrants, SilentWindow, SlotReassignment


@dataclass(frozen=True)
class ControlState:
    """What the OLT tells the PON for one window.

    order:     the full slot sequence (all ONU ids), before removing ungranted ones.
    granted:   ONUs that actually receive a grant, in slot order.
    gap_after: granted ONUs whose slot is followed by an idle guard gap.
    disabled:  ONUs commanded to disable (laser off).
    paused:    ONUs that are enabled but receive no grant.
    silent:    True if nobody is granted (silent window).
    """

    order: tuple[int, ...]
    granted: tuple[int, ...]
    gap_after: frozenset[int]
    disabled: frozenset[int]
    paused: frozenset[int]
    silent: bool


def control_state(action: Action, n_onus: int) -> ControlState:
    default_order = tuple(range(1, n_onus + 1))
    order = default_order
    gap_after: frozenset[int] = frozenset()
    disabled: frozenset[int] = frozenset()
    paused: frozenset[int] = frozenset()
    silent = False

    if isinstance(action, PassiveObserve):
        pass
    elif isinstance(action, SilentWindow):
        silent = True
    elif isinstance(action, SlotReassignment):
        if sorted(action.order) != list(default_order):
            raise ValueError(f"order must be a permutation of 1..{n_onus}")
        order = action.order
        gap_after = action.gap_after
    elif isinstance(action, PauseGrants):
        paused = action.group
    elif isinstance(action, DisableGroup):
        disabled = action.group
    else:
        raise TypeError(f"unknown action {action!r}")

    for g in (paused, disabled):
        if any(not 1 <= o <= n_onus for o in g):
            raise ValueError("group contains an ONU id out of range")

    if silent:
        granted: tuple[int, ...] = ()
    else:
        granted = tuple(o for o in order if o not in disabled and o not in paused)
    return ControlState(
        order=order,
        granted=granted,
        gap_after=gap_after & frozenset(granted),
        disabled=disabled,
        paused=paused,
        silent=silent,
    )


@dataclass(frozen=True)
class WindowContext:
    """Everything a rogue behaviour may react to before deciding to emit.

    window:          absolute window index since the simulator started.
    action:          the test action in force.
    action_index:    0-based count of actions run so far.
    window_in_action: 0 on the first window of an action (the command broadcast).
    control:         broadcast control state for this window.
    previous:        control state of the previous window (None at window 0).
    rng:             a seeded per-window Generator reserved for the behaviour's
                     own randomness. Unused by the V1 behaviours.
                     Created on first use only.
    """

    window: int
    action: Action
    action_index: int
    window_in_action: int
    control: ControlState
    previous: ControlState | None
    seed: tuple[int, ...] = ()

    # Stream id for behaviour randomness; distinct from the simulator's streams.
    BEHAVIOUR_STREAM = 3

    @cached_property
    def rng(self) -> np.random.Generator:
        return np.random.default_rng([*self.seed, self.BEHAVIOUR_STREAM, self.window])

    @property
    def control_changed(self) -> bool:
        return self.previous is None or self.previous != self.control
