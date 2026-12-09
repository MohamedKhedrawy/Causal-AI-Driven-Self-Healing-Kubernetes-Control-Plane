#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need helm; need kubectl
cluster_guard
worker="$(kubectl get nodes -l eks.amazonaws.com/nodegroup=causal-lab-workers -o jsonpath='{.items[0].metadata.name}')"
[[ -n "$worker" ]] || die "Project worker node not found"
python3 "$ROOT/scripts/prepare-data.py" prometheus grafana tempo
while (($#)); do
  case "$1" in
    --minimal) ENABLE_GRAFANA=false; ENABLE_TRACING=false ;;
    --grafana) ENABLE_GRAFANA=true ;;
    --tracing) ENABLE_TRACING=true; ENABLE_GRAFANA=true ;;
    --full) ENABLE_TRACING=true; ENABLE_GRAFANA=true ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done
pass="$ROOT/.state/grafana-password"
mkdir -p "$ROOT/.state"
chmod 700 "$ROOT/.state"
if [[ "$ENABLE_GRAFANA" == "true" && ! -s "$pass" ]]; then
  need openssl
  printf %s "$(openssl rand -hex 16)" > "$pass"
  chmod 600 "$pass"
fi
password="LOCAL_ONLY_CHANGE_ME"
if [[ -s "$pass" ]]; then password="$(cat "$pass")"; fi
log "Installing observability: Prometheus=true Grafana=$ENABLE_GRAFANA Tracing=$ENABLE_TRACING"
helm upgrade --install obs "$ROOT/helm/observability-lite" \
  --namespace observability --create-namespace \
  --set grafana.enabled="$ENABLE_GRAFANA" \
  --set tracing.enabled="$ENABLE_TRACING" \
  --set-string "grafana.adminPassword=$password" \
  --set persistence.enabled=true --set-string "persistence.nodeName=$worker" \
 --wait --timeout 240s
if [[ "$ENABLE_GRAFANA" == "true" ]]; then
  echo "Grafana user: admin; password at $pass (do not commit this file)."
  echo "Access using: ./scripts/kubectl.sh -n observability port-forward svc/grafana 3000:3000"
fi
