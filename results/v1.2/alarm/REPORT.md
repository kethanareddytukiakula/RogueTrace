# Alarm study: threshold rule against learned alarms

Simulated traffic only. `python tools/v12_alarm.py`. One decision per scenario: did the alarm fire within 200 windows of ordinary traffic?
Test split: 3150 scenarios (seeds 420000+, 16/32/64 ONUs), 9 of 16 scenario types never seen in training.
Threshold rule: at least 6 bad windows in the last 20. Every learned alarm was set, on development networks, to at most the rule's own false-alarm count (11 of 720 clean networks).

## Task: interference

| Alarm | Precision % | Recall % (95% CI) | False-positive rate % (95% CI) | F1 | PR-AUC | Mean delay (windows) |
|---|---|---|---|---|---|---|
| threshold | 99.3 | 95.9 (94.9-96.6) | 1.7 (1.0-2.7) | 0.975 | 0.995 | 30.5 |
| logistic (interference) | 99.3 | 95.3 (94.3-96.1) | 1.6 (0.9-2.6) | 0.973 | 0.997 | 24.5 |
| logistic (rogue) | 99.0 | 87.7 (86.2-89.0) | 2.0 (1.3-3.1) | 0.930 | 0.993 | 27.9 |
| random forest (rogue) | 99.4 | 83.8 (82.1-85.3) | 1.1 (0.6-2.0) | 0.909 | 0.993 | 41.3 |
| isolation forest | 98.9 | 91.4 (90.2-92.6) | 2.3 (1.5-3.5) | 0.950 | 0.988 | 25.7 |
| one-class SVM | 99.0 | 86.0 (84.5-87.4) | 2.1 (1.4-3.3) | 0.920 | 0.994 | 24.6 |

## Task: rogue

| Alarm | Precision % | Recall % (95% CI) | False-positive rate % (95% CI) | F1 | PR-AUC | Mean delay (windows) |
|---|---|---|---|---|---|---|
| threshold | 74.3 | 97.5 (96.6-98.2) | 37.1 (34.7-39.6) | 0.843 | 0.879 | 27.4 |
| logistic (interference) | 74.8 | 96.8 (95.9-97.6) | 35.9 (33.5-38.4) | 0.844 | 0.876 | 21.5 |
| logistic (rogue) | 77.9 | 91.9 (90.5-93.1) | 28.7 (26.4-31.0) | 0.843 | 0.893 | 24.4 |
| random forest (rogue) | 79.8 | 88.9 (87.3-90.3) | 24.7 (22.6-27.0) | 0.841 | 0.873 | 37.3 |
| isolation forest | 76.2 | 93.8 (92.5-94.8) | 32.1 (29.8-34.5) | 0.841 | 0.805 | 23.1 |
| one-class SVM | 78.1 | 89.7 (88.1-91.1) | 27.7 (25.5-30.1) | 0.835 | 0.882 | 21.9 |

## Share of scenarios in which the alarm fired (%)

| Scenario | threshold | logistic (interference) | logistic (rogue) | random forest (rogue) | isolation forest | one-class SVM |
|---|---|---|---|---|---|---|
| continuous | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| periodic | 92.0 | 88.7 | 85.3 | 82.0 | 86.7 | 82.0 |
| random_intermittent | 98.0 | 96.0 | 86.0 | 84.7 | 88.0 | 82.7 |
| grant_tied | 94.0 | 95.3 | 84.0 | 81.3 | 94.7 | 88.7 |
| drop_fault | 92.7 | 94.0 | 59.3 | 46.0 | 91.3 | 69.3 |
| feeder_fault | 91.3 | 88.7 | 75.3 | 68.7 | 77.3 | 68.7 |
| no_rogue | 1.7 | 1.6 | 2.0 | 1.1 | 2.3 | 2.1 |
| bursty (unseen) | 98.7 | 99.3 | 99.3 | 99.3 | 99.3 | 98.0 |
| heavy_tail_burst (unseen) | 93.3 | 90.7 | 92.0 | 90.7 | 91.3 | 91.3 |
| noisy_rogue (unseen) | 99.3 | 99.3 | 91.3 | 86.7 | 90.0 | 86.7 |
| light_traffic (unseen) | 98.0 | 98.7 | 89.3 | 83.3 | 91.3 | 83.3 |
| skewed_victims (unseen) | 100.0 | 99.3 | 90.7 | 86.7 | 95.3 | 89.3 |
| rogue_plus_drop (unseen) | 100.0 | 100.0 | 98.7 | 94.7 | 100.0 | 99.3 |
| attack_low_slow (unseen) | 99.3 | 98.0 | 94.0 | 88.7 | 94.7 | 85.3 |
| bursty_feeder (unseen) | 85.3 | 86.0 | 82.0 | 80.0 | 80.0 | 79.3 |
| noisy_link (unseen) | 92.0 | 81.3 | 58.0 | 46.0 | 58.7 | 47.3 |

