#!/usr/bin/env bash
# Idempotent, project-node-only configuration for the Docker-backed local lab.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
localstack_guard
cluster_guard
available=$(df --output=avail -k "$ROOT" | tail -1)
repo="$(terraform -chdir="$ROOT/terraform" output -raw benchmark_repository)"
registry="${repo%%/*}"
[[ "$registry" == *.localhost.localstack.cloud:4566 ]] || die 'Expected local ECR hostname'
: "${LOCALSTACK_CONTAINER:=localstack-aws}"
[[ "$(docker inspect "$LOCALSTACK_CONTAINER" --format '{{index .Config.Labels "cloud.localstack.lstk"}}')" == true ]] || die 'Not a LocalStack container'
localstack_ip="$(docker inspect "$LOCALSTACK_CONTAINER" --format '{{json .NetworkSettings.Networks}}' | python3 -c 'import json,sys; nets=json.load(sys.stdin); matches=[v["IPAddress"] for k,v in nets.items() if k==sys.argv[1]]; assert len(matches)==1, matches; print(matches[0])' "${K3D_NETWORK:-k3d-causal-lab-persistent}")"
dir="$ROOT/.state/node-config"
mkdir -p "$dir"
cat > "$dir/registries.yaml" <<YAML
mirrors:
  "$registry":
    endpoint:
      - "http://$registry"
YAML
cat > "$dir/90-causal-laptop.yaml" <<'YAML'
kubelet-arg+:
  - eviction-hard=nodefs.available<1Gi,imagefs.available<1Gi,nodefs.inodesFree<1%,imagefs.inodesFree<1%
  - eviction-minimum-reclaim=nodefs.available=256Mi,imagefs.available=256Mi
  - eviction-pressure-transition-period=10s
  - image-gc-high-threshold=99
  - image-gc-low-threshold=98
YAML
printf '%s %s\n' "$localstack_ip" "${registry%:4566}" > "$dir/causal-registry-host"
expected=$(cat "$dir/registries.yaml" "$dir/90-causal-laptop.yaml" "$dir/causal-registry-host" "$ROOT/scripts/registry-hook.sh" | sha256sum | cut -d' ' -f1)
mapfile -t nodes < <(kubectl get nodes -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}')
for node in "${nodes[@]}"; do
 [[ "$node" == "k3d-$CLUSTER_NAME-"* ]] || die "Unexpected node $node"
 actual=$(docker exec "$node" sh -c 'cat /etc/rancher/k3s/registries.yaml /etc/rancher/k3s/config.yaml.d/90-causal-laptop.yaml /etc/rancher/k3s/causal-registry-host /bin/k3d-entrypoint-zzz-causal-registry.sh 2>/dev/null | sha256sum' | cut -d' ' -f1)
 if [[ "$actual" == "$expected" ]]; then log "$node is configured"; continue; fi
 (( available > 1572864 )) || die 'At least 1.5 GiB free disk is required to change node configuration'
 log "Configuring local registry and absolute disk watermarks in $node"
 docker exec "$node" mkdir -p /etc/rancher/k3s/config.yaml.d
 docker cp "$dir/registries.yaml" "$node:/etc/rancher/k3s/registries.yaml"
 docker cp "$dir/90-causal-laptop.yaml" "$node:/etc/rancher/k3s/config.yaml.d/90-causal-laptop.yaml"
 docker cp "$dir/causal-registry-host" "$node:/etc/rancher/k3s/causal-registry-host"
 docker cp "$ROOT/scripts/registry-hook.sh" "$node:/bin/k3d-entrypoint-zzz-causal-registry.sh"
 docker exec "$node" chmod +x /bin/k3d-entrypoint-zzz-causal-registry.sh
 docker restart "$node" >/dev/null
 ready=false
 for _ in $(seq 1 40); do
  if kubectl get --raw /readyz >/dev/null 2>&1 && kubectl wait --for=condition=Ready "node/$node" --timeout=5s >/dev/null 2>&1; then ready=true; break; fi
  sleep 2
 done
 [[ "$ready" == true ]] || die "Node $node did not return Ready"
done
