#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need helm; need kubectl; need terraform
localstack_guard
cluster_guard
BUILD_IMAGE=true
while (($#)); do
  case "$1" in
    --tracing) ENABLE_TRACING=true ;;
    --no-tracing) ENABLE_TRACING=false ;;
    --no-build) BUILD_IMAGE=false ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done
if [[ "$BUILD_IMAGE" == "true" ]]; then
  log "Publishing smoke-test workload image"
  "$ROOT/scripts/build-push.sh"
fi
repo="$(terraform -chdir="$ROOT/terraform" output -raw benchmark_repository)"
log "Deploying 3-service chain to demo namespace"
helm upgrade --install demo "$ROOT/helm/benchmark" \
  --namespace demo --create-namespace \
  --set-string "image.repository=$repo" \
  --set-string "image.tag=$IMAGE_TAG" \
  --set tracing.enabled="$ENABLE_TRACING" \
  --wait --timeout 240s
log "Demo READY. Run ./scripts/smoke.sh to verify requests and metrics"
