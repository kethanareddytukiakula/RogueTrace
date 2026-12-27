# V1.2 development run: lambda

`python tools/v12_dev.py lambda --seeds 40`; seeds 200300..200339; 4800 simulated trials. Scenarios: continuous, periodic, random_intermittent, bursty, grant_tied, partly_obedient, non_obedient, drop_fault, feeder_fault, no_rogue.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| lambda=0 | 73.2 | 0.0 | 26.8 | 93.0 | 10.2 | 269 | 49.6 | 24.9 | 0.8 |
| lambda=0.25 | 74.2 | 0.0 | 25.8 | 93.5 | 10.2 | 267 | 47.4 | 23.3 | 0.5 |
| lambda=0.5 | 75.8 | 0.0 | 24.2 | 93.2 | 10.3 | 266 | 41.8 | 19.2 | 0.8 |
| lambda=1 | 77.8 | 0.0 | 22.2 | 93.8 | 10.7 | 275 | 26.3 | 11.0 | 0.5 |
| lambda=2 | 78.5 | 0.0 | 21.5 | 92.8 | 10.6 | 277 | 14.8 | 5.5 | 0.2 |
| lambda=4 | 77.8 | 0.0 | 22.2 | 91.5 | 9.9 | 263 | 7.8 | 4.2 | 0.2 |

Correct % by scenario, 16 ONUs:

| Scenario | lambda=0 | lambda=0.25 | lambda=0.5 | lambda=1 | lambda=2 | lambda=4 |
|---|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 | 100 |
| periodic | 68 | 70 | 72 | 78 | 80 | 72 |
| random_intermittent | 65 | 68 | 72 | 85 | 92 | 95 |
| bursty | 62 | 65 | 65 | 68 | 50 | 52 |
| grant_tied | 100 | 100 | 100 | 100 | 98 | 98 |
| partly_obedient | 35 | 38 | 45 | 48 | 62 | 57 |
| non_obedient | 2 | 2 | 2 | 0 | 2 | 2 |
| drop_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 | 100 |

## 64 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| lambda=0 | 60.0 | 0.0 | 40.0 | 72.8 | 11.9 | 270 | 347.9 | 76.2 | 0.2 |
| lambda=0.25 | 66.5 | 0.0 | 33.5 | 76.0 | 13.1 | 305 | 271.1 | 65.3 | 0.2 |
| lambda=0.5 | 70.5 | 0.0 | 29.5 | 78.5 | 14.1 | 338 | 179.0 | 52.7 | 0.5 |
| lambda=1 | 66.2 | 0.0 | 33.8 | 71.0 | 14.1 | 362 | 67.5 | 21.3 | 0.5 |
| lambda=2 | 63.2 | 0.0 | 36.8 | 66.5 | 12.8 | 336 | 30.5 | 7.6 | 0.5 |
| lambda=4 | 59.8 | 0.0 | 40.2 | 63.7 | 10.3 | 266 | 14.6 | 4.0 | 0.5 |

Correct % by scenario, 64 ONUs:

| Scenario | lambda=0 | lambda=0.25 | lambda=0.5 | lambda=1 | lambda=2 | lambda=4 |
|---|---|---|---|---|---|---|
| continuous | 100 | 100 | 100 | 100 | 100 | 100 |
| periodic | 32 | 68 | 70 | 55 | 42 | 32 |
| random_intermittent | 48 | 62 | 68 | 57 | 45 | 42 |
| bursty | 12 | 28 | 35 | 15 | 15 | 8 |
| grant_tied | 100 | 100 | 100 | 100 | 100 | 100 |
| partly_obedient | 8 | 8 | 32 | 35 | 30 | 15 |
| non_obedient | 0 | 0 | 0 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 | 100 |
