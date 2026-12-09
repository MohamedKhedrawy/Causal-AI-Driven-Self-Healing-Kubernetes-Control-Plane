#!/usr/bin/env bash
# Install project-only boot/shutdown units using the existing Docker permission.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
need docker; need systemctl
python3 "$ROOT/scripts/install-startup.py"
