# Causal AI — AWS-style infrastructure running locally

**LocalStack Ultimate + Terraform AWS provider + local EKS (k3d/K3s) + Docker ECR + Helm + optional Ansible/Jenkins.**

This project is designed for the course project *Causal AI-Driven Self-Healing Kubernetes Control Plane*, not as production AWS infrastructure. It keeps the **AWS APIs and IaC** your course covers, but the compute resources are **real containers running on your Linux Mint laptop**.

> **Current hardware-specific default:** your i5-8265U / 11 GiB RAM laptop should use **ONE EKS managed worker** initially. `t3.medium` in a LocalStack node group is AWS **metadata**, not a guarantee of extra memory or physical cores. With only ~4.4 GiB available and swap already in use, close memory-heavy applications before running the project. Add services separately and export experiment data promptly.

## What this repository creates

| Layer | Provisioned by | Function / status |
|---|---|---|
| AWS-style VPC, 2 AZ subnets, IGW, route table | Terraform AWS resources via LocalStack | Simulated cloud network configuration; NOT actual Docker packet routing |
| Security group, IAM cluster/node roles + policy attachments | Terraform via LocalStack | AWS course artifacts; don't assume AWS IAM enforcement/security-group packet filtering locally |
| AWS EKS cluster + managed node group | Terraform via LocalStack | **Real k3d/K3s control plane and worker containers**, 1 worker default |
| Three local ECR repositories | Terraform via LocalStack | Registry for benchmark / future causal-brain / future actor images |
| S3 results bucket | Terraform via LocalStack | Additional emulated results storage; always export to local disk as authoritative copy |
| Namespaces + quota | kubectl | `demo`, `observability`, `causal-system`, `chaos-testing` |
| Three tiny benchmark microservices | Docker + LocalStack ECR + Helm | `gateway → backend → store` (synthetic in-memory store, **not** final research benchmark) |
| Prometheus | Own minimal Helm chart | Metrics from benchmark + Prometheus itself; starts by default |
| Grafana | Own Helm chart, **optional** | Connects to Prometheus; only local port-forward |
| OpenTelemetry Collector + Tempo | Own Helm chart, **optional** | OTLP/HTTP traces from demo; Tempo ephemeral `emptyDir` storage |
| Python Causal Brain + Go Operator deployments | Scaffolded Helm chart, disabled | Real images, controller implementation, CRDs and causal inference must be supplied by your team |
| Chaos Mesh | Separate opt-in script | Privileged runtime; requires experimental validation on k3d; **not installed by default** |
| Jenkins | Jenkinsfile only | Run externally; no Jenkins controller scheduled on the laptop cluster |
| Ansible | `ansible/site.yml` optional | Local host/toolchain orchestration; managed EKS worker containers are **not** SSH-based VMs |

## Prerequisites (Linux Mint)

Your existing `lstk` and Docker are installed. Ensure these commands are available:

```bash
lstk --version
docker version
terraform version
aws --version
kubectl version --client
helm version
python3 --version
curl --version
```

Optional: `ansible-playbook --version`, `openssl version`, `make --version`.

1. Activate your **LocalStack Ultimate** trial and start LocalStack with `lstk start` in a terminal.
2. Make sure the Docker daemon is running and your user has Docker access.
3. Confirm `lstk aws sts get-caller-identity` shows mock account `000000000000`. Your prior `lstk aws eks list-clusters` returning `{ "clusters": [] }` was already a successful API response.
4. Free as much RAM as possible. The minimal installation includes **LocalStack + EKS control plane + one worker + Prometheus + three tiny Python services**, not Grafana/Tempo/Jenkins/Chaos Mesh.

**LocalStack startup is also defined as code:** `.lstk/config.toml` selects the AWS emulator on port `4566` and enables supported persistence. Run `lstk start` **from the repository directory** to use it. If you already started LocalStack elsewhere, you may continue with the existing working instance; don't restart it merely to change configuration until you have exported your results. Pin the image tag after confirming compatibility. EKS persistence is only partial.

**Real AWS safety:** all Terraform AWS endpoints in `terraform/provider.tf` are hardcoded to `http://127.0.0.1:4566`. Scripts reject nonlocal endpoints, unset AWS profiles, replace credentials with `test`, and verify mock account `000000000000`. This repo isn't a template to apply directly against real AWS: it lacks real AWS NAT/ingress/security hardening and the local EKS networking model differs from an AWS VPC.

## Fast setup

```bash
unzip causal-localstack-iac.zip
cd causal-localstack-iac
cp .env.example .env
# Edit NODE_COUNT=1, CLUSTER_NAME=causal-lab if needed
nano .env

lstk start                            # if not running; returns when ready
./scripts/preflight.sh                # validates local-only account + RAM
./scripts/up.sh                       # AWS Terraform → local EKS → ECR → Helm
./scripts/smoke.sh                    # gateway → backend → store + /metrics
```

