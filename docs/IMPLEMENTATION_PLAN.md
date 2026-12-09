# Implementation status and research handoff

The requested local hosting phase and a functional research prototype are implemented. See `RUNBOOK.md` for commands and limitations, and `VERIFICATION.md` for the actual deployment evidence.

| Milestone | Implementation |
|---|---|
| LocalStack VPC, subnets, routes, IAM, EKS, worker, ECR, S3 | Terraform, mock AWS account only; persistent attached K3s runtime retains one worker; the incompatible emulated managed node group is disabled |
| Application | Local Online Boutique chart, matching release images, 11 ready app/Redis deployments, laptop resource profile |
| Controlled benchmark | Separate gateway → backend → store chain, built and pushed to local ECR |
| Observer | Prometheus, Grafana dashboard, OTel Collector, spanmetrics connector, Tempo; read-only cAdvisor metrics |
| Brain | FastAPI API, real probes, live trace topology, PC-stable skeleton with Fisher-Z tests and collider orientation |
| Actor | Compiled Go controller, get/patch RBAC for two demo deployments, allowlist, stale-decision rejection, cooldown and deduplication |
| Controlled evaluation | Reproducible B1 native probes, illustrative B2 symptom-first threshold rule, B3 live controlled-fault remediation; raw records and right-censoring |
| Evidence | Host-side JSON/logs/metrics/traces/resource snapshots and LocalStack S3 export |
| CI / orchestration | Jenkinsfile validation/build stages; Ansible invokes the full local reconciliation |

The original ten-week proposal includes further research, not established by a working deployment:

1. Replace/extend the small controller with Kubebuilder-generated CRDs, reconcile lifecycle and operator integration tests.
2. Identify a valid causal intervention model and validate counterfactual effects. Current PC assumptions and heuristic root-cause scores are explicit; no recovery probability is fabricated.
3. Run memory pressure, network delay/loss and dependency partition experiments through Chaos Mesh on an isolated host with adequate capacity. The supplied context prohibits installing it by default on this shared 11 GiB laptop.
4. Randomize and repeat trials across several faults, compare fair production-relevant policies, and estimate confidence intervals, precision, recall, F1, secondary cascade rate and overhead. Single local trials do not prove the numerical targets.
5. Move the brain/actor to an independent cluster or host to study a genuinely out-of-band control plane.

LocalStack VPC/security-group objects are teaching artifacts, not Docker packet filters. EC2 instance type metadata does not provide extra physical resources. K3s containers are retained through a dedicated persistent K3d runtime and attached to LocalStack EKS using its existing-cluster provider. Telemetry uses retained host-backed persistent volumes; the local filesystem copy of experiment evidence is authoritative.
