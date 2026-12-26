# V1.2 development run: mismatch

`python tools/v12_dev.py mismatch --seeds 40`; seeds 200700..200739; 1360 simulated trials. Scenarios: continuous, periodic, random_intermittent, bursty, grant_tied, partly_obedient, non_obedient, drop_fault, feeder_fault, no_rogue, noisy_rogue, noisy_link, bursty_feeder, heavy_tail_burst, skewed_victims, light_traffic, rogue_plus_drop.

## 16 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| observe only | 74.7 | 0.1 | 25.1 | 81.9 | 12.1 | 310 | 34.2 | 12.3 | 0.0 |

Correct % by scenario, 16 ONUs:

| Scenario | observe only |
|---|---|
| continuous | 100 |
| periodic | 75 |
| random_intermittent | 80 |
| bursty | 62 |
| grant_tied | 98 |
| partly_obedient | 52 |
| non_obedient | 5 |
| drop_fault | 100 |
| feeder_fault | 100 |
| no_rogue | 100 |
| noisy_rogue | 50 |
| noisy_link | 100 |
| bursty_feeder | 98 |
| heavy_tail_burst | 62 |
| skewed_victims | 70 |
| light_traffic | 75 |
| rogue_plus_drop | 42 |

Right location lead % by scenario, 16 ONUs:

| Scenario | observe only |
|---|---|
| continuous | 100 |
| periodic | 88 |
| random_intermittent | 92 |
| bursty | 95 |
| grant_tied | 100 |
| partly_obedient | 88 |
| non_obedient | 82 |
| drop_fault | 100 |
| feeder_fault | 88 |
| no_rogue | 100 |
| noisy_rogue | 75 |
| noisy_link | 0 |
| bursty_feeder | 85 |
| heavy_tail_burst | 85 |
| skewed_victims | 85 |
| light_traffic | 85 |
| rogue_plus_drop | 45 |

## 64 ONUs

| Configuration | Correct % | False ID % | Inconclusive % | Right location lead % | Tests | Time s | Healthy ONU-s | Worst test ONU-s | Mismatch flags % |
|---|---|---|---|---|---|---|---|---|---|
| observe only | 60.4 | 0.3 | 39.3 | 60.3 | 15.5 | 399 | 70.3 | 20.6 | 0.0 |

Correct % by scenario, 64 ONUs:

| Scenario | observe only |
|---|---|
| continuous | 100 |
| periodic | 50 |
| random_intermittent | 62 |
| bursty | 28 |
| grant_tied | 98 |
| partly_obedient | 20 |
| non_obedient | 0 |
| drop_fault | 100 |
| feeder_fault | 100 |
| no_rogue | 100 |
| noisy_rogue | 35 |
| noisy_link | 100 |
| bursty_feeder | 98 |
| heavy_tail_burst | 22 |
| skewed_victims | 40 |
| light_traffic | 60 |
| rogue_plus_drop | 15 |

Right location lead % by scenario, 64 ONUs:

| Scenario | observe only |
|---|---|
| continuous | 100 |
| periodic | 55 |
| random_intermittent | 78 |
| bursty | 57 |
| grant_tied | 100 |
| partly_obedient | 35 |
| non_obedient | 0 |
| drop_fault | 100 |
| feeder_fault | 98 |
| no_rogue | 100 |
| noisy_rogue | 38 |
| noisy_link | 5 |
| bursty_feeder | 90 |
| heavy_tail_burst | 40 |
| skewed_victims | 42 |
| light_traffic | 70 |
| rogue_plus_drop | 18 |
