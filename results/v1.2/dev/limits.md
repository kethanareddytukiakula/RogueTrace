# V1.2 development run: limits

`python tools/v12_dev.py limits --seeds 25`; seeds 200400..200424; 2500 simulated trials. Scenarios: continuous, periodic, random_intermittent, bursty, grant_tied, partly_obedient, non_obedient, drop_fault, feeder_fault, no_rogue.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| default | 78.8 | 0.0 | 21.2 | 95.2 | 10.5 | 272 | 23.5 | 10.4 | 0.8 |
| no own limits | 80.0 | 0.0 | 20.0 | 95.2 | 10.5 | 266 | 27.4 | 11.7 | 0.8 |
| single ONU only | 79.2 | 0.0 | 20.8 | 94.8 | 10.7 | 277 | 17.6 | 5.7 | 0.8 |
| half budget | 70.8 | 0.0 | 29.2 | 95.6 | 10.1 | 269 | 16.7 | 8.5 | 0.8 |
| no silent windows | 79.2 | 0.0 | 20.8 | 96.0 | 10.6 | 276 | 19.9 | 8.0 | 0.8 |

Correct % by scenario, 16 ONUs:

| Scenario | default | no own limits | single ONU only | half budget | no silent windows |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 |
| periodic | 76 | 80 | 76 | 48 | 76 |
| random_intermittent | 92 | 96 | 92 | 64 | 92 |
| bursty | 72 | 68 | 72 | 64 | 72 |
| grant_tied | 100 | 100 | 100 | 100 | 100 |
| partly_obedient | 48 | 52 | 52 | 32 | 52 |
| non_obedient | 0 | 4 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |

Right location lead % by scenario, 16 ONUs:

| Scenario | default | no own limits | single ONU only | half budget | no silent windows |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 |
| periodic | 92 | 92 | 92 | 92 | 92 |
| random_intermittent | 96 | 100 | 100 | 96 | 100 |
| bursty | 100 | 100 | 100 | 100 | 100 |
| grant_tied | 100 | 100 | 100 | 100 | 100 |
| partly_obedient | 100 | 96 | 92 | 100 | 96 |
| non_obedient | 72 | 72 | 80 | 80 | 80 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 92 | 92 | 84 | 88 | 92 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |

## 64 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| default | 62.4 | 0.0 | 37.6 | 67.6 | 14.6 | 377 | 67.2 | 20.5 | 1.2 |
| no own limits | 62.4 | 0.0 | 37.6 | 67.6 | 14.6 | 376 | 67.2 | 20.5 | 1.2 |
| single ONU only | 61.2 | 0.0 | 38.8 | 67.6 | 14.3 | 365 | 50.6 | 7.2 | 0.8 |
| half budget | 61.6 | 0.0 | 38.4 | 66.4 | 14.5 | 377 | 66.7 | 20.5 | 1.2 |
| no silent windows | 62.4 | 0.0 | 37.6 | 67.6 | 14.4 | 374 | 67.2 | 20.5 | 1.2 |

Correct % by scenario, 64 ONUs:

| Scenario | default | no own limits | single ONU only | half budget | no silent windows |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 |
| periodic | 40 | 40 | 36 | 36 | 40 |
| random_intermittent | 40 | 40 | 40 | 40 | 40 |
| bursty | 24 | 24 | 8 | 24 | 24 |
| grant_tied | 100 | 100 | 100 | 100 | 100 |
| partly_obedient | 20 | 20 | 28 | 16 | 20 |
| non_obedient | 0 | 0 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |

Right location lead % by scenario, 64 ONUs:

| Scenario | default | no own limits | single ONU only | half budget | no silent windows |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 |
| periodic | 48 | 48 | 48 | 48 | 48 |
| random_intermittent | 48 | 48 | 44 | 48 | 48 |
| bursty | 40 | 40 | 28 | 40 | 40 |
| grant_tied | 100 | 100 | 100 | 100 | 100 |
| partly_obedient | 44 | 44 | 60 | 32 | 44 |
| non_obedient | 0 | 0 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 96 | 96 | 96 | 96 | 96 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |
