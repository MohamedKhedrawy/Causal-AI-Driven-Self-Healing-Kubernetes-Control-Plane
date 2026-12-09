#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
log "Checking local-only toolchain"
for tool in lstk terraform aws docker kubectl helm python3 curl go; do need "$tool"; done
if ! docker info >/dev/null 2>&1; then
  die "Docker daemon isn't available to your user. Check Docker service and permissions."
fi
if ! curl --connect-timeout 2 --max-time 5 -fsS "$LOCALSTACK_ENDPOINT/_localstack/health" >/dev/null; then
  die "LocalStack isn't answering at $LOCALSTACK_ENDPOINT; run lstk start"
fi
localstack_guard
available_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
available_mib=$(( available_kb / 1024 ))
log "RAM available: ${available_mib} MiB; workers requested: ${NODE_COUNT}"
if (( available_mib < 5120 )); then
  echo "WARNING: <5 GiB available memory. Close other applications before creating EKS." >&2
  echo "WARNING: Leave Grafana, Tempo, Collector, Jenkins and Chaos Mesh disabled initially." >&2
fi
if (( NODE_COUNT > 1 )); then
  echo "WARNING: NODE_COUNT>1 may compete for RAM; it does not create new physical resources." >&2
fi
python3 -c 'import yaml' || die 'PyYAML is required by the local Helm post-renderer'
disk_kb="$(df --output=avail -k "$ROOT" | tail -1)"
(( disk_kb > 1572864 )) || die 'At least 1.5 GiB free disk is required'
log "Safe local account: 000000000000 ($AWS_REGION); real AWS credentials are not used"
