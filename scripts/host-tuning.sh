#!/usr/bin/env bash
# Docker access already permits configuring these host kernel limits.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
need docker
instances=$(cat /proc/sys/fs/inotify/max_user_instances)
watches=$(cat /proc/sys/fs/inotify/max_user_watches)
if (( instances < 8192 || watches < 1048576 )); then
 mkdir -p "$ROOT/.state"
 printf 'fs.inotify.max_user_instances=%s\nfs.inotify.max_user_watches=%s\n' "$instances" "$watches" > "$ROOT/.state/inotify-before.txt"
 log 'Raising file-watch limits for the local Kubernetes runtime'
 docker run --rm --privileged --entrypoint sysctl python:3.12-alpine \
  -w fs.inotify.max_user_instances=8192 fs.inotify.max_user_watches=1048576
fi
