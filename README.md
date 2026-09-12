# Project Charter: Causal AI-Driven Self-Healing Kubernetes Control Plane

---

## 1. Problem Definition & Research Gap

### 1.1 The Problem
Modern microservice architectures are highly distributed and deeply interdependent. A single failure in an underlying backend service (e.g., a database connection lock or thread pool starvation) rapidly cascades upward to user-facing applications. Standard self-healing mechanisms natively built into orchestrators—such as Kubernetes Liveness/Readiness Probes or Horizontal Pod Autoscalers (HPA)—are fundamentally flawed due to their **reactive and correlation-based** design:

* **Alert Storms & Correlation Blindness:** When a primary database fails, dozens of dependent microservices throw errors simultaneously. Traditional monitoring platforms trigger alerts across all affected services, masking the true source of the outage.
* **Destructive Remediation:** Automated systems frequently restart the container emitting the highest volume of errors (typically the frontend API gateway). This action consumes critical compute resources, fails to address the underlying database failure, and prolongs overall downtime.
* **Elevated Mean Time To Recovery (MTTR):** Site Reliability Engineers (SREs) are forced to manually parse distributed logs and traces across disparate systems to isolate the root cause, resulting in costly operational downtime.

### 1.2 The Research Gap & Academic Innovation
Current commercial and academic AIOps platforms heavily rely on **Supervised Machine Learning** models (e.g., Random Forests, LSTMs trained on historical failure logs).

* **The Flaw in Current Research:** Supervised models require extensive labeled historical datasets of past system crashes to predict future failures. However, production microservice topologies continuously evolve with every CI/CD deployment. A supervised model trained on a historical architecture becomes obsolete as soon as network routes, dependencies, or codebases change.
* **Our Innovation:** This project addresses the research gap by implementing **Unsupervised Causal Inference** at runtime, utilizing Judea Pearl's do-calculus and the PC (Peter-Clark) Algorithm. Rather than relying on static historical crash data, our control plane dynamically constructs a Directed Acyclic Graph (DAG) from live, distributed network traces and telemetry. This allows the system to mathematically isolate true root-cause causation from cascading correlation in real time without prior model training on past failures.

---

## 2. Solution & Technical Architecture

The proposed system is an autonomous, out-of-band Kubernetes Control Plane that predicts pending failures, isolates the root-cause container, and executes mathematically validated remediation actions.

    +-----------------------------------------------------------------------------------+
    |                                KUBERNETES CLUSTER                                 |
    |                                                                                   |
    |  +------------------+     Distributed Traces     +-----------------------------+  |
    |  |   Microservice   | -------------------------> |        THE OBSERVER         |  |
    |  |    Workloads     |     & Time-Series Metrics  | (OpenTelemetry / Prometheus)|  |
    |  +------------------+                            +-----------------------------+  |
    |           ^                                                     |                 |
    |           | Remediation                                         | Live Telemetry  |
    |           | Commands                                            v                 |
    |  +------------------+     Execution Payloads     +-----------------------------+  |
    |  |    THE ACTOR     | <------------------------- |      THE CAUSAL BRAIN       |  |
    |  |  (Go Operator)   |                            |     (Python ML Engine)      |  |
    |  +------------------+                            +-----------------------------+  |
    +-----------------------------------------------------------------------------------+


### 2.1 Decoupled Component Architecture

#### A. The Observer (Telemetry & Observability Layer)
* **Function:** Continuously captures high-resolution system metrics and distributed network calls across cluster workloads.
* **Implementation:** Deploys OpenTelemetry auto-instrumentation agents alongside Prometheus. It aggregates CPU/memory usage, HTTP status codes, p99 latency distributions, and distributed trace headers (trace_id, span_id) into a centralized time-series format.

#### B. The Causal Brain (Python Machine Learning Engine)
* **Function:** Converts real-time telemetry into a causal dependency graph, isolates the root-cause pod, and evaluates counterfactual recovery scenarios.
* **Implementation:** A Python-based microservice that runs Causal Discovery algorithms (e.g., the PC Algorithm via pgmpy or CausalML). It calculates counterfactual probabilities to evaluate potential intervention outcomes before execution: `P(System Recovery | do(Action))`

#### C. The Actor (Go Kubernetes Operator)
* **Function:** Serves as the execution engine within the Kubernetes control plane.
* **Implementation:** A custom controller developed in Go using the Kubebuilder framework. It listens for remediation payloads emitted by the Causal Brain via secure internal APIs and executes declarative state mutations on the cluster.

