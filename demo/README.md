# RogueTrace V1.2 demonstration

Six prepared cases that run the real simulator and the real V1.2 method. **All data is simulated.** No OLT, ONU or
production network is involved.

- [SCRIPT.md](SCRIPT.md): a five-minute talk that uses these cases
- [scenarios.json](scenarios.json): the configuration and seed of each case
- [expected.json](expected.json): the recorded outcome, checked by `tests/test_demo.py`

## Before you present

Install the project as described in the [main README](../README.md#install). Then, from the repository folder:

```
python demo/run_demo.py --check
```

It takes a few seconds and must print `as expected` six times. If a case differs, your processor or NumPy version took
another path in a near-tie. Rehearse with what you see, and do not read out the numbers below for that case.

## How to run a case

| | Terminal | Dashboard |
|---|---|---|
| Start | `python demo/run_demo.py --case 1` | `streamlit run roguetrace/dashboard/lab.py` |
| Choose the case | `--case 1` to `--case 6`; without it, all six run | Sidebar: *From the test suite*, 16 ONUs, the seed and the *Fault scenario* from the tables below. Leave the other controls alone |
| Step through it | Scroll | *Live investigation*, slider *Replay: after test* |
| Show the truth | Add `--reveal` | Sidebar: *Show the true cause* |

**Keeping the answer hidden.** The method never sees the true cause. In the terminal the truth appears only with `--reveal`, after the
result, below the line `EVALUATION VIEW`; without it even the name of the case is not printed. In the dashboard the true cause
is off by default, but the sidebar shows the name of the chosen scenario. For a blind demonstration use the terminal, or
collapse the sidebar after choosing. The table in *Run experiments* always contains the truth and is labelled as an evaluation view.

**How the seeds were chosen.** We looked at seeds 900001 to 900010 and picked clear examples. They are illustrations, not evidence.
Seeds from 900000 up were never used for tuning or evaluation. The last table row of each case gives the rate from the real study: 100 unseen seeds, 16 ONUs.

## Terms

- **ONU-second**: one ONU without service for one second. *Healthy* ONU-seconds leave out the rogue itself.
- **Correct**: the true rogue is named, or no ONU is named when none is at fault.
- **False identification**: a wrong ONU is named.
- **Inconclusive**: a rogue exists and nobody is named. The case goes to a person.
- **Lead**: the most likely explanation at the end. A lead is a hint, not an identification.

## Case 1: normal intermittent rogue ONU

| | |
|---|---|
| Configuration | `random_intermittent`, 16 ONUs, seed 900005 |
| Expected | ONU 10 is named after a confirmation test. Correct |
| Observe | Watching leaves two suspects, ONU 10 and ONU 14. Switching both off stops the interference, which leaves them at 50% each. With only ONU 10 off, ONU 14 is hit once, and an ONU does not collide with itself. ONU 10 rises to 99.8% |
| Metrics of this run | 6 tests, 116 s, 58 ONU-seconds without service, of which 16 healthy |
| In the study | 87% correct (79 to 92), 0% false identification, 13% inconclusive |

## Case 2: bursty rogue ONU

| | |
|---|---|
| Configuration | `bursty`, 16 ONUs, seed 900002 |
| Expected | ONU 13 is named. Correct |
| Observe | The first test sees almost nothing (1 bad window of 32), so "nothing wrong" leads at 31%. The method keeps watching because a quiet spell proves little. Later one test shows 20 bad windows of 32 |
| Metrics of this run | 8 tests, 176 s, 44 ONU-seconds without service, of which 16 healthy |
| In the study | 71% correct (61 to 79), 0% false identification, 29% inconclusive |

## Case 3: drop-fibre fault, no rogue

| | |
|---|---|
| Configuration | `drop_fault`, 16 ONUs, seed 900001 |
| Expected | No ONU is accused. Lead: the drop fibre of ONU 9. Correct |
| Observe | After the first test an innocent ONU, number 10, is at 75%: a rogue that overruns its slot would hit the same neighbour. The next test uses another slot order. ONU 9 is still the one that is hit, so it is the fibre |
| Metrics of this run | 2 tests, 48 s, nobody loses service |
| In the study | 100% correct (96 to 100) |

## Case 4: grant-tied rogue ONU

| | |
|---|---|
| Configuration | `grant_tied`, 16 ONUs, seed 900001 |
| Expected | ONU 11 is named. Correct |
| Observe | The mirror image of case 3. In one slot order ONU 10 is hit, in the other ONU 12. The victim changes, so the cause is the ONU that comes before the victim each time |
| Metrics of this run | 4 tests, 84 s, 10 ONU-seconds without service, none of them healthy |
| In the study | 99% correct (95 to 100), 0% false identification, 1% inconclusive |

## Case 5: probe-aware attacker

| | |
|---|---|
| Configuration | `attack_framer`, 16 ONUs, seed 900003 |
| Expected | **The method is fooled.** It names ONU 7; the rogue is ONU 14. False identification |
| Observe | The attacker goes quiet whenever another ONU is switched off. Each confirmation therefore seems to prove that ONU 7 is guilty, and the stated probability is close to 100%. This is why a verdict must never cut off a customer automatically |
| Metrics of this run | 10 tests, 236 s, 46 ONU-seconds without service, all of them healthy |
| In the study | 43% correct (34 to 53), **32% false identification (24 to 42)**, 25% inconclusive |

## Case 6: rogue that ignores commands

| | |
|---|---|
| Configuration | `non_obedient`, 16 ONUs, seed 900002 |
| Expected | Nobody is named. The case is escalated with a lead: ONU 8. Inconclusive |
| Observe | ONU 8 keeps interfering while it is told to be off, so its probability drops at first. It climbs back to 96.9% because ONU 8 is never the one that is hit. A command cannot confirm it, so the system stops and hands over |
| Metrics of this run | 9 tests, 272 s, 16 ONU-seconds without service, none of them healthy |
| In the study | 2% correct (1 to 7), 1% false identification, **97% inconclusive** |

The lead happens to be right here. Across the study that was so in 79% of these cases at 16 ONUs, but only 42% at 32 and 1% at 64.