## Mean delay when it fired (windows)

| Scenario | threshold | logistic (interference) | logistic (rogue) | random forest (rogue) | isolation forest | one-class SVM |
|---|---|---|---|---|---|---|
| continuous | 6.6 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 |
| periodic | 29.6 | 19.8 | 13.9 | 17.2 | 15.3 | 13.5 |
| random_intermittent | 28.9 | 21.8 | 22.1 | 41.6 | 21.7 | 17.8 |
| grant_tied | 30.4 | 24.5 | 26.7 | 44.5 | 19.6 | 21.9 |
| drop_fault | 40.6 | 31.3 | 48.5 | 79.0 | 27.9 | 37.3 |
| feeder_fault | 42.1 | 33.1 | 42.7 | 62.9 | 40.0 | 31.4 |
| no_rogue | 99.8 | 14.4 | 17.6 | 69.5 | 19.9 | 13.6 |
| bursty | 45.8 | 43.0 | 36.7 | 41.8 | 37.4 | 40.7 |
| heavy_tail_burst | 45.4 | 41.9 | 39.0 | 42.3 | 36.6 | 38.8 |
| noisy_rogue | 27.0 | 19.4 | 32.9 | 51.2 | 29.6 | 27.0 |
| light_traffic | 24.6 | 19.8 | 28.4 | 42.1 | 26.1 | 19.0 |
| skewed_victims | 25.5 | 16.7 | 22.8 | 44.3 | 26.6 | 19.4 |
| rogue_plus_drop | 13.9 | 8.0 | 14.0 | 38.0 | 10.2 | 15.6 |
| attack_low_slow | 25.3 | 18.9 | 27.7 | 45.4 | 27.1 | 21.3 |
| bursty_feeder | 46.4 | 44.5 | 42.1 | 49.5 | 42.4 | 41.1 |
| noisy_link | 59.0 | 56.9 | 58.4 | 79.2 | 60.6 | 45.2 |

## Calibration of the shipped model (logistic (interference))

Per look-back, clean and faulty networks weighted equally as in training: Brier 0.092, ECE 0.018. A look-back that falls into a quiet spell of a faulty network still counts as faulty, so no alarm can reach a Brier score of 0. The stated probability is not valid for another mix of clean and faulty networks without adjusting the prior odds.

| Stated | Look-backs | Mean stated | Observed |
|---|---|---|---|
| 0-0.1 | 8844 | 0.061 | 0.104 |
| 0.1-0.25 | 13308 | 0.141 | 0.167 |
| 0.25-0.5 | 1599 | 0.386 | 0.399 |
| 0.5-0.75 | 3977 | 0.561 | 0.554 |
| 0.75-0.9 | 3024 | 0.845 | 0.835 |
| 0.9-1 | 29248 | 0.993 | 0.993 |

## Paired comparison with the threshold rule (exact McNemar, Holm-adjusted)

| Task | Alarm | Only this alarm right | Only the threshold right | Adjusted p |
|---|---|---|---|---|
| interference | logistic (interference) | 27 | 38 | 0.86 |
| interference | logistic (rogue) | 24 | 199 | 1.4e-34 |
| interference | random forest (rogue) | 24 | 273 | 1.2e-53 |
| interference | isolation forest | 30 | 129 | 5.5e-15 |
| interference | one-class SVM | 24 | 235 | 9.6e-44 |
| rogue | logistic (interference) | 46 | 39 | 1 |
| rogue | logistic (rogue) | 154 | 120 | 0.23 |
| rogue | random forest (rogue) | 205 | 161 | 0.15 |
| rogue | isolation forest | 112 | 99 | 1 |
| rogue | one-class SVM | 170 | 158 | 1 |

## Weights of the shipped model (standardised features)

| Feature | Weight |
|---|---|
| error_rate | +8.53 |
| recent_error_rate | +0.03 |
| idle_light_rate | -0.12 |
| multi_victim_rate | +10.67 |
| victims_per_bad_window | -0.32 |
| top_victim_share | +0.05 |
| victim_spread | -0.58 |
| longest_bad_run | -3.57 |
| repeat_rate | +1.10 |
