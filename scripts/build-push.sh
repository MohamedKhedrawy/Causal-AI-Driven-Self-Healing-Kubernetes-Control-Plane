#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need docker; need terraform
localstack_guard
repo="$(terraform -chdir="$ROOT/terraform" output -raw benchmark_repository)"
[[ "$repo" == *localhost.localstack.cloud:* || "$repo" == *localhost:4566/* ]] || die "Not a local ECR repository: $repo"
log "Building demo benchmark image"
docker build --tag "causal-benchmark:$IMAGE_TAG" "$ROOT/benchmark"
docker tag "causal-benchmark:$IMAGE_TAG" "$repo:$IMAGE_TAG"
log "Pushing to LocalStack ECR: $repo:$IMAGE_TAG"
docker push "$repo:$IMAGE_TAG"
log "Published: $repo:$IMAGE_TAG"