Alternatively, after installing Ansible locally:

```bash
ansible-playbook -i localhost, ansible/site.yml
```

The primary `up.sh` uses `terraform apply -auto-approve` **ONLY on a provider hardwired to LocalStack**. No EC2 or EKS resources will be provisioned in your real AWS Academy account. It is repeatable *while LocalStack's emulated state and Terraform state are consistent*; it can rebuild demo images but may also reapply Helm releases.

### Inspect your course deliverables

```bash
source ./scripts/env.sh          # exports fake AWS credentials and isolated kubeconfig
lstk aws eks list-clusters
lstk aws eks describe-nodegroup --cluster-name causal-lab --nodegroup-name causal-lab-workers
lstk aws ec2 describe-vpcs
lstk aws ecr describe-repositories
terraform -chdir=terraform output
./scripts/kubectl.sh get nodes -o wide
./scripts/kubectl.sh get pods -A
```

`source ./scripts/env.sh` is important when calling plain `kubectl` or `helm` yourself. Otherwise use `./scripts/kubectl.sh` for guardrails. The project kubeconfig lives under `.kube/config`, not `~/.kube/config`.

### Access metrics and dashboards (localhost only)

Prometheus is deployed during `up.sh`:

```bash
./scripts/kubectl.sh -n observability port-forward svc/prometheus 9090:9090
# http://127.0.0.1:9090
# Query: demo_requests_total
```

When free RAM permits, enable Grafana:

```bash
./scripts/observability.sh --grafana
cat .state/grafana-password
./scripts/kubectl.sh -n observability port-forward svc/grafana 3000:3000
# http://127.0.0.1:3000  (username admin, password as above)
```

For the optional complete **trace chain** (higher RAM consumption):

```bash
./scripts/observability.sh --tracing
./scripts/demo.sh --tracing --no-build   # reconnect benchmark to OTel Collector
./scripts/kubectl.sh -n observability get pods
```

This sends simple OTLP trace spans from our demo services → OpenTelemetry Collector → Tempo. Grafana automatically adds Tempo as a data source when tracing is enabled. Both Prometheus and Tempo use `emptyDir` and lose local data when pods are deleted.

### Fault injection and research components

Demo-only, deterministic *application-level* fault (works without privileged Chaos Mesh):

```bash
./scripts/kubectl.sh -n demo set env deployment/benchmark-store FAULT_MODE=fail
./scripts/smoke.sh  # expected to FAIL while store is intentionally broken
./scripts/kubectl.sh -n demo set env deployment/benchmark-store FAULT_MODE=none
./scripts/smoke.sh  # expected to recover
```

This tests a cascading-error chain but **does not prove causal inference or automatic remediation**. For advanced node/network faults, and only after checking Docker memory/privilege compatibility:

```bash
./scripts/chaos-install.sh --confirm-privileged
./scripts/kubectl.sh apply -f chaos/pod-kill.yaml
./scripts/kubectl.sh -n chaos-testing get podchaos
```

**Do not run Chaos Mesh by default on the 11 GiB laptop.** Its privileged daemon may be incompatible with k3d-specific containerd mounts or security restrictions; if this happens, use demo faults and run final privileged chaos experiments on a larger machine. Test only namespace `demo`.

The Helm scaffold for actual code is disabled until **your team supplies two images**:

```bash
# Real images must exist and start successfully with these contracts:
# Brain: HTTP port 8000. Actor: uses CAUSAL_BRAIN_URL, REMEDIATION_NAMESPACE,
# REMEDIATION_DRY_RUN; the role limits mutations to demo namespace.
# Deploy both when your team has built the real images:
BRAIN_IMAGE=your-brain-repository:tag ACTOR_IMAGE=your-actor-repository:tag ./scripts/research.sh
# For just the brain, set only BRAIN_IMAGE. Subsequent calls replace Helm values,
# so supply both images again when adding the actor.
```

The Go controller still needs its real Kubebuilder-generated CRDs and RBAC for watching any custom resources. The scaffold contains limited permissions for `deployments`/`pods` in `demo`; this is not an implemented operator or a generic cluster-admin grant.

### Archive experiment evidence

```bash
./scripts/export-results.sh
# Host-side copies: results/<UTC timestamp>/{nodes,pods,events}.json,
# plus docker-stats and host-memory; also attempts an emulated S3 upload.
```

For your paper, run B1 (native K8s), B2 (rule-based remediation) and B3 (causal AI) with **identical fault severity, load and instrumentation**. Archive time-stamped Prometheus series, traces and benchmark logs from real tests. The scripted store isn't a real DB and is only a deployment smoke test. MTTR improvements, F1 and overhead remain **unmeasured research outcomes**.

