# V1.2 development run: ablation

`python tools/v12_dev.py ablation --seeds 25`; seeds 200500..200524; 4250 simulated trials. Scenarios: continuous, periodic, random_intermittent, bursty, grant_tied, partly_obedient, non_obedient, drop_fault, feeder_fault, no_rogue, noisy_rogue, noisy_link, bursty_feeder, heavy_tail_burst, skewed_victims, light_traffic, rogue_plus_drop.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| full V1.2 | 76.5 | 0.0 | 23.5 | 81.6 | 11.5 | 295 | 33.4 | 12.6 | 4.0 |
| no burst model | 73.6 | 1.4 | 24.9 | 76.9 | 10.1 | 249 | 37.9 | 13.8 | 8.0 |
| no victim location | 36.5 | 0.0 | 63.5 | 35.3 | 5.2 | 101 | 72.9 | 29.0 | 0.9 |
| no slot moves | 74.6 | 0.0 | 25.4 | 82.1 | 11.6 | 295 | 33.9 | 13.6 | 5.2 |
| no mismatch check | 77.9 | 0.0 | 22.1 | 83.3 | 11.8 | 300 | 34.0 | 12.9 | 0.0 |

Correct % by scenario, 16 ONUs:

| Scenario | full V1.2 | no burst model | no victim location | no slot moves | no mismatch check |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 80 | 100 | 100 |
| periodic | 84 | 80 | 0 | 80 | 84 |
| random_intermittent | 84 | 84 | 8 | 80 | 84 |
| bursty | 80 | 68 | 0 | 76 | 80 |
| grant_tied | 100 | 100 | 0 | 92 | 100 |
| partly_obedient | 64 | 64 | 0 | 52 | 64 |
| non_obedient | 0 | 4 | 0 | 4 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |
| noisy_rogue | 44 | 40 | 0 | 44 | 44 |
| noisy_link | 100 | 100 | 100 | 100 | 100 |
| bursty_feeder | 100 | 96 | 100 | 100 | 100 |
| heavy_tail_burst | 56 | 28 | 0 | 64 | 56 |
| skewed_victims | 84 | 84 | 4 | 76 | 84 |
| light_traffic | 88 | 88 | 28 | 88 | 88 |
| rogue_plus_drop | 16 | 16 | 0 | 12 | 40 |

## 32 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| full V1.2 | 68.7 | 0.2 | 31.1 | 73.4 | 14.0 | 354 | 72.9 | 29.0 | 6.4 |
| no burst model | 66.8 | 0.9 | 32.2 | 65.4 | 12.0 | 299 | 74.2 | 29.5 | 13.4 |
| no victim location | 41.4 | 0.0 | 58.6 | 38.1 | 5.9 | 105 | 74.8 | 20.3 | 1.6 |
| no slot moves | 68.0 | 0.5 | 31.5 | 72.9 | 14.0 | 353 | 73.7 | 30.0 | 6.6 |
| no mismatch check | 70.8 | 0.5 | 28.7 | 75.5 | 14.4 | 363 | 76.1 | 30.2 | 0.0 |

Correct % by scenario, 32 ONUs:

| Scenario | full V1.2 | no burst model | no victim location | no slot moves | no mismatch check |
|---|---|---|---|---|---|
| continuous | 100 | 100 | 88 | 100 | 100 |
| periodic | 68 | 68 | 0 | 68 | 68 |
| random_intermittent | 80 | 80 | 28 | 80 | 80 |
| bursty | 32 | 24 | 4 | 32 | 36 |
| grant_tied | 100 | 96 | 0 | 100 | 100 |
| partly_obedient | 20 | 24 | 4 | 20 | 20 |
| non_obedient | 0 | 0 | 0 | 0 | 0 |
| drop_fault | 100 | 100 | 100 | 100 | 100 |
| feeder_fault | 100 | 100 | 100 | 100 | 100 |
| no_rogue | 100 | 100 | 100 | 100 | 100 |
| noisy_rogue | 68 | 64 | 12 | 64 | 68 |
| noisy_link | 100 | 100 | 100 | 100 | 100 |
| bursty_feeder | 96 | 96 | 100 | 92 | 92 |
| heavy_tail_burst | 48 | 24 | 12 | 44 | 52 |
| skewed_victims | 68 | 68 | 20 | 68 | 68 |
| light_traffic | 76 | 76 | 28 | 76 | 76 |
| rogue_plus_drop | 12 | 16 | 8 | 12 | 44 |
