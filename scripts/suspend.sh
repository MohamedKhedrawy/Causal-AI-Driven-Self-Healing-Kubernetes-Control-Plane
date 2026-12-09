#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
python3 "$ROOT/scripts/runtime.py" stop
