# V1.2 development run: actions

`python tools/v12_dev.py actions --seeds 25`; seeds 200800..200824; 2100 simulated trials. Scenarios: continuous, random_intermittent, bursty, grant_tied, non_obedient, drop_fault, feeder_fault.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| watch only | 28.6 | 0.0 | 71.4 | 78.9 | 8.0 | 250 | 0.0 | 0.0 | 0.6 |
| watch + slot moves | 28.6 | 0.0 | 71.4 | 91.4 | 8.4 | 259 | 0.0 | 0.0 | 0.0 |
| watch + silent window | 28.6 | 0.0 | 71.4 | 79.4 | 8.1 | 249 | 1.6 | 1.6 | 0.6 |
| watch + pause | 28.6 | 0.0 | 71.4 | 92.0 | 8.5 | 256 | 3.0 | 2.0 | 0.6 |
| watch + disable | 81.1 | 0.6 | 18.3 | 93.1 | 9.8 | 244 | 28.9 | 11.9 | 0.6 |
| all tests | 80.6 | 0.0 | 19.4 | 94.3 | 9.6 | 243 | 30.1 | 12.1 | 0.0 |

Correct % by scenario, 16 ONUs:

| Scenario | watch only | watch + slot moves | watch + silent window | watch + pause | watch + disable | all tests |
|---|---|---|---|---|---|---|
| continuous | 0 | 0 | 0 | 0 | 100 | 100 |
| random_intermittent | 0 | 0 | 0 | 0 | 80 | 88 |
| bursty | 0 | 0 | 0 | 0 | 80 | 76 |
| grant_tied | 0 | 0 | 0 | 0 | 100 | 96 |
| non_obedient | 0 | 0 | 0 | 0 | 8 | 4 |
| drop_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 | 100 |

Right location lead % by scenario, 16 ONUs:

| Scenario | watch only | watch + slot moves | watch + silent window | watch + pause | watch + disable | all tests |
|---|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 | 100 |
| random_intermittent | 88 | 96 | 92 | 88 | 96 | 100 |
| bursty | 96 | 92 | 96 | 96 | 96 | 88 |
| grant_tied | 100 | 100 | 100 | 100 | 100 | 100 |
| non_obedient | 88 | 84 | 88 | 88 | 72 | 76 |
| drop_fault | 12 | 100 | 12 | 100 | 100 | 100 |
| feeder_fault | 68 | 68 | 68 | 72 | 88 | 96 |

## 64 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| watch only | 28.6 | 0.0 | 71.4 | 49.7 | 10.6 | 324 | 0.0 | 0.0 | 1.7 |
| watch + slot moves | 28.6 | 0.0 | 71.4 | 64.0 | 10.9 | 332 | 0.0 | 0.0 | 1.7 |
| watch + silent window | 28.6 | 0.0 | 71.4 | 49.7 | 10.9 | 333 | 0.0 | 0.0 | 1.7 |
| watch + pause | 28.6 | 0.0 | 71.4 | 63.4 | 11.0 | 330 | 2.8 | 2.3 | 1.7 |
| watch + disable | 72.0 | 0.0 | 28.0 | 74.3 | 12.8 | 325 | 59.4 | 19.9 | 1.1 |
| all tests | 71.4 | 0.0 | 28.6 | 74.3 | 12.7 | 327 | 56.0 | 17.8 | 1.1 |

Correct % by scenario, 64 ONUs:

| Scenario | watch only | watch + slot moves | watch + silent window | watch + pause | watch + disable | all tests |
|---|---|---|---|---|---|---|
| continuous | 0 | 0 | 0 | 0 | 100 | 100 |
| random_intermittent | 0 | 0 | 0 | 0 | 76 | 76 |
| bursty | 0 | 0 | 0 | 0 | 28 | 28 |
| grant_tied | 0 | 0 | 0 | 0 | 100 | 96 |
| non_obedient | 0 | 0 | 0 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 | 100 |

Right location lead % by scenario, 64 ONUs:

| Scenario | watch only | watch + slot moves | watch + silent window | watch + pause | watch + disable | all tests |
|---|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 | 100 |
| random_intermittent | 20 | 20 | 20 | 20 | 80 | 80 |
| bursty | 16 | 16 | 16 | 16 | 40 | 40 |
| grant_tied | 100 | 100 | 100 | 100 | 100 | 100 |
| non_obedient | 12 | 12 | 12 | 12 | 0 | 0 |
| drop_fault | 0 | 100 | 0 | 96 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 | 100 |
