#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
need docker; need go; need terraform
localstack_guard
(cd "$ROOT/research/actor" && go test ./... && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -ldflags='-s -w' -o actor .)
docker build -t "causal-brain:$IMAGE_TAG" "$ROOT/research/brain"
docker build -t "causal-actor:$IMAGE_TAG" "$ROOT/research/actor"
for component in brain actor; do
  output=actor_repository
  [[ "$component" != brain ]] || output=causal_brain_repository
  repo="$(terraform -chdir="$ROOT/terraform" output -raw "$output")"
  [[ "$repo" == *.localhost.localstack.cloud:4566/* ]] || die "Not a LocalStack ECR repository: $repo"
  docker tag "causal-$component:$IMAGE_TAG" "$repo:$IMAGE_TAG"
  docker push "$repo:$IMAGE_TAG"
done
