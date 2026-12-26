# Stage 3 simulation-based calibration (tools/stage3_sbc.py)

| Run | Check | Observed | Predicted | z |
|---|---|---|---|---|
| v1.1 random tests (disable/pause/silent/observe), N=4 | 0.5 credible set | 0.7140 | 0.7123 | +0.17 |
| v1.1 random tests (disable/pause/silent/observe), N=4 | 0.8 credible set | 0.9130 | 0.9168 | -0.62 |
| v1.1 random tests (disable/pause/silent/observe), N=4 | 0.9 credible set | 0.9620 | 0.9634 | -0.33 |
| v1.1 random tests (disable/pause/silent/observe), N=4 | 0.95 credible set | 0.9890 | 0.9873 | +0.72 |
| v1.1 random tests (disable/pause/silent/observe), N=4 | top suspect is truth | 0.5795 | 0.5773 | +0.22 |
| v1.1 greedy planner incl. pause/silent + tau stop, N=8 | 0.5 credible set | 0.8600 | 0.8420 | +1.25 |
| v1.1 greedy planner incl. pause/silent + tau stop, N=8 | 0.8 credible set | 0.9640 | 0.9546 | +1.16 |
| v1.1 greedy planner incl. pause/silent + tau stop, N=8 | 0.9 credible set | 0.9840 | 0.9798 | +0.75 |
| v1.1 greedy planner incl. pause/silent + tau stop, N=8 | 0.95 credible set | 0.9880 | 0.9853 | +0.56 |
| v1.1 greedy planner incl. pause/silent + tau stop, N=8 | top suspect is truth | 0.8360 | 0.8203 | +1.11 |
