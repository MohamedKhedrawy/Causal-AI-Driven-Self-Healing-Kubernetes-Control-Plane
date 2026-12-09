#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
mkdir -p "$ROOT/.state"
pidfile="$ROOT/.state/access.pid"
pid="$(cat "$pidfile" 2>/dev/null || true)"
running=false
if [[ "$pid" =~ ^[0-9]+$ ]] && [[ -r "/proc/$pid/cmdline" ]] && tr '\0' ' ' < "/proc/$pid/cmdline" | grep -Fq "$ROOT/scripts/access.py"; then running=true; fi
if systemctl --user is-active --quiet causal-lab-access.service 2>/dev/null; then running=true; fi
case "${1:-start}" in
 start)
  cluster_guard
  if [[ "$running" == false ]]; then
   if [[ -f "$HOME/.config/systemd/user/causal-lab-access.service" ]]; then
    systemctl --user start causal-lab-access.service
   else
    die 'Persistent access unit is missing; run ./scripts/install-startup.sh'
   fi
  fi
  ;;
 stop)
  systemctl --user stop causal-lab-access.service 2>/dev/null || true
  if [[ "$pid" =~ ^[0-9]+$ ]] && [[ -r "/proc/$pid/cmdline" ]] && tr '\0' ' ' < "/proc/$pid/cmdline" | grep -Fq "$ROOT/scripts/access.py"; then kill "$pid"; fi
  rm -f "$pidfile"
  exit 0
  ;;
 status) systemctl --user is-active causal-lab-access.service 2>/dev/null || true; echo "Forward supervisor running: $running" ;;
 *) die 'Usage: access.sh start|stop|status' ;;
esac
printf '%s\n' 'Online Boutique: http://127.0.0.1:8088' 'Grafana: http://127.0.0.1:3000 (admin; password in .state/grafana-password)' 'Prometheus: http://127.0.0.1:9090' 'Brain API: http://127.0.0.1:8000/docs' 'Observed graph: http://127.0.0.1:8000/graph'
