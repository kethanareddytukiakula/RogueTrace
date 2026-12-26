# RogueTrace v1.1: class-prior sensitivity (16 ONUs, seeds 100000..100099, tuned lam=0.5,stall_tests=8)

| Prior | Category | Trials | Accuracy % | False ID % | Inconclusive % | Tests | Healthy ONU-s |
|---|---|---|---|---|---|---|---|
| fibre 0.05 + 0.05 | rogue_grant_independent | 247 | 55.5 | 0.4 | 44.1 | 10.4 | 227.7 |
| fibre 0.05 + 0.05 | rogue_grant_tied | 153 | 0.0 | 1.3 | 98.7 | 11.7 | 249.0 |
| fibre 0.05 + 0.05 | rogue_non_obedient | 100 | 0.0 | 0.0 | 100.0 | 11.0 | 296.0 |
| fibre 0.05 + 0.05 | drop_fault | 51 | 100.0 | 0.0 | 0.0 | 12.8 | 299.6 |
| fibre 0.05 + 0.05 | feeder_fault | 49 | 100.0 | 0.0 | 0.0 | 13.0 | 316.4 |
| fibre 0.05 + 0.05 | no_rogue | 100 | 100.0 | 0.0 | 0.0 | 9.0 | 269.4 |
| fibre 0.05 + 0.05 | all | 700 | 48.1 | 0.4 | 51.4 | 10.9 | 259.5 |
| default (fibre 0.10 + 0.10) | rogue_grant_independent | 247 | 61.9 | 0.0 | 38.1 | 10.9 | 181.3 |
| default (fibre 0.10 + 0.10) | rogue_grant_tied | 153 | 0.0 | 2.0 | 98.0 | 10.9 | 212.9 |
| default (fibre 0.10 + 0.10) | rogue_non_obedient | 100 | 0.0 | 0.0 | 100.0 | 11.0 | 280.6 |
| default (fibre 0.10 + 0.10) | drop_fault | 51 | 100.0 | 0.0 | 0.0 | 11.6 | 274.4 |
| default (fibre 0.10 + 0.10) | feeder_fault | 49 | 100.0 | 0.0 | 0.0 | 12.9 | 309.7 |
| default (fibre 0.10 + 0.10) | no_rogue | 100 | 100.0 | 0.0 | 0.0 | 9.3 | 219.3 |
| default (fibre 0.10 + 0.10) | all | 700 | 50.4 | 0.4 | 49.1 | 10.9 | 223.6 |
| fibre 0.20 + 0.20 | rogue_grant_independent | 247 | 66.0 | 0.8 | 33.2 | 10.7 | 181.8 |
| fibre 0.20 + 0.20 | rogue_grant_tied | 153 | 0.0 | 0.7 | 99.3 | 10.3 | 208.6 |
| fibre 0.20 + 0.20 | rogue_non_obedient | 100 | 0.0 | 0.0 | 100.0 | 10.9 | 286.6 |
| fibre 0.20 + 0.20 | drop_fault | 51 | 100.0 | 0.0 | 0.0 | 11.2 | 271.7 |
| fibre 0.20 + 0.20 | feeder_fault | 49 | 100.0 | 0.0 | 0.0 | 11.1 | 295.6 |
| fibre 0.20 + 0.20 | no_rogue | 100 | 100.0 | 0.0 | 0.0 | 9.1 | 212.0 |
| fibre 0.20 + 0.20 | all | 700 | 51.9 | 0.4 | 47.7 | 10.5 | 221.5 |
