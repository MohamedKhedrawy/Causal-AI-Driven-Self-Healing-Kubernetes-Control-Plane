# Restart and storage

This lab uses **one K3s control-plane node and one worker**, plus a K3d load-balancer container. LocalStack emulates AWS APIs and attaches to these real Docker-backed Kubernetes nodes using its supported `MANAGED_K8S_PROVIDER=local` mode; it does not create EC2 virtual machines or a production AWS EKS control plane. `NODE_COUNT=1` records the one-worker laptop profile. The persistent K3d bootstrap explicitly creates one worker; it does not include the control-plane node in that count.

## Startup and shutdown

The host Docker daemon is enabled at boot. `/etc/systemd/system/causal-lab.service` starts the saved LocalStack container, waits for its API, starts the three saved K3d containers, refreshes the saved backend endpoint, regenerates only the isolated kubeconfig, reconciles node registry settings, and waits for the saved workloads. It runs as `term` with Docker access. It retries failed startup attempts. It does not apply Terraform, reinstall charts, rebuild/download images, or require the Windows source mount at startup. It reads saved Terraform outputs to load the ECR snapshot and check registry manifests before starting nodes; if a manifest is absent, it republishes the existing host-cached image.

The unit's shutdown action stops LocalStack while Kubernetes is still reachable so AWS state can be saved, then stops only the project's K3d containers. The host's existing Kind cluster, n8n, PostgreSQL and Jenkins are not managed by these scripts. Project containers have reserved Docker network addresses (recorded in `.state/runtime.json`) to keep the Kubernetes endpoint and ECR mapping stable, and `unless-stopped` policies and LocalStack has `AutoRemove=false`, `PERSISTENCE=1`, and `MANAGED_K8S_PROVIDER=local`. EKS workload snapshots are disabled: the independently retained K3s disks are authoritative.

`/home/term/.config/systemd/user/causal-lab-access.service` maintains localhost browser access. It is enabled permanently and user lingering is enabled, so it can start before login and continue after logout. It waits for Kubernetes and reconnects forwards after pod changes. Logs: `journalctl --user -u causal-lab-access.service`. Kernel file-watch limits persist in `/etc/sysctl.d/90-causal-lab.conf`.

Useful commands from the project directory:

```bash
./scripts/runtime.py status
systemctl status causal-lab.service
./scripts/access.sh status
./scripts/kubectl.sh get nodes -o wide
./scripts/kubectl.sh get deploy,pvc -A
```

An administrator can use `systemctl stop causal-lab.service` to cleanly stop this lab, and `systemctl start causal-lab.service` to resume it. The equivalent user-owned scripts are `./scripts/suspend.sh` and `./scripts/resume.sh`; after a direct resume, `./scripts/access.sh start` enables browser access. Normal laptop shutdown/startup uses the installed units automatically. Startup needs Docker, existing container images/volumes, this project path, and a valid LocalStack entitlement; do not delete them. The saved units contain absolute paths. After moving the project or changing CLI installation paths, rerun `./scripts/install-startup.sh`.

## Where files live

| Content | Location |
|---|---|
| Infrastructure code, charts, scripts, Python brain and Go actor | `/home/term/Downloads/causal-localstack-iac/` |
| Original Online Boutique source | `/media/term/Windows/microservices-demo/` |
| Terraform resource state and backup | `terraform/terraform.tfstate`, `terraform/terraform.tfstate.backup` under the project |
| Project environment and LocalStack profile | `.env`, `.lstk/config.toml` under the project |
| Isolated Kubernetes access config | `.kube/config` under the project |
| Grafana admin password | `.state/grafana-password` under the project; do not publish |
| Raw experiments and measurements | `results/experiment-*/` under the project |
| Verification, exports and migration backups | `.state/` and `.state/backups/` under the project |
| LocalStack AWS API state, local S3/ECR data | `/home/term/.cache/lstk/volume/localstack-aws/`, mounted at `/var/lib/localstack` |
| Kubernetes database, node runtime and workload persistent files | Host bind mounts under the project `.state/k3s/{server,worker}/`; temporary node volumes and host image cache also use `/var/lib/docker/` |
| Monitoring, Redis and brain data inside the worker | `/var/lib/rancher/k3s/storage/causal-lab/{prometheus,grafana,tempo,redis-cart,brain}/` |
| Host path containing those five directories | `/home/term/Downloads/causal-localstack-iac/.state/persistent-data/` |
| K3s control-plane database inside server | `/var/lib/rancher/k3s/server/db/` (host: project `.state/k3s/server/server/db/`) |
| Exact container names and data migration inventory | `.state/runtime.json`, `.state/persistence-migration.json` under the project |

