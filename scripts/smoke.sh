#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need curl; need kubectl
cluster_guard
log "Cluster nodes and workloads"
"$ROOT/scripts/kubectl.sh" get nodes -o wide
"$ROOT/scripts/kubectl.sh" get pods -A
log "Checking HTTP gateway -> backend -> store chain via local port-forward"
"$ROOT/scripts/kubectl.sh" -n demo port-forward svc/benchmark-gateway 18082:8080 > "$ROOT/.state/port-forward.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
ok=false
for _ in $(seq 1 15); do
  if curl --max-time 2 -fsS http://127.0.0.1:18082/work; then
    ok=true; break
  fi
  sleep 1
done
[[ "$ok" == "true" ]] || die "Gateway request failed; check $ROOT/.state/port-forward.log"
echo
log "Metrics from gateway"
curl --max-time 3 -fsS http://127.0.0.1:18082/metrics
log "Smoke test complete"
