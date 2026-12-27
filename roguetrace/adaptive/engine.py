"""V1.2 belief engine: Bayes' rule with a hidden on/off state per hypothesis.

For hypothesis H = (instance x, dynamics y) the source is active in window t
(A_t = 1) according to a two-state Markov chain. The engine keeps

    W[x, y] = P(H | all windows so far)
    a[x, y] = P(A_t = 1 | H, all windows before t)      (predictive)

and for each window with outcome O runs one step of the forward algorithm:

    e1 = h P1(O) + (1 - h) P0(O),   e0 = P0(O)          (leak added to both)
    P(O | H, past) = a e1 + (1 - a) e0
    W  <- W P(O | H, past) / normaliser
    a' = a e1 / (a e1 + (1 - a) e0)                      (filtered)
    a  <- a' P(on -> on) + (1 - a') P(off -> on).

With independent windows (L = 1/(1-d)), a stays equal to d and this is exactly
the V1 update. With bursts, a quiet window makes the next one more likely to
be quiet too, so ten quiet windows in a row are no longer read as ten
independent pieces of evidence.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from ..beliefs import TIE_TOL, order_desc
from ..sim import Action, WindowObservation
from .hypotheses import DROP, FEEDER, MECHANISM_NAMES, NONE, OOS, STUCK, TIED, HypothesisSpace
from .likelihood import ObservationModel, WindowSetup, window_setup


class AdaptiveBelief:
    def __init__(self, model: ObservationModel) -> None:
        self.model = model
        self.space: HypothesisSpace = model.space
        sp = self.space
        self.weights = np.outer(sp.instance_prior, sp.dynamics_prior)
        self.active = np.tile(sp.duty, (sp.n_instances, 1))
        self.windows_seen = 0

    # ---- update -----------------------------------------------------------------
    def _emissions(self, setup: WindowSetup, victims: np.ndarray, light: np.ndarray, rows: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(e1 [S, X], e0 [S]) with the leak included."""
        md = self.model
        h = md.visibility(setup)
        h = h if rows is None else h[rows]
        p0 = md.null(setup, victims, light)
        p1 = md.visible(setup, victims, light, rows)
        u = md.leak * md.spread(setup, victims, light)
        e0 = (1 - md.leak) * p0 + u
        e1 = (1 - md.leak) * (h[None, :] * p1 + (1 - h[None, :]) * p0[:, None]) + u[:, None]
        return e1, e0

    def observe_window(self, setup: WindowSetup, victims: np.ndarray, light: bool) -> float:
        """Fold in one window. Returns log P(O | everything before)."""
        e1, e0 = self._emissions(setup, victims[None, :], np.array([light]))
        on = self.active * e1[0][:, None]
        lik = on + (1.0 - self.active) * e0[0]
        joint = self.weights * lik
        z = float(joint.sum())
        if not z > 0.0:
            raise ValueError("observation is impossible under every hypothesis (leak = 0?)")
        self.weights = joint / z
        post = np.divide(on, lik, out=np.zeros_like(on), where=lik > 0)
        self.active = post * self.space.p_stay + (1.0 - post) * self.space.p_enter
        self.windows_seen += 1
        return float(np.log(z))

    def outcome_arrays(self, obs: WindowObservation) -> tuple[np.ndarray, bool]:
        v = np.zeros(self.space.n_onus, bool)
        v[[o - 1 for o in obs.errored_onus]] = True
        return v, obs.idle_light

    def update(self, action: Action, observations: Sequence[WindowObservation]) -> float:
        """Fold in every window of one test. Returns its log predictive probability."""
        total = 0.0
        for obs in observations:
            setup = window_setup(action, self.space.n_onus, obs.granted)
            total += self.observe_window(setup, *self.outcome_arrays(obs))
        return total

    def copy(self) -> "AdaptiveBelief":
        other = object.__new__(AdaptiveBelief)
        other.__dict__.update(self.__dict__)
        other.weights, other.active = self.weights.copy(), self.active.copy()
        return other

    # ---- read-outs ----------------------------------------------------------------
    def instance_probs(self) -> np.ndarray:
        return self.weights.sum(1)

    def cause_probs(self) -> np.ndarray:
        """P(cause): rogue ONU 1..N, drop fibre 1..N, feeder, nothing."""
        return np.bincount(self.space.cause, weights=self.instance_probs(), minlength=self.space.n_causes)

    def rogue_probs(self) -> np.ndarray:
        return self.cause_probs()[: self.space.n_onus]

    def drop_probs(self) -> np.ndarray:
        n = self.space.n_onus
        return self.cause_probs()[n : 2 * n]

    def p_feeder(self) -> float:
        return float(self.cause_probs()[-2])

    def p_nothing(self) -> float:
        return float(self.cause_probs()[-1])

    def p_no_onu(self) -> float:
        """P(no ONU device is at fault)."""
        return float(self.cause_probs()[self.space.n_onus :].sum())

    def culprit_distribution(self) -> np.ndarray:
        """Same shape as V1: P(rogue) for ONU 1..N, then "no ONU at fault"."""
        return np.append(self.rogue_probs(), self.p_no_onu())

    def top_suspect(self) -> tuple[int, float]:
        p = self.rogue_probs()
        i = order_desc(p, TIE_TOL)[0]
        return i + 1, float(p[i])

    def top_cause(self) -> tuple[int, float]:
        p = self.cause_probs()
        c = order_desc(p, TIE_TOL)[0]
        return c, float(p[c])

    def ranked_suspects(self) -> list[int]:
        return [i + 1 for i in order_desc(self.rogue_probs(), TIE_TOL)]

    def mechanism_probs(self) -> dict[str, float]:
        w = self.instance_probs()
        return {MECHANISM_NAMES[m]: float(w[self.space.mech == m].sum()) for m in (OOS, STUCK, TIED, DROP, FEEDER, NONE)}

    def suspect_profile(self, onu: int) -> dict[str, float]:
        """Beliefs about ONU ``onu`` *given that it is the rogue*."""
        sp = self.space
        rows = (sp.onu == onu - 1) & np.isin(sp.mech, (OOS, STUCK, TIED))
        w = self.weights[rows]
        total = w.sum()
        if total <= 0:
            return {"tied": 0.0, "ignores_disable": 0.0, "partly_obeys": 0.0, "duty": 0.0, "bursty": 0.0}
        inst = w.sum(1) / total
        dyn = w.sum(0) / total
        comp, free = sp.compliance[rows], sp.mech[rows] != TIED
        return {
            "tied": float(inst[~free].sum()),
            "ignores_disable": float(inst[free & (comp == 0.0)].sum()),
            "partly_obeys": float(inst[free & (comp > 0.0) & (comp < 1.0)].sum()),
            "duty": float(dyn @ sp.duty),
            "bursty": float(dyn[sp.is_bursty].sum()),
        }

    def entropy_bits(self) -> float:
        """Uncertainty over the cause, in bits."""
        return float(entropy_rows(self.cause_probs()[None, :])[0])


def entropy_rows(p: np.ndarray) -> np.ndarray:
    return -(p * np.log2(np.where(p > 0, p, 1.0))).sum(-1)