`scripts/prepare-data.py` sets the expected non-root owner on each data directory because Kubernetes does not change hostPath ownership through fsGroup. The five PVCs use prebound local persistent volumes with `Retain` reclaim policy and affinity to the existing worker. Prometheus/Grafana/Tempo and brain PVCs also have Helm keep annotations. These are single-laptop, single-worker disks: they survive pod replacement and normal host restarts, but do not replicate data or survive deleting the project state directories or a disk failure. PVC capacity is declarative for these host paths, not a filesystem quota.

Redis uses an append-only file with one-second fsync. The brain atomically checkpoints bounded observations approximately every 15 seconds and on graceful process shutdown (an abrupt stop may lose the latest interval): 120 probe samples, up to 5,000 spans, trace edges, counters and episode number. Current health, failure streaks and remediation proposals always start fresh. It reports checkpoint status and restored sample/span counts at `/status`. Pre-migration ephemeral data was copied before switching volumes; the old brain's in-memory history was not durable and starts accumulating with the checkpoint-enabled deployment.

Persistence does not mean unlimited history: Prometheus retains two hours of metrics and Tempo one hour of traces. Experiment files remain until explicitly deleted. Kubernetes manifests, ConfigMaps, Secrets, Helm releases and actor annotations live in the control-plane database. Container images are also cached on the host and in node containerd storage. Do not run `docker system prune --volumes` or Terraform destroy if you want to retain the lab.

## Why Kubernetes uses the local provider

The initial restart test exposed that LocalStack's embedded managed K3s restore deletes and recreates its nodes and anonymous volumes. Enabling workload persistence additionally uses Velero, which is unnecessary for preserving an existing single-laptop cluster. The final configuration therefore uses the documented existing-cluster provider, with a dedicated X509 kubeconfig mounted into LocalStack. Kubernetes is a real, persistent K3d/K3s runtime with one control-plane and one worker. LocalStack owns the emulated EKS API record. The physical worker is retained and managed by K3d; there is no AWS managed node group in this mode. `manage_node_group=false` is the Terraform default because managed node-group provisioning does not support this attached runtime. To change physical capacity, reconcile the K3d runtime; an optional embedded-provider profile can enable the Terraform node-group resource separately.

The original telemetry and Redis emptyDir files were backed up before the test and restored onto the final host-backed volumes. Kubernetes workloads were reconciled from the saved charts after the test. The old managed cluster is no longer used. `scripts/bootstrap-kubernetes.sh` records the reproducible runtime creation command; ordinary boot never recreates the cluster. Its kubeconfig is project-specific and does not mount or edit the user's global Kubernetes configuration.

## Current integration boundaries

| Connection | Current behavior |
|---|---|
| Boutique and benchmark to OTel Collector | Seven instrumented Boutique services plus all three benchmark services produce observed traces |
| Collector to Tempo and Python brain | OTLP traces feed trace storage and the brain's observed dependency graph |
| Brain direct probes | Boutique frontend plus benchmark gateway, backend and store |
| Prometheus | Scrapes node/container metrics, benchmark, brain, actor and span metrics |
| Brain to Prometheus | A URL is configured, but the current Python implementation does **not** query it or consume all pods' CPU/memory |
| Go actor to Python brain | Polls proposals; currently dry-run |
| Go actor to Kubernetes | Restricted get/patch permissions for benchmark gateway/store only; controlled experiments can enable fault clear |
| Ad, cart, shipping and Redis | Not fully instrumented for brain trace analysis; no general Boutique remediation policy |

The Python engine is a working research prototype: actual probes, OTLP trace topology, bounded observational PC-stable inference and one controlled benchmark repair policy. It is not a completed general causal self-healing engine and does not identify counterfactual intervention probabilities. Infrastructure restart configuration does not change those research limits.

LocalStack references: [existing Kubernetes provider](https://docs.localstack.cloud/aws/services/eks/#use-an-existing-kubernetes-installation), [persistence](https://docs.localstack.cloud/aws/developer-tools/snapshots/persistence/) and [EKS persistence configuration](https://docs.localstack.cloud/aws/customization/configuration-options/). Local persistent volumes follow [K3s node-local storage](https://docs.k3s.io/add-ons/storage) semantics.

The Linux root filesystem currently has about 1.5 GiB free. The runtime data lives on that filesystem, even though the original app source is on the Windows volume. Reclaim space before adding workloads or rebuilding images; kubelet uses an absolute 1 GiB disk-pressure watermark. Normal resume does not reject unchanged node configuration solely for being below the 1.5 GiB provisioning threshold.
