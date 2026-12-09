#!/usr/bin/env bash
# shellcheck shell=bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -f "$ROOT/.env" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.env"
fi
: "${AWS_REGION:=us-east-1}"
: "${CLUSTER_NAME:=causal-lab}"
: "${LOCALSTACK_ENDPOINT:=http://127.0.0.1:4566}"
: "${IMAGE_TAG:=v1}"
: "${ENABLE_GRAFANA:=false}"
: "${ENABLE_TRACING:=false}"
: "${NODE_COUNT:=1}"

# Prevent accidental use of real AWS credentials or endpoints even when the
# developer has AWS Academy profiles set globally.
if [[ "$LOCALSTACK_ENDPOINT" != "http://127.0.0.1:4566" && "$LOCALSTACK_ENDPOINT" != "http://localhost:4566" ]]; then
  echo "Refusing non-local LocalStack endpoint: $LOCALSTACK_ENDPOINT" >&2
  exit 2
fi
unset AWS_PROFILE AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export AWS_DEFAULT_REGION="$AWS_REGION"
export AWS_REGION
export AWS_ENDPOINT_URL="$LOCALSTACK_ENDPOINT"
export AWS_EC2_METADATA_DISABLED=true
export CLUSTER_NAME
export IMAGE_TAG
export ENABLE_GRAFANA ENABLE_TRACING
export KUBECONFIG="$ROOT/.kube/config"
KUBE_CONTEXT="localstack-$CLUSTER_NAME"

log() { printf '\n[causal-lab] %s\n' "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Missing command: $1"; }
localstack_guard() {
  local account
  account="$(lstk aws sts get-caller-identity --query Account --output text)" || die "LocalStack CLI/daemon unavailable; run 'lstk start' first"
  [[ "$account" == "000000000000" ]] || die "Expected LocalStack mock account 000000000000; got '$account'"
}
cluster_guard() {
  [[ -s "$KUBECONFIG" ]] || die "Missing local kubeconfig; run ./scripts/kubeconfig.sh"
  local current
  current="$(kubectl --kubeconfig "$KUBECONFIG" config current-context)"
  [[ "$current" == "$KUBE_CONTEXT" ]] || die "Wrong kubectl context: $current (expected $KUBE_CONTEXT)"
  # Ensure this kubeconfig matches the endpoint returned by the LOCAL emulator.
  # Docker bridge endpoints can differ across LocalStack/k3d versions.
  local server expected
  server="$(kubectl --kubeconfig "$KUBECONFIG" config view --minify -o jsonpath='{.clusters[0].cluster.server}')"
  expected="$(lstk aws eks describe-cluster --name "$CLUSTER_NAME" --query 'cluster.endpoint' --output text)"
  if [[ -s "$ROOT/.kube/local-provider.yaml" ]]; then
    # Existing-cluster mode authenticates with X509 directly. Verify the exact
    # private kubeconfig bind mounted into this project's LocalStack container.
    python3 - "$ROOT/.kube/local-provider.yaml" "$server" <<'LOCALGUARD'
import docker,sys,yaml
from pathlib import Path
path=Path(sys.argv[1]).resolve()
with path.open() as stream: config=yaml.safe_load(stream)
assert config['clusters'][0]['cluster']['server']==sys.argv[2], 'Unexpected local backend'
container=docker.from_env().containers.get('localstack-aws')
assert 'MANAGED_K8S_PROVIDER=local' in container.attrs['Config']['Env']
assert any(m['Source']==str(path) and m['Destination']=='/root/.kube/config' for m in container.attrs['Mounts'])
server=docker.from_env().containers.get('k3d-causal-lab-persistent-server-0')
address=server.attrs['NetworkSettings']['Networks']['k3d-causal-lab-persistent']['IPAddress']
assert sys.argv[2]=='https://'+address+':6443', 'Unexpected project Docker endpoint'
LOCALGUARD
    return
  fi
  [[ "$server" == "$expected" ]] || die "Kubernetes endpoint '$server' does not match LocalStack EKS '$expected'"
}
