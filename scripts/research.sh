#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
need helm; need terraform
cluster_guard
worker="$(kubectl get nodes -l eks.amazonaws.com/nodegroup=causal-lab-workers -o jsonpath='{.items[0].metadata.name}')"
[[ -n "$worker" ]] || die "Project worker node not found"
python3 "$ROOT/scripts/prepare-data.py" brain
localstack_guard
BRAIN_IMAGE="${BRAIN_IMAGE:-$(terraform -chdir="$ROOT/terraform" output -raw causal_brain_repository):$IMAGE_TAG}"
ACTOR_IMAGE="${ACTOR_IMAGE:-$(terraform -chdir="$ROOT/terraform" output -raw actor_repository):$IMAGE_TAG}"
log 'Deploying local research prototype in dry-run mode'
helm upgrade --install research "$ROOT/helm/research-components" -n causal-system --create-namespace \
 --set brain.enabled=true --set actor.enabled=true \
 --set-string "brain.image=$BRAIN_IMAGE" --set-string "actor.image=$ACTOR_IMAGE" \
 --set persistence.enabled=true --set-string "persistence.nodeName=$worker" \
 --wait --timeout 240s "$@"
