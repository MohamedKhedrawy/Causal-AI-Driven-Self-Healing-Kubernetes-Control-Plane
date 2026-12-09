## Control-plane overhead (namespace causal-system, last 24.0 h, target < 3 %)
- CPU (cores): mean 0.66 %, peak 1.55 % (132 samples, 2026-12-08 17:20 UTC to 2026-12-08 19:31 UTC)
- memory (bytes): mean 0.97 %, peak 1.04 % (133 samples, 2026-12-08 17:20 UTC to 2026-12-08 19:32 UTC)

## Secondary Cascade Rate (target < 2 %); control = action "none"
| action | trials | any new failing service | outside the restarted set | skipped |
|---|---|---|---|---|
| b2_rule | 0 | unmeasured | unmeasured | 30 |
| none | 0 | unmeasured | unmeasured | 30 |
| quarantine | 0 | unmeasured | unmeasured | 9 |
| restart | 0 | unmeasured | unmeasured | 9 |
| restart_callers | 0 | unmeasured | unmeasured | 30 |
| scale_up | 0 | unmeasured | unmeasured | 9 |

Trials with a new failing service (run_id, action, {service: peak error ratio}, restarted set):
