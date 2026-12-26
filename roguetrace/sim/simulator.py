"""Window-level PON simulator.

Time advances in observation windows. In each window the OLT applies the
control state of the current test action, the rogue (if any) decides whether
to emit, background noise and ordinary faults add errors, and the OLT records
which bursts arrived errored and whether light was seen while nothing was
granted. Callers see only those observations; the hidden truth is kept in a
separate log for scoring.

Randomness: every window draws a fixed number of uniforms from several
independent seeded streams (rogue activity, detection, noise, each fault).
The draws for window ``w`` are the same whatever actions are run, so two
identification strategies run on the same scenario and seed face exactly the
same rogue activity timeline and noise (common random numbers).
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np

from .actions import Action
from .control import ControlState, WindowContext, control_state
from .scenario import EmissionMode, FaultLocation, Scenario

_BLOCK = 256  # windows of uniforms generated at a time per stream

# Stream ids and the number of uniforms each uses per window.
_ACTIVITY, _DETECT, _NOISE, _FAULT0 = 0, 1, 2, 100  # 3 is WindowContext.BEHAVIOUR_STREAM
_COMPLY, _TRAFFIC = 4, 5  # V1.2 streams, drawn only when the scenario uses them
_COLS = {_ACTIVITY: 1, _DETECT: 2, _NOISE: 2}
_FAULT_COLS = 3


class _Uniforms:
    """Per-window uniform draws for one stream, generated in seeded blocks."""

    def __init__(self, seed: tuple[int, ...], stream: int, cols: int):
        self._seed = seed
        self._stream = stream
        self._cols = cols
        self._block_id = -1
        self._block: np.ndarray | None = None

    def row(self, w: int) -> np.ndarray:
        b = w // _BLOCK
        if b != self._block_id:
            rng = np.random.default_rng([*self._seed, self._stream, b])
            self._block = rng.random((_BLOCK, self._cols))
            self._block_id = b
        assert self._block is not None
        return self._block[w % _BLOCK]


def _pick(seq: tuple[int, ...] | list[int], u: float) -> int:
    return seq[min(int(u * len(seq)), len(seq) - 1)]


@dataclass(frozen=True)
class WindowObservation:
    """What the OLT measures in one window.

    granted:      ONUs that sent a burst, in slot order (with the default traffic
                  load of 1, every ONU that held a grant).
    errored_onus: ONUs whose upstream burst arrived with errors (the victims,
                  not necessarily the source).
    idle_light:   light detected while nothing was granted (silent window,
                  guard gap, or end of the bandwidth map).
    """

    window: int
    action_index: int
    granted: tuple[int, ...]
    errored_onus: frozenset[int]
    idle_light: bool

    @property
    def errored(self) -> bool:
        """True if the window shows any interference at all."""
        return bool(self.errored_onus) or self.idle_light


@dataclass(frozen=True)
class ActionResult:
    """Observable outcome of one test action. Contains no ground truth."""

    action: Action
    action_index: int
    start_window: int
    observations: tuple[WindowObservation, ...]
    window_s: float
    n_onus: int

    @property
    def windows(self) -> int:
        return len(self.observations)

    @property
    def errored_windows(self) -> int:
        return sum(o.errored for o in self.observations)

    @property
    def any_errored(self) -> bool:
        return any(o.errored for o in self.observations)

    @property
    def duration_s(self) -> float:
        return self.windows * self.window_s

    @property
    def disrupted_onu_s(self) -> float:
        """ONU-seconds without upstream service (all ONUs, healthy or not).

        Counted from the test action, not from the bursts seen: an ONU with a
        grant but no data to send (``Scenario.traffic_load`` < 1) is in service.
        """
        served = len(control_state(self.action, self.n_onus).granted)
        return (self.n_onus - served) * self.windows * self.window_s

    def error_counts_by_onu(self) -> np.ndarray:
        """Errored windows per ONU; entry i is ONU i + 1."""
        counts = np.zeros(self.n_onus, dtype=int)
        for o in self.observations:
            for v in o.errored_onus:
                counts[v - 1] += 1
        return counts


@dataclass(frozen=True)
class TruthRecord:
    """Hidden per-window truth. For scoring and debugging only."""

    window: int
    action_index: int
    rogue_active: bool
    rogue_emitted: bool
    rogue_detected: bool
    rogue_victims: frozenset[int]
    rogue_idle_light: bool
    noise_hit: bool
    fault_hits: frozenset[int]  # indexes into scenario.faults that caused an error
    healthy_disrupted_onu_s: float
    behaviour_state: dict[str, Any] = field(default_factory=dict)


class PonSimulator:
    """Simulate one PON scenario window by window.

    >>> from roguetrace.sim import generate_scenario, PonSimulator, DisableGroup
    >>> sim = PonSimulator(generate_scenario("random_intermittent", seed=1))
    >>> result = sim.run(DisableGroup({1, 2, 3, 4}, windows=5))
    >>> result.windows
    5
    """

    def __init__(self, scenario: Scenario, run_seed: int = 0):
        self.scenario = scenario
        self.run_seed = run_seed
        # Mix the scenario name in so different scenarios with the same seed
        # number do not share noise; the run seed gives repeat trials.
        seed = (scenario.seed, zlib.crc32(scenario.name.encode()), run_seed)
        self._seed = seed
        self._activity_u = _Uniforms(seed, _ACTIVITY, _COLS[_ACTIVITY])
        self._detect_u = _Uniforms(seed, _DETECT, _COLS[_DETECT])
        self._noise_u = _Uniforms(seed, _NOISE, _COLS[_NOISE])
        self._fault_u = [_Uniforms(seed, _FAULT0 + i, _FAULT_COLS) for i in range(len(scenario.faults))]
        self._rogue_proc = None if scenario.rogue is None else scenario.rogue.activity.process()
        self._fault_procs = [f.activity.process() for f in scenario.faults]
        self._comply_u = _Uniforms(seed, _COMPLY, 1)
        self._traffic_u = _Uniforms(seed, _TRAFFIC, scenario.n_onus)
        self._window = 0
        self._action_index = 0
        self._previous: ControlState | None = None
        self._truth: list[TruthRecord] = []

    # ------------------------------------------------------------------ public

    @property
    def n_onus(self) -> int:
        return self.scenario.n_onus

    @property
    def window(self) -> int:
        """Index of the next window to be simulated (= windows elapsed)."""
        return self._window

    @property
    def elapsed_s(self) -> float:
        return self._window * self.scenario.window_s

    def run(self, action: Action) -> ActionResult:
        """Apply ``action`` for its number of windows and return what the OLT saw."""
        state = control_state(action, self.n_onus)
        start = self._window
        obs = tuple(self._step(action, state, k) for k in range(action.windows))
        result = ActionResult(
            action=action,
            action_index=self._action_index,
            start_window=start,
            observations=obs,
            window_s=self.scenario.window_s,
            n_onus=self.n_onus,
        )
        self._action_index += 1
        return result

    def run_all(self, actions: Iterable[Action]) -> list[ActionResult]:
        return [self.run(a) for a in actions]

    @property
    def truth(self) -> tuple[TruthRecord, ...]:
        """Hidden per-window truth. Do not feed this to detection or planning code."""
        return tuple(self._truth)

    def ground_truth_log(self) -> dict[str, Any]:
        """JSON-friendly summary of the hidden truth for scoring a trial."""
        return {
            "scenario": self.scenario.to_dict(),
            "run_seed": self.run_seed,
            "rogue_onu": self.scenario.rogue_onu,
            "windows": self._window,
            "emitted_windows": [t.window for t in self._truth if t.rogue_emitted],
            "detected_windows": [t.window for t in self._truth if t.rogue_detected],
            "healthy_disrupted_onu_s": sum(t.healthy_disrupted_onu_s for t in self._truth),
            "behaviour_state": [t.behaviour_state for t in self._truth if t.behaviour_state],
        }

    # ----------------------------------------------------------------- private

    def _step(self, action: Action, state: ControlState, k: int) -> WindowObservation:
        sc = self.scenario
        w = self._window
        served = state.granted  # ONUs that keep their upstream service in this window
        granted = served
        if sc.traffic_load < 1.0:
            u_traffic = self._traffic_u.row(w)
            granted = tuple(o for o in served if u_traffic[o - 1] < sc.traffic_load)
        errored: set[int] = set()
        idle_light = False

        ctx = WindowContext(
            window=w,
            action=action,
            action_index=self._action_index,
            window_in_action=k,
            control=state,
            previous=self._previous,
            seed=self._seed,
        )

        # Rogue.
        rogue_active = rogue_emitted = rogue_detected = rogue_idle = False
        victims: frozenset[int] = frozenset()
        behaviour_state: dict[str, Any] = {}
        if sc.rogue is not None:
            r = sc.rogue
            rogue_active = self._rogue_proc.step(float(self._activity_u.row(w)[0]), ctx)
            snapshot = getattr(self._rogue_proc, "truth_state", None)
            if callable(snapshot):
                behaviour_state = dict(snapshot())
            silenced = r.onu in state.disabled and r.obeys_disable
            if r.disable_compliance is not None:
                silenced = r.onu in state.disabled and float(self._comply_u.row(w)[0]) < r.disable_compliance
            if r.mode.needs_grant:
                rogue_emitted = rogue_active and r.onu in granted
            else:
                rogue_emitted = rogue_active and not silenced
            u_det, u_vic = self._detect_u.row(w)
            rogue_detected = rogue_emitted and u_det < sc.q
            if rogue_detected:
                victims, rogue_idle = self._rogue_damage(state, granted, float(u_vic))
                errored |= victims
                idle_light |= rogue_idle

        # Background noise: one spurious error with probability eps.
        u_noise, u_nv = self._noise_u.row(w)
        noise_hit = bool(u_noise < sc.eps)
        if noise_hit:
            if granted:
                errored.add(_pick(granted, float(u_nv)))
            else:
                idle_light = True

        # Ordinary fibre faults: errors only, never light.
        fault_hits = set()
        for i, (f, proc) in enumerate(zip(sc.faults, self._fault_procs)):
            u_act, u_err, u_fv = self._fault_u[i].row(w)
            if not proc.step(float(u_act), ctx) or u_err >= f.error_prob:
                continue
            if f.location is FaultLocation.FEEDER and granted:
                errored.add(_pick(granted, float(u_fv)))
                fault_hits.add(i)
            elif f.location is FaultLocation.DROP and f.onu in granted:
                errored.add(f.onu)
                fault_hits.add(i)

        out_of_service = sc.n_onus - len(served)
        rogue_out = 1 if sc.rogue is not None and sc.rogue.onu not in served else 0
        self._truth.append(
            TruthRecord(
                window=w,
                action_index=self._action_index,
                rogue_active=rogue_active,
                rogue_emitted=rogue_emitted,
                rogue_detected=rogue_detected,
                rogue_victims=victims,
                rogue_idle_light=rogue_idle,
                noise_hit=noise_hit,
                fault_hits=frozenset(fault_hits),
                healthy_disrupted_onu_s=(out_of_service - rogue_out) * sc.window_s,
                behaviour_state=behaviour_state,
            )
        )
        self._previous = state
        self._window += 1
        return WindowObservation(
            window=w,
            action_index=self._action_index,
            granted=granted,
            errored_onus=frozenset(errored),
            idle_light=idle_light,
        )

    def _rogue_damage(self, state: ControlState, granted: tuple[int, ...], u: float) -> tuple[frozenset[int], bool]:
        """Which bursts a detected rogue emission corrupts, and whether idle light shows."""
        r = self.scenario.rogue
        assert r is not None
        others = tuple(o for o in granted if o != r.onu)
        if r.mode is EmissionMode.ALWAYS_ON:
            # A stuck laser overlaps every other burst and fills every idle gap.
            return frozenset(others), True
        if r.mode is EmissionMode.OUT_OF_SLOT:
            if not others:
                return frozenset(), True
            if r.target_onu is not None and r.target_onu in others:
                return frozenset({r.target_onu}), False
            if r.scapegoat is not None:
                pool = tuple(o for o in granted if o != r.scapegoat)  # own burst included
                return (frozenset({_pick(pool, u)}), False) if pool else (frozenset(), True)
            if r.victim_skew:
                weights = np.array([o ** -r.victim_skew for o in others])
                cum = np.cumsum(weights / weights.sum())
                return frozenset({others[min(int(np.searchsorted(cum, u, side="right")), len(others) - 1)]}), False
            return frozenset({_pick(others, u)}), False
        # GRANT_TIED: overrun spills into whatever follows its own slot.
        pos = granted.index(r.onu)
        if r.onu in state.gap_after or pos == len(granted) - 1:
            return frozenset(), True
        return frozenset({granted[pos + 1]}), False
