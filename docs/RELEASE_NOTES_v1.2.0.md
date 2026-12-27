# RogueTrace V1.2.0

RogueTrace finds a rogue ONU on a passive optical network with as little interruption as possible, and escalates when the evidence is not enough.

**All reported results are simulated. No real OLT, ONU or production PON network was used.** This is a research prototype. It is not production-ready and claims no compliance with any standard.

## What is new since V1.0.0

- **Bayesian engine:** models bursts of activity, so silence in one quiet spell is no longer counted many times.
- **Victim-location evidence:** uses which ONU was hit. This is the part that contributes most.
- **Disruption-aware planning:** each test is scored by expected information minus the interruption it causes.
- **Hard safety limits:** at most 25% of the ONUs and 16 ONUs in a group test, 128 ONU-seconds per test, 10 ONU-seconds per ONU in total. No score can override them.
- **Drop and feeder faults** are explanations of their own, so a broken fibre is less often blamed on a customer.
- **Bursty, grant-tied and partly obedient rogues** are modelled.
- **Slot-move diagnostics:** change the slot order or add gaps without taking anyone off the air in the simulator.
- **Confirmation and escalation:** an ONU is named only after an intervention agrees. Otherwise a person gets a lead.
- **Probe-aware stress test:** six attackers that watch the tests, kept apart from the main results.
- **Learned alarm:** as accurate as the threshold rule and about 6 windows faster. The threshold rule stays the default.
- **Dashboard:** live investigation with replay, method comparison, alarms, results, and batch runs with export.
- **Evaluation:** seven methods on the same cases and random draws, with 95% intervals and adjusted exact tests.
- **Demo package:** six cases and a five-minute script in `demo/`.
- **Final technical report:** `docs/report/RogueTrace_V1.2_Final_Technical_Report.pdf`, with its source next to it.

## Results (simulated, 1,000 trials per size)

| V1.2 (V1.0.1) | 16 ONUs | 32 ONUs | 64 ONUs |
|---|---|---|---|
| Correct | 78.3% (53.5%) | 75.8% (53.4%) | 65.7% (53.0%) |
| Right decision | 71.1% (36.6%) | 66.7% (38.0%) | 55.6% (34.6%) |
| False identification | 0.1% (5.4%) | 0.0% (6.3%) | 0.1% (4.4%) |
| Inconclusive | 21.6% (41.1%) | 24.2% (40.3%) | 34.2% (42.6%) |
| Healthy ONU-seconds lost | 27 (205) | 66 (288) | 67 (313) |
| Seconds to finish | 274 (124) | 322 (122) | 367 (105) |

*Correct* includes cases without a rogue in which nobody was named. *Right decision* also requires the right cause. A *lead* is not an identification and counts in no row.
The false-identification rate is not significantly lower than that of V1.1.

## Known limitations

- **Longer investigations:** 2.2 to 3.5 times as long as V1.0.1.
- **Weaker at 128 ONUs:** 51% correct, with almost no intermittent rogues found.
- **Vulnerable to framing:** attackers that watch the tests made it name a wrong ONU in 35%, 56% and 57% of attack cases, worse than V1.0.1 (11%, 15%, 11%).
- **Weak on rogues that ignore commands:** named in 2%, 1% and 0% of cases.
- **One fault at a time**, and the simulator shares many assumptions with the model.
- **No validation on real hardware.** Never cut off a customer automatically on its verdict.

## Compatibility

Python 3.11 or newer; tested on Ubuntu and Windows with 3.11 and 3.13. The models V1, V1.0.1 and V1.1 and their frozen results are unchanged.
Two tests expect exact V1.0 rows and depend on rounding. They can fail on Windows and run there as information only.
