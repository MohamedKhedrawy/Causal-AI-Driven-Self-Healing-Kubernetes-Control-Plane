#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
cluster_guard
[[ "${1:-}" == "--confirm-privileged" ]] || die "Chaos Mesh needs privileged node access. Re-run with --confirm-privileged only after reviewing the risks."
log "Installing Chaos Mesh ON DEMAND, not part of default setup"
helm repo add chaos-mesh https://charts.chaos-mesh.org --force-update
helm repo update chaos-mesh
helm upgrade --install chaos-mesh chaos-mesh/chaos-mesh \
  --namespace chaos-testing --create-namespace \
  --set chaosDaemon.runtime=containerd \
  --set chaosDaemon.socketPath=/run/k3s/containerd/containerd.sock \
  --set dashboard.create=false \
  --wait --timeout 900s
log "Test first with a single demo-only PodChaos. Host network experiments may not work under k3d."
