#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
cluster_guard
exec kubectl --kubeconfig "$KUBECONFIG" --context "$KUBE_CONTEXT" "$@"
