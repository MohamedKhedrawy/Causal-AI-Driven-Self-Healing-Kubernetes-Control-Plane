#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
cluster_guard
mkdir -p "$ROOT/.state"
kubectl -n demo port-forward --address 127.0.0.1 svc/frontend 18081:80 > "$ROOT/.state/boutique-smoke-forward.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for _ in $(seq 1 30); do
  if curl --max-time 2 -fsS http://127.0.0.1:18081/_healthz >/dev/null; then break; fi
  sleep 1
done
ONLINE_BOUTIQUE_URL=http://127.0.0.1:18081 python3 "$ROOT/scripts/boutique-smoke.py"
