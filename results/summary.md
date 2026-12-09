# Experiment summary (117 scored trials, 0 aborted)

## Root-cause diagnosis

| Class | Expected root | TP | FP | FN | Precision | Recall | F1 | TTDi median (s) | Confirmed / all |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | redis-cart | 36 | 0 | 3 | 1.000 | 0.923 | 0.960 | 56.3 | 39/39 |
| B | productcatalogservice | 38 | 0 | 1 | 1.000 | 0.974 | 0.987 | 37.9 | 39/39 |
| C | cartservice | 38 | 1 | 1 | 0.974 | 0.974 | 0.974 | 36.9 | 39/39 |

Macro-F1 0.974. TTDi is conditional on a timed diagnosis.

## Sensitivity including 17 archived trials

| Class | Expected root | TP | FP | FN | Precision | Recall | F1 | TTDi median (s) | Confirmed / all |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | redis-cart | 36 | 0 | 20 | 1.000 | 0.643 | 0.783 | 56.3 | 39/56 |
| B | productcatalogservice | 38 | 0 | 1 | 1.000 | 0.974 | 0.987 | 37.9 | 39/39 |
| C | cartservice | 38 | 1 | 1 | 0.974 | 0.974 | 0.974 | 36.9 | 39/39 |

Macro-F1 0.915. TTDi is conditional on a timed diagnosis.

## Recovery by action

Recovery requires 30 s of sustained observer health. Windows start after diagnosis at the action timestamp (300 s for active arms and 700 s for B1). The intervention table conditions on trials that reached that stage. The final B1 cohort has a 600 s configured fault duration.

| Class | Arm | Recovered / evaluated | 95% Wilson CI | Before 600 s | Median action to recovery (s) |
|---|---|---:|---|---:|---:|
| A | b2_rule | 10/10 | [0.722, 1.000] | 10 | 71.8 |
| A | none | 10/10 | [0.722, 1.000] | 1 | 580.3 |
| A | quarantine | 0/3 | [0.000, 0.562] | 0 | — |
| A | restart | 3/3 | [0.438, 1.000] | 3 | 68.8 |
| A | restart_callers | 10/10 | [0.722, 1.000] | 10 | 90.1 |
| A | scale_up | 0/3 | [0.000, 0.562] | 0 | — |
| B | b2_rule | 0/10 | [0.000, 0.278] | 0 | — |
| B | none | 10/10 | [0.722, 1.000] | 0 | 626.1 |
| B | quarantine | 0/3 | [0.000, 0.562] | 0 | — |
| B | restart | 0/3 | [0.000, 0.562] | 0 | — |
| B | restart_callers | 10/10 | [0.722, 1.000] | 10 | 76.7 |
| B | scale_up | 0/3 | [0.000, 0.562] | 0 | — |
| C | b2_rule | 0/10 | [0.000, 0.278] | 0 | — |
| C | none | 10/10 | [0.722, 1.000] | 0 | 620.2 |
| C | quarantine | 0/3 | [0.000, 0.562] | 0 | — |
| C | restart | 3/3 | [0.438, 1.000] | 3 | 84.4 |
| C | restart_callers | 10/10 | [0.722, 1.000] | 10 | 87.0 |
| C | scale_up | 0/3 | [0.000, 0.562] | 0 | — |

## B3 vs B1 time to recovery from injection

Reduction is 100 × (1 − B3/B1). Brackets are 95% percentile intervals from 10,000 within-arm bootstrap resamples (seed 42). Comparisons require complete recovery times in both arms. Intervals describe sampling variability within the retained lab cohort.

| Class | B1 / B3 n | B1/B3 mean (s) | Mean reduction [95% CI] | B1/B3 median (s) | Median reduction [95% CI] |
|---|---:|---:|---|---:|---|
| A | 10 / 10 | 580.8 / 154.1 | 73.5% [65.7%, 78.0%] | 637.0 / 153.1 | 76.0% [71.0%, 80.5%] |
| B | 10 / 10 | 676.3 / 113.9 | 83.2% [81.8%, 84.4%] | 666.7 / 115.3 | 82.7% [81.3%, 84.9%] |
| C | 10 / 10 | 663.3 / 125.5 | 81.1% [79.8%, 82.1%] | 662.8 / 123.5 | 81.4% [79.9%, 82.7%] |
