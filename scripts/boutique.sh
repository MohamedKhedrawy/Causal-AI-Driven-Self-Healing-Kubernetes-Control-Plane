#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
need helm; need python3
cluster_guard
"$ROOT/scripts/storage.sh"
: "${BOUTIQUE_SOURCE:=/media/term/Windows/microservices-demo}"
[[ -f "$BOUTIQUE_SOURCE/helm-chart/Chart.yaml" ]] || die "Missing Online Boutique chart at $BOUTIQUE_SOURCE"
python3 -c 'import yaml' || die 'Install PyYAML: python3 -m pip install PyYAML'
log "Deploying Online Boutique from $BOUTIQUE_SOURCE/helm-chart"
helm upgrade --install boutique "$BOUTIQUE_SOURCE/helm-chart" -n demo --create-namespace \
  -f "$ROOT/helm/online-boutique-local.yaml" --post-renderer "$ROOT/scripts/boutique-render.py" \
  --wait --timeout 10m "$@"
log 'Online Boutique ready. Run ./scripts/access.sh start and ./scripts/boutique-smoke.sh'
