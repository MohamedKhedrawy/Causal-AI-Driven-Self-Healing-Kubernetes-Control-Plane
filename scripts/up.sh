#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
"$ROOT/scripts/preflight.sh"
"$ROOT/scripts/host-tuning.sh"
"$ROOT/scripts/bootstrap-kubernetes.sh"
log 'Provisioning AWS APIs exclusively through LocalStack'
terraform -chdir="$ROOT/terraform" init -input=false
terraform -chdir="$ROOT/terraform" apply -input=false -auto-approve \
 -var="region=$AWS_REGION" -var="cluster_name=$CLUSTER_NAME" \
 -var="project=$CLUSTER_NAME" -var="node_count=$NODE_COUNT"
if [[ ! -s "$ROOT/.kube/local-provider.yaml" ]]; then
 lstk aws eks wait nodegroup-active --cluster-name "$CLUSTER_NAME" --nodegroup-name "$CLUSTER_NAME-workers"
fi
"$ROOT/scripts/kubeconfig.sh"
cluster_guard
kubectl wait --for=condition=Ready nodes --all --timeout=180s
kubectl apply -f "$ROOT/k8s/namespaces.yaml"
"$ROOT/scripts/configure-nodes.sh"
"$ROOT/scripts/observability.sh" --full
"$ROOT/scripts/demo.sh" --tracing
"$ROOT/scripts/boutique.sh"
"$ROOT/scripts/build-research.sh"
"$ROOT/scripts/research.sh"
"$ROOT/scripts/access.sh" start
"$ROOT/scripts/smoke.sh"
"$ROOT/scripts/boutique-smoke.sh"
log 'STATUS: deployed and verified. Online Boutique: http://127.0.0.1:8088'
