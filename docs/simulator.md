# Modules 2 and 3: scenario generator and window-level PON simulator (`roguetrace/sim/`)

One OLT port, one PON, at most one rogue ONU (proposal V1 scope). ONU ids are
1..N everywhere in RogueTrace. Time advances in observation windows; there is
no frame-level (SimPy) timing in V1.

The `no_rogue` kind is the **normal network** scenario: only background noise.

## Using it

```python
from roguetrace.sim import PonSimulator, generate_scenario, DisableGroup, SilentWindow, PassiveObserve

scenario = generate_scenario("random_intermittent", seed=42)   # 16 ONUs, one hidden rogue
sim = PonSimulator(scenario, run_seed=0)

r = sim.run(DisableGroup({1, 2, 3, 4}, windows=6))
r.errored_windows, r.disrupted_onu_s        # observable only
r.observations[0].errored_onus             # which bursts arrived errored (victims, not the source)

sim.truth                # hidden per-window truth, for scoring only
sim.ground_truth_log()   # JSON-friendly summary for one trial
```

Code that identifies the rogue must only use `ActionResult` / `WindowObservation`.
They hold no ground truth (a test checks this).

## Model

Time runs in **observation windows** (default 1 s, a guess). In each window:

1. The current **action** fixes the broadcast control state: slot order, which
   ONUs are granted, guard gaps, disabled and paused ONUs.
2. The **rogue** (at most one) steps its activity pattern. If active and able to
   emit, its emission is detected with probability `q`, and corrupts bursts
   according to its emission mode.
3. **Background noise** adds one spurious error with probability `eps` (on a
   random granted burst, or as idle light if nothing is granted).
4. **Fibre faults** add errors but never light.

The OLT sees, per window: the granted ONUs, the set of ONUs whose burst arrived
errored, and whether light was seen while nothing was granted.

With an out-of-slot rogue and independent windows this reproduces the proposal's
observation model exactly. For a disable test on group S the chance a window is
errored is `eps` if the rogue is in S and obeys, and `1 - (1 - eps)(1 - d*q)`
otherwise. The tests check this empirically, along with the worked example
(likelihood 0.815 vs 0.075 for 4 clean windows).

## Rogue behaviour

Activity pattern (when it misbehaves):

| Pattern | Parameters | Notes |
|---|---|---|
| `Continuous` | none | active every window |
| `Periodic` | period, on_windows, phase | deterministic duty cycle |
| `RandomIntermittent` | d | independent per window (the proposal's assumption) |
| `Bursty` | p_enter, p_exit (or duty, mean burst) | Gilbert two-state Markov chain; correlated windows break the binomial model on purpose |

Emission mode (where the stray light lands):

| Mode | Needs a grant? | Damage | Silent window |
|---|---|---|---|
| `ALWAYS_ON` | no | every other granted burst, plus idle light | light |
| `OUT_OF_SLOT` | no | one other burst at random, or `target_onu` (slot mimicry) | light |
| `GRANT_TIED` | yes | the burst after its own slot; idle light if a gap or the map end follows | dark |

`obeys_disable=False` makes a rogue ignore the disable command.

## Actions

| Action | Effect in the simulator | Disrupted ONUs |
|---|---|---|
| `PassiveObserve(k)` | normal grants | none |
| `SilentWindow(k)` | no grants; any light is out of turn | all |
| `SlotReassignment(order, gap_after, k)` | new slot order; optional idle gap after chosen ONUs | none |
| `PauseGrants(group, k)` | group enabled but not granted | group |
| `DisableGroup(group, k)` | group lasers off; an obedient rogue goes dark | group |

## Scenario kinds

`generate_scenario(kind, seed, n_onus=16, eps=0.05, q=0.9, window_s=1.0, mode=None)`
is deterministic in `(kind, seed, n_onus)`. `scenario_library(seeds)` gives every
kind for every seed.

| Kind | Rogue | Pattern drawn | Mode |
|---|---|---|---|
| `continuous` | yes | Continuous | ALWAYS_ON |
| `periodic` | yes | period 4 to 20, on 1 to period/2 | OUT_OF_SLOT or GRANT_TIED |
| `random_intermittent` | yes | d in 0.1 to 0.6 | OUT_OF_SLOT or GRANT_TIED |
| `bursty` | yes | duty 0.1 to 0.4, mean burst 2 to 10 windows | OUT_OF_SLOT or GRANT_TIED |
| `non_obedient` | yes, ignores disable | d in 0.1 to 0.6 | OUT_OF_SLOT |
| `fibre_fault` | no | one feeder or drop fault, intermittent, error prob 0.3 to 0.9 | none |
| `no_rogue` | no | none, only noise | none |

A **drop fault** errors only its own ONU's bursts, so disabling that ONU clears
the errors just as disabling a rogue would. It emits no light, so a silent window
or slot move tells them apart. A **feeder fault** errors any burst and survives
every disable test.

## Randomness and fair comparison

Each window draws a fixed set of uniforms from separate seeded streams (rogue
activity, detection, noise, each fault). Window `w` gets the same draws whatever
actions were run, so two strategies run on the same scenario and `run_seed` face
the same rogue timeline and noise (common random numbers). Use different
`run_seed` values for repeat trials, and separate seed ranges for tuning and
reporting.

Speed: about 75,000 windows per second on one core.

## Assumptions and guesses

These are marked as guesses because they are not from measured data or a PON
expert. 

- **GUESS** Window length 1 s, `eps = 0.05`, `q = 0.9` as defaults (eps and q are
  the proposal's illustrative numbers).
- **GUESS** Parameter ranges for generated scenarios (duty, period, burst length,
  fault error rate). See the constants at the top of `scenario.py`'s generator.
- **GUESS** At most one spurious noise error per window, on one random burst.
- **GUESS** A detected out-of-slot emission corrupts exactly one other burst; a
  stuck-on laser corrupts all of them and is always visible in idle time.
- **GUESS** Slot reassignment causes no service disruption, and disabled ONUs
  need no re-ranging time when re-enabled.
- **GUESS** A non-obedient grant-tied rogue still stops when disabled, because the
  OLT stops granting it. Non-obedient scenarios therefore use out-of-slot mode.
- **GUESS** The rogue's own burst is never counted as errored by its own light.
- Rogue activity runs on the absolute window clock and does not react to actions
  (no probe-aware behaviour in V1).
- Whether a real OLT can safely do each action (from proposal Table 2) still needs
  a PON expert.

