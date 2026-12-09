# LocalStack Online Boutique lab

Run `./scripts/up.sh` from this directory to reconcile the complete local deployment. LocalStack must already be running (`lstk start`). The app chart is read from `BOUTIQUE_SOURCE`, default `/media/term/Windows/microservices-demo`. The source checkout is preserved. Its only tracked changes at inspection were executable file modes. This deployment uses the chart's matching official v0.10.5 images, rather than recompiling ten language runtimes on the laptop. Custom application source changes require rebuilt images and a corresponding `images.repository` / `images.tag` override passed to `scripts/boutique.sh`.

## Open the running system

- Storefront: http://127.0.0.1:8088
- Grafana: http://127.0.0.1:3000/d/causal-lab — user `admin`, password in `.state/grafana-password`.
- Prometheus: http://127.0.0.1:9090
- Causal Brain API: http://127.0.0.1:8000/docs
- Trace topology and observational discovery: http://127.0.0.1:8000/graph
- Controller status: http://127.0.0.1:8081/status

Port 8080 is occupied by the host's existing Jenkins. `scripts/access.sh start` creates a user service to maintain localhost-only port forwards across pod rollouts. Use `scripts/access.sh status` or `stop`. The installed service persists across reboot; user lingering enables access before login. It restarts failed forwards automatically. Normal client port-forward log messages are in `journalctl --user -u causal-lab-access`.

## Components and boundaries

Terraform manages VPC, subnets, routes, IAM, EKS, ECR repositories and S3 through localhost:4566. The final restart-safe setup attaches LocalStack to a persistent two-node K3s cluster through its existing-cluster provider; the physical worker is managed by K3d, not an emulated managed node group. VPC, IAM and security group objects are emulated. Kubernetes pods execute in real Docker-backed K3s nodes. Existing Kind, GKE and other application contexts are preserved; scripts use `.kube/config`.

The `demo` namespace contains Online Boutique's 10 application services, Redis, and the separate 3-service controlled-fault benchmark. The upstream load generator is disabled. `observability` contains Prometheus, Grafana, OTel Collector and Tempo. `causal-system` contains the Python FastAPI brain and a compiled Go controller.

The collector sends traces to Tempo and the brain; its spanmetrics connector exposes request and duration metrics to Prometheus. Seven instrumented Boutique services enable their existing OTel implementation. The Java ad service, .NET cart and Redis are not newly auto-instrumented. Trace topology is derived from actual matching parent/child spans. The brain also probes frontend and the benchmark services.

PC-stable skeleton discovery uses Fisher-Z conditional independence tests (conditioning sets up to size two) and conservative collider orientation. It returns a partially oriented graph, leaves ambiguity intact, and reports insufficient variation. It assumes linear Gaussian, causally sufficient, faithful IID data. Live laptop latency violates some assumptions; the graph is exploratory. It does not estimate an identified `P(recovery | do(action))`. The separate remediation policy ranks failing dependencies using trace topology, with a clearly labeled declared-topology fallback. Its confidence is a heuristic policy score.

The Go controller polls decisions, checks proposal age and a deployment allowlist, uses Kubernetes resourceVersion concurrency checks, annotates applied decisions for deduplication, and enforces cooldown. Its Role grants only get/patch on `benchmark-store` and `benchmark-gateway` in `demo`. It starts in dry-run mode and cannot modify Boutique deployments. It is a small working controller, not a Kubebuilder-generated operator with CRDs, and both components run inside the cluster.

## Verification and experiments

```
./scripts/check.sh
./scripts/boutique-smoke.sh
./scripts/smoke.sh
./scripts/experiment.sh
./scripts/export-results.sh
```

The Boutique smoke test completes a purchase using a separate session and demo payment details. No real payment is processed by this sample app.

The experiment script runs three 60-second windows with the same store fault and 2 requests/second. B1 leaves native probes in charge; B2 illustrates a threshold policy restarting the symptom gateway; B3 temporarily enables the real controller's restricted fault-clear action. It restores dry-run and healthy workloads in a `finally` block. It saves per-request results, commands, brain decisions and controller logs under `results/experiment-<UTC>/`. Recovery requires a final run of at least three successes. Unrecovered trials are right-censored; their MTTR is unknown. Pilot 40-second windows were right-censored while Kubernetes was still completing the repair rollout; those raw records are preserved. The final comparison uses a 60-second window for every policy. One fault and a fixed run order cannot establish F1, a 65% MTTR improvement, <3% overhead, or general superiority over threshold policies.

## Host fixes and storage

`host-tuning.sh` raises kernel inotify limits through the user's existing Docker permission to resolve the observed containerd/webhook `too many open files` failure. The installed `/etc/sysctl.d/90-causal-lab.conf` preserves these values at boot; `up.sh` also checks them. Previous values are recorded when a change is required.

`configure-nodes.sh` changes only this project's K3s containers. It configures an HTTP mirror for the local ECR hostname and a startup hook that points that hostname to LocalStack's Docker-network address. The Host header must remain the ECR hostname, because LocalStack routes registry requests by that name. It also uses absolute 1 GiB disk eviction watermarks and 256 MiB minimum reclamation, with 99%/98% image GC thresholds; this avoids the observed default percentage eviction storm on the 109 GiB host filesystem. It refuses to change node configuration below 1.5 GiB available; a normal resume with unchanged settings only checks the existing configuration. These are disposable local lab settings; additional disk space remains advisable. Unrelated user data and Docker images are preserved.

Prometheus, Tempo, Grafana, Redis and brain observations use retained local persistent volumes. LocalStack saves AWS API state; independently retained K3s disks preserve the workloads. Boot and clean shutdown services are installed. See [restart and storage](RESTART_AND_STORAGE.md) for exact paths, retention limits, restart commands and integration boundaries. Local result files remain authoritative; S3 is an additional local emulated copy.

## Remaining research work

The deployment and controlled repair are executable. The full proposal additionally requires a Kubebuilder CRD/operator lifecycle, identified counterfactual intervention models, privileged Chaos Mesh memory/network scenarios on an isolated host, repeated randomized experiments, and statistical validation of the stated targets. Chaos Mesh is intentionally not installed by default on this 11 GiB shared laptop, as required by the supplied context. Jenkins uses the existing external host instance; `Jenkinsfile` supplies CI but no job credentials/configuration are changed.

To destroy only project resources, run `scripts/down.sh` and type `DESTROY`. Export results first. The script leaves the separate LocalStack daemon and unrelated services running.
