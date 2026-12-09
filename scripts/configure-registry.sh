#!/usr/bin/env bash
# Compatibility entry point; all node settings reconcile together.
set -euo pipefail
exec "$(dirname "$0")/configure-nodes.sh" "$@"
