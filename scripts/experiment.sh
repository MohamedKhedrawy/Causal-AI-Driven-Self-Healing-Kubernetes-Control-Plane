#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
cluster_guard
"$ROOT/scripts/access.sh" start
for _ in $(seq 1 30); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/healthz >/dev/null && curl -fsS --max-time 2 http://127.0.0.1:18080/healthz >/dev/null; then break; fi
  sleep 1
done
python3 "$ROOT/scripts/experiment.py"
