#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need terraform; need helm; need python3
log "Formatting and validating Terraform locally (may download AWS provider; no AWS requests)"
terraform -chdir="$ROOT/terraform" fmt -check -recursive
terraform -chdir="$ROOT/terraform" init -backend=false -input=false
terraform -chdir="$ROOT/terraform" validate
log "Linting all local Helm charts"
helm lint "$ROOT/helm/benchmark" --set image.repository=mock-benchmark
helm lint "$ROOT/helm/observability-lite" --set grafana.enabled=true --set tracing.enabled=true --set persistence.enabled=true --set persistence.nodeName=lint-worker
helm lint "$ROOT/helm/research-components" --set brain.enabled=true --set brain.image=mock-brain --set actor.enabled=true --set actor.image=mock-actor --set persistence.enabled=true --set persistence.nodeName=lint-worker
log "Running benchmark unit/integration tests without Kubernetes"
python3 -m unittest discover -s "$ROOT/tests" -v
log "Testing Go controller safety"
(cd "$ROOT/research/actor" && go test ./...)
log "Checking shell and Python syntax"
for script in "$ROOT"/scripts/*.sh; do bash -n "$script"; done
python3 -m py_compile "$ROOT"/research/brain/*.py "$ROOT"/scripts/*.py
log "Static validation finished successfully"