### Teardown and sandbox resets

```bash
./scripts/down.sh      # type DESTROY to confirm Terraform destroy
# ./scripts/down.sh --yes  # only for an intentional, unattended local teardown
```

If the **LocalStack daemon loses its resource state** while `terraform/terraform.tfstate` still exists, Terraform and the emulator no longer agree. First inspect Docker containers and LocalStack resources, and only when the old emulator resources are definitely absent:

```bash
./scripts/reset-state.sh --lost-emulator-state
./scripts/up.sh
```

`reset-state.sh` intentionally requires explicit confirmation and refuses when known project EKS/VPC resources still exist. **Never delete a valid Terraform state file to fix a normal planning error.** The behavior of LocalStack persistence and containers depends on its version/configuration, so **do not rely on emulated S3 as the only copy of research results**.

## Course mapping and trade-offs

| Course topic | Implementation |
|---|---|
| AWS EC2/VPC/IAM/ECR/EKS/S3 | Real AWS CLI calls and AWS provider resource models; requests routed to LocalStack |
| Infrastructure as Code | Terraform graph, variables, outputs, controlled apply/destroy |
| OS configuration / Ansible | Local tooling and orchestration playbook; no virtual EC2 SSH installation here |
| Containerization | Docker image built and pushed to the emulated ECR |
| Orchestration | Real Kubernetes node/pod scheduling through LocalStack EKS/k3d |
| Continuous delivery | Helm charts; optional external Jenkins pipeline |
| Monitoring | Prometheus, optionally Grafana; traces through OTLP/Tempo |
| Reliability experiments | Demo dependency faults now; operator/chaos experiments later |

**Key boundary:** AWS resources like subnets, route tables and security groups are simulated *API objects*. The EKS nodes and workloads are *real Linux containers*, not EC2 VMs with independent kernels. Their actual resource constraints are set by your host and Docker, not the advertised EC2 `instance_type`. Do not use these data to claim real cloud-network latency, instance failure-domain isolation, or CPU-credit behavior.

## Troubleshooting

- `No AWS profile found` from `lstk aws`: run `lstk setup aws` if desired; the key requirement is that `lstk aws sts get-caller-identity` returns `000000000000`. No AWS Academy keys are used.
- Terraform cannot connect: `lstk start`, `lstk status`, then `curl http://127.0.0.1:4566/_localstack/health`.
- Docker ECR `push` fails: LocalStack must be reachable on port 4566 and the registry hostname `*.localhost.localstack.cloud` must resolve to localhost. Check Docker TLS/certificate/DNS handling; follow LocalStack's current ECR documentation rather than globally disabling Docker TLS verification.
- Terraform errors on EKS/node group: inspect `lstk aws eks describe-cluster --name causal-lab`, `lstk aws eks describe-nodegroup ...`, `docker ps`, and `lstk logs`. The emulator's API compatibility may differ from AWS and between releases.
- `kubectl` cannot authenticate: regenerate only the isolated config with `./scripts/kubeconfig.sh` and run `source ./scripts/env.sh` in the same terminal as `kubectl`.
- Pods in `ImagePullBackOff`: inspect `./scripts/kubectl.sh -n demo describe pod ...`, check ECR repository URL and LocalStack registry access from its managed node containers.
- Pods OOMKilled or slow: `docker stats --no-stream`, `free -h`, `./scripts/kubectl.sh get pods -A`. Remove optional Grafana/tracing and reduce load; adding more Docker workers cannot create more RAM.
- `helm` chart errors: use `make lint`, inspect `helm template` output, and consult Kubernetes pod events.

## External reference documentation

- https://docs.localstack.cloud/aws/services/eks/
- https://docs.localstack.cloud/aws/services/ecr/
- https://docs.localstack.cloud/aws/connecting/infrastructure-as-code/terraform/
- https://docs.localstack.cloud/aws/services/ec2/

After the first successful `terraform init`, commit the generated `terraform/.terraform.lock.hcl` to Git so your team uses the same AWS provider build. It is intentionally not pre-generated here because Terraform isn't installed in this generation workspace.

**Validation commands:**

```bash
./scripts/check.sh                # local static tests (needs Terraform and Helm binaries)
python3 -m unittest discover -s tests -v
```

**Validation status:** generated code has been checked for static Bash syntax, Python syntax and YAML parsing, and can be locally rechecked with `terraform fmt`, `terraform validate`, and `helm lint`. It has **not** been executed against your paid LocalStack Ultimate trial from this workspace, so it is a ready-to-try starter rather than a guaranteed deployment. This distinction especially matters for Terraform EKS API coverage, ECR Docker TLS/DNS, and k3d privileged Chaos Mesh behavior.
