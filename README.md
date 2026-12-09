# Causal AI lab: Online Boutique on LocalStack

A runnable local infrastructure and self-healing research prototype for the project in `context/`. Terraform provisions AWS-style resources through LocalStack; real Docker-backed K3s nodes run Online Boutique, telemetry, a Python FastAPI analysis service, and a Go remediation controller.

The [verification record](docs/VERIFICATION.md) contains the measured results. The [runbook](docs/RUNBOOK.md) covers architecture, access, recovery, host configuration, experiment interpretation and remaining research work.

## Use the running deployment

| Service | Address |
|---|---|
| Online Boutique | http://127.0.0.1:8088 |
| Grafana dashboard | http://127.0.0.1:3000/d/causal-lab |
| Prometheus | http://127.0.0.1:9090 |
| Causal Brain API | http://127.0.0.1:8000/docs |
| Trace topology and PC analysis | http://127.0.0.1:8000/graph |
| Controller status | http://127.0.0.1:8081/status |

Grafana username: `admin`. Its generated password is in `.state/grafana-password`.

```bash
./scripts/access.sh status      # browser access starts automatically at boot
./scripts/boutique-smoke.sh     # verify catalog, cart and complete a demo purchase
./scripts/smoke.sh              # verify the separate controlled-fault benchmark
./scripts/experiment.sh         # controlled B1/B2/B3 trials, then restore dry-run
./scripts/export-results.sh    # host evidence plus an emulated S3 copy
```

## Reproduce the deployment

Requires LocalStack with EKS support, Docker access, k3d 5.9.0 (cached in `.state/bin/k3d`), Terraform >=1.6, AWS CLI, kubectl, Helm, Python 3 with PyYAML, Go >=1.22, curl, openssl, at least 1.5 GiB free disk and sufficient memory for the full laptop profile. The existing `.env` selects one worker. The default application source path is `/media/term/Windows/microservices-demo`; change `BOUTIQUE_SOURCE` if needed.

```bash
# Reconcile the already configured persistent lab:
./scripts/up.sh
./scripts/check.sh
```

The installed boot services resume the existing deployment automatically. `up.sh` is for explicit reconciliation, not routine reboot. The LocalStack profile attaches to the dedicated persistent K3d runtime using `.kube/local-provider.yaml`; initial runtime creation is recorded in `scripts/bootstrap-kubernetes.sh`. `up.sh` reconciles Terraform, namespaces, node configuration, telemetry, the benchmark, Online Boutique and the research components, starts local access, and runs both smoke tests. It uses the chart from the local application checkout and its matching official v0.10.5 images. It builds and publishes the benchmark, brain and actor to LocalStack ECR. The load generator is disabled, and the controller starts in dry-run mode.

All Terraform endpoints are hardcoded to localhost:4566. Scripts replace AWS credentials with `test`, check mock account `000000000000`, and use `.kube/config` without replacing the user's existing Kubernetes contexts. Node configuration is limited to this project's Docker-backed nodes. The file-watch host fix is described in the runbook.

## Research scope

The lab has two experiment paths. The controlled benchmark uses the legacy Go actor under `research/actor/`. The Online Boutique matrix uses Prometheus-derived signals, the Brain's service-level PC decision and a harness that applies the assigned action with Kubernetes. Run `python3 experiments/analyze.py` to regenerate [the matrix summary](results/summary.md), including the sensitivity to archived Class A misses.

Run `python3 experiments/build_table.py` before building the Brain image. Its ranking uses empirical intervention frequencies and Wilson intervals from the trial data. The A/B/C to fault-kind mapping is provisional until the VM's live `/causal-decision` output is checked for each fault.

The Kubebuilder-style operator in `research/operator/` requires Go 1.23 or newer for local builds and includes the generated Remediation CRD. The poller requires a confirmed decision and an eligible action for an allow-listed target. The controller starts in dry-run mode. Kubernetes deployment and live recovery tests remain pending. `Jenkinsfile` provides CI stages for Python, Terraform, Helm, Go and Docker.

See the [system design and evaluation](docs/system-design-and-evaluation.pdf) for results and acceptance evidence, and the [project documentation](docs/project-documentation.pdf) for operation and deployment context. The [DEPI DevOps infographic](docs/depi-devops-infographic.pdf) is also available as a [presentation PNG](docs/depi-devops-infographic.png). The [original project charter](docs/PROJECT_CHARTER.md) describes the proposed scope.

## Teardown

`./scripts/down.sh` asks for `DESTROY`, then removes the project's emulated AWS resources. The attached K3d runtime and host data are retained; disable the boot services when decommissioning the lab. Export evidence first. It leaves unrelated Docker workloads, the host Jenkins, and other Kubernetes clusters running.

Reference implementation details: [LocalStack EKS documentation](https://docs.localstack.cloud/aws/services/eks/) and [Online Boutique upstream](https://github.com/GoogleCloudPlatform/microservices-demo).

Restart settings, exact storage paths, node counts and engine connection boundaries are documented in [docs/RESTART_AND_STORAGE.md](docs/RESTART_AND_STORAGE.md).
