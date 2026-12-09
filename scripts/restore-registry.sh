#!/usr/bin/env bash
# Warm LocalStack's lazy ECR snapshot before kubelet requests registry manifests.
# Registry HTTP requests alone do not reliably trigger ECR state restoration.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
localstack_guard
for output in benchmark_repository causal_brain_repository actor_repository; do
 repo="$(terraform -chdir="$ROOT/terraform" output -raw "$output")"
 [[ "$repo" == *.localhost.localstack.cloud:4566/* ]] || die 'Expected local ECR repository'
 registry="${repo%%/*}"
 repository="${repo#*/}"
 lstk aws ecr list-images --repository-name "$repository" >/dev/null
 url="http://$registry/v2/$repository/manifests/$IMAGE_TAG"
 if ! curl -fsSI --max-time 10 -H 'Accept: application/vnd.docker.distribution.manifest.v2+json,application/vnd.oci.image.manifest.v1+json,application/vnd.oci.image.index.v1+json' "$url" >/dev/null; then
  docker image inspect "$repo:$IMAGE_TAG" >/dev/null || die "Missing cached image $repo:$IMAGE_TAG; run the image build scripts"
  log "Restoring local registry manifest from cached image: $repository"
  docker push "$repo:$IMAGE_TAG"
 fi
 curl -fsSI --max-time 10 -H 'Accept: application/vnd.docker.distribution.manifest.v2+json,application/vnd.oci.image.manifest.v1+json,application/vnd.oci.image.index.v1+json' "$url" >/dev/null
 log "Local ECR image ready: $repository:$IMAGE_TAG"
done
