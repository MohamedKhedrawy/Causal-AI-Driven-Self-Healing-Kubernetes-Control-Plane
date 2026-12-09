#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
for ((i=0;i<150;i++)); do
 if curl -fsS --max-time 2 http://127.0.0.1:4566/_localstack/health >/dev/null && kubectl --request-timeout=3s get --raw=/readyz >/dev/null 2>&1; then exit 0; fi
 sleep 2
done
die 'Saved cluster is not ready for localhost service access'
