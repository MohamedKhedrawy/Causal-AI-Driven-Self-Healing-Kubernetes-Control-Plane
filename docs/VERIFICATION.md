# Verification record

## Restart and persistence verification — 2026-11-30 20:28:13 UTC

- **20** Terraform resources in LocalStack account `000000000000`, region `us-east-1`; refreshed plan reports **no changes**. The attached-cluster profile disables the unsupported managed node group.
- **One control-plane node and one worker** in the persistent K3d/K3s runtime; **23/23 Deployments ready**, **5/5 PVCs Bound**, **9/9 Prometheus scrape targets healthy**.
- Permanent system boot/shutdown and user access units enabled, user lingering enabled, Docker restart policies set to `unless-stopped`, LocalStack auto-removal disabled, inotify limits saved to sysctl.d, and project Docker addresses reserved.
- Actual project-container stop/start tested. The final cycle retained all four Docker container identities and their reserved addresses; the worker did not enter a Docker restart loop. A physical laptop reboot was not performed.
- Persistence verification passed for a Redis AOF marker, an exact historical Prometheus sample, a stored Tempo trace, Grafana's database, and brain checkpoint observations. Live health checks wait past cached Kubernetes readiness before declaring startup complete.
- The brain restored **93 probe samples** and **3804 spans** in the audited run. All four probes are healthy, fresh checkpoint writes succeed, and no old remediation decision was restored. The Go actor is connected and dry-run; healthy idle polls now clear stale startup errors.
- Storefront/catalog, product details, cart, complete checkout/demo payment/shipping/email confirmation and the synthetic benchmark smoke tests passed after restart.
- Terraform formatting/validation, persistence-enabled Helm charts, shell/Python syntax, **9 Python tests**, Go controller tests and the Go race check passed.
- Linux root disk is nearly full (about **1.5 GiB free**). Runtime storage is on Linux, not on the Windows app-source volume; reclaim space before further provisioning/builds.

Evidence: project `.state/current-runtime-status.json`, `.state/restart-verification.json`, `.state/restart-result.log`, `.state/restart-terraform-plan.log`, smoke-test logs and static/race logs. Exact paths and integration limits are in [RESTART_AND_STORAGE.md](RESTART_AND_STORAGE.md).

## Earlier implementation verification

Verified 2026-11-30 19:34:08 UTC on this host.

- Terraform refresh/plan: **no changes** for the LocalStack-managed infrastructure.
- Kubernetes: **24/24 Deployments ready** across demo, observability, causal-system and kube-system.
- Online Boutique smoke test: homepage/catalog, product, cart, checkout, demo payment, shipping and email confirmation **passed**.
- Separate benchmark smoke test: complete gateway/backend/store chain and Prometheus metrics **passed**.
- Static verification: Terraform formatting/validation, three enabled Helm charts, shell/Python syntax, **6 Python tests**, Go controller safety tests and Go race check **passed**.
- Prometheus: **9/9 scrape targets healthy**, including read-only cAdvisor, brain, actor, benchmark and spanmetrics.
- Tempo: traces from **10 service names** stored, including Online Boutique frontend and checkout services.
- Grafana: dashboard **Causal Lab — Online Boutique** provisioned with 8 panels; CPU, memory, span request, probe and actor metrics return actual series.
- Controller authorization: patch on benchmark-store **allowed**; patch on Online Boutique frontend **denied**.
- Kernel inotify exhaustion repaired; managed worker active. Local node registry routing and disk watermark configuration reconciles without restarting unchanged nodes.
- Container SIGTERM shutdown measured at **0.18 seconds** after the benchmark termination fix.
- The top-level `scripts/up.sh` reconciliation and both smoke tests completed successfully after implementation.

## Controlled comparison

Same application fault, 2 requests/second, 60-second window per policy. Recovery requires the final uninterrupted run to contain at least three successes. Windows start when the injection command is submitted and include rollout time.

| Case | Requests | Root diagnosis | Confirmed recovery after first failed request |
|---|---:|---|---|
| B1 | 120 | — | Not recovered; right-censored |
| B2 | 120 | — | Not recovered; right-censored |
| B3 | 120 | benchmark-store | 18.84 seconds |

B3 used the live Go controller to apply the repair, verified in its saved logs; the harness did not issue the B3 repair. The harness restored observation/dry-run mode and healthy benchmark services afterward. The B2 policy is an illustrative symptom-first rule, not a general result about threshold automation.

Raw comparison: [`experiment-20261130T192656Z`](../results/experiment-20261130T192656Z/summary.json). Per-case request samples, Kubernetes commands, brain decisions and controller logs are retained alongside it. Earlier interrupted and 40-second censored pilots remain separately archived. Final host/telemetry snapshots and all experiment directories are copied to the emulated `causal-lab-experiment-results` S3 bucket.

This single fault on shared laptop resources does **not** validate the proposal's MTTR reduction, F1, secondary-cascade or overhead targets. PC results are observational and the remediation ranking is heuristic. The remaining Kubebuilder, counterfactual and isolated Chaos Mesh work is listed in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
