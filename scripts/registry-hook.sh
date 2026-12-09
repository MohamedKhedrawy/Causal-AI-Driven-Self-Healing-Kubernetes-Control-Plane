#!/bin/sh
# Runs inside each project k3d node after Docker regenerates /etc/hosts.
set -eu
read -r causal_registry_ip causal_registry_host < /etc/rancher/k3s/causal-registry-host
awk -v name="$causal_registry_host" 'index($0,name)==0' /etc/hosts > /tmp/causal-hosts
cat /tmp/causal-hosts > /etc/hosts
printf '%s %s\n' "$causal_registry_ip" "$causal_registry_host" >> /etc/hosts
