#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
python3 "$ROOT/scripts/runtime.py" start
# EKS restores asynchronously after the LocalStack HTTP health endpoint is ready.
for ((i=0;i<120;i++)); do
 status="$(lstk aws eks describe-cluster --name "$CLUSTER_NAME" --query cluster.status --output text 2>/dev/null || true)"
 [[ "$status" != FAILED ]] || die 'LocalStack EKS restore failed'
 [[ "$status" != ACTIVE ]] || break
 sleep 3
done
[[ "$status" == ACTIVE ]] || die 'Timed out waiting for saved EKS cluster'
"$ROOT/scripts/kubeconfig.sh"
for ((i=0;i<120;i++)); do
 if kubectl --request-timeout=3s get --raw=/readyz >/dev/null 2>&1; then break; fi
 sleep 2
done
kubectl wait --for=condition=Ready nodes --all --timeout=240s
"$ROOT/scripts/configure-nodes.sh"
# Wait for deployments already saved in Kubernetes; no Terraform, builds or downloads.
for namespace in kube-system observability demo causal-system; do
 kubectl -n "$namespace" rollout status deployment --timeout=240s
 done
python3 "$ROOT/scripts/live-ready.py"
log 'Saved local deployment is ready'
