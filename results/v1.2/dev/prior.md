# V1.2 development run: prior

`python tools/v12_dev.py prior --seeds 30`; seeds 200600..200629; 1200 simulated trials. Scenarios: continuous, periodic, random_intermittent, bursty, grant_tied, partly_obedient, non_obedient, drop_fault, feeder_fault, no_rogue.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| default | 77.3 | 0.0 | 22.7 | 92.7 | 10.2 | 263 | 23.5 | 9.3 | 1.0 |
| fibre x2 | 77.0 | 0.0 | 23.0 | 93.0 | 9.8 | 251 | 32.0 | 16.0 | 0.3 |
| ignores x3 | 78.0 | 0.0 | 22.0 | 92.7 | 10.4 | 285 | 8.9 | 4.9 | 0.7 |
| bursty 20% | 77.7 | 0.0 | 22.3 | 93.0 | 10.0 | 257 | 23.8 | 9.5 | 1.0 |

Correct % by scenario, 16 ONUs:

| Scenario | default | fibre x2 | ignores x3 | bursty 20% |
|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 |
| periodic | 80 | 73 | 83 | 83 |
| random_intermittent | 83 | 80 | 80 | 83 |
| bursty | 73 | 80 | 67 | 73 |
| grant_tied | 100 | 100 | 100 | 100 |
| partly_obedient | 33 | 37 | 37 | 33 |
| non_obedient | 3 | 0 | 13 | 3 |
| drop_fault | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 |

Right location lead % by scenario, 16 ONUs:

| Scenario | default | fibre x2 | ignores x3 | bursty 20% |
|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 |
| periodic | 87 | 90 | 90 | 87 |
| random_intermittent | 90 | 93 | 87 | 90 |
| bursty | 97 | 93 | 97 | 97 |
| grant_tied | 100 | 100 | 100 | 100 |
| partly_obedient | 77 | 70 | 70 | 80 |
| non_obedient | 87 | 83 | 90 | 87 |
| drop_fault | 100 | 100 | 100 | 100 |
| feeder_fault | 90 | 100 | 93 | 90 |
| no_rogue | 100 | 100 | 100 | 100 |