---

## 3. DevOps Toolchain & Core Technologies

| Tool / Technology | Primary Purpose in Project Lifecycle |
| :--- | :--- |
| **Terraform** | Declaratively provisions underlying cloud infrastructure, virtual machines, and networking rules. |
| **Ansible** | Bootstraps Kubernetes nodes (kubeadm) and CNI plugins. Manages OS-level configuration, automated configuration drift correction post-chaos experiments, and out-of-cluster infrastructure setup. |
| **Docker & Kubernetes** | Containerizes system microservices, the ML engine, and the Go Operator; manages orchestrator state. |
| **OpenTelemetry** | Auto-instruments cluster workloads to capture high-resolution distributed traces and HTTP request headers. |
| **Prometheus & Grafana** | Serves as the time-series metric engine and visualizer for live DAGs, latency metrics, and system state. |
| **Python (FastAPI, pgmpy)** | Powers the Causal Brain microservice, handling API endpoints, telemetry ingestion, and PC Algorithm DAG generation. |
| **Go & Kubebuilder** | Frameworks used to scaffold and build the custom Kubernetes Operator (The Actor) to execute cluster mutations. |
| **Chaos Mesh** | Injects controlled faults (e.g., resource starvation, network latency/partitions) to evaluate root-cause accuracy. |
| **Jenkins** | Automates the CI/CD pipeline, executing integration testing, container builds, and zero-downtime cluster deployments. |

---

## 4. Work Breakdown Structure & Execution Timeline

The 10-week development plan is structured into four phases:

    Phase 1: Foundation (W1-2)  ──► Phase 2: Telemetry & Scaffold (W3-4)
                                              │
    Phase 4: Chaos & Defense (W8-10) ◄── Phase 3: AI Engine & Remediation (W5-7)

### Phase 1: Infrastructure Foundation & Baseline (Weeks 1-2)
* Establish reproducible cluster environments via Terraform and Ansible.
* Deploy Jenkins CI/CD pipelines and Helm charts for observability tools (Prometheus/Grafana).
* Deploy target benchmark microservices.

### Phase 2: Telemetry Collection & Operator Scaffold (Weeks 3-4)
* Configure OpenTelemetry trace propagators and build Python data pipelines.
* Scaffold the Python FastAPI ML service and the Go Operator using Kubebuilder.
* Install Chaos Mesh for controlled failure injection.

### Phase 3: The Causal AI Engine & Remediation Logic (Weeks 5-7)
* Implement the PC Algorithm to generate the Directed Acyclic Graph (DAG).
* Develop counterfactual traversal logic to isolate the root cause.
* Program the Go Operator to execute compute (scaling/restarting) and network (isolation) remediation actions.

### Phase 4: Chaos Testing, Evaluation & Presentation (Weeks 8-10)
* Execute resource fault and network partition testing via Chaos Mesh.
* Extract quantitative metrics (MTTR, Precision, Recall) from Prometheus.
* Finalize Grafana dashboards and project documentation.

---

## 5. Systems Evaluation & Metrics Framework

### 5.1 Experimental Baselines
* **B1: Unmanaged K8s** (Standard Liveness/Readiness Probes & HPA)
* **B2: Rule-Based AIOps** (Static Threshold Automation)
* **B3: Causal AI (Proposed)** (Live DAG Root-Cause Isolation + Remediation)

### 5.2 Chaos Injection Scenarios (Via Chaos Mesh)
* **Class A: Deep-Resource Contention:** Memory leak leading to CPU throttling in backend DB.
* **Class B: Network Degradation:** 500ms latency and 20% packet loss causing retry storms.
* **Class C: Dependency Partition:** Network disconnect to caching node forcing DB overload.

### 5.3 Formal Evaluation Metrics

#### A. System Recovery
* **Mean Time To Recovery (MTTR):** Target >= 65% reduction compared to Baseline B1.
* **Time To Diagnose (TTDi):** Time required to isolate the specific root-cause container.

#### B. Machine Learning Accuracy
* **Precision:** TP / (TP + FP)
* **Recall:** TP / (TP + FN)
* **F1-Score:** Target >= 0.88 across all Chaos Classes.

#### C. Remediation Safety & Overhead
* **Secondary Cascade Rate (SCR):** Ensure automated actions cause < 2% secondary outages.
* **Control Plane Overhead:** Maintain ML Engine and Operator footprint < 3% of cluster capacity.