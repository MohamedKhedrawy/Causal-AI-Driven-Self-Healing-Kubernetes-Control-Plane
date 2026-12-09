#!/usr/bin/env bash
# Create the persistent two-node runtime once; normal boot only starts containers.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
k3d="$ROOT/.state/bin/k3d"
[[ -x "$k3d" ]] || die 'Missing k3d CLI at .state/bin/k3d (installed version 5.9.0)'
created=false
if ! docker inspect k3d-causal-lab-persistent-server-0 >/dev/null 2>&1; then
 mkdir -p "$ROOT/.state/k3s" "$ROOT/.state/persistent-data"
 "$k3d" cluster create causal-lab-persistent --servers 1 --agents 1 --image rancher/k3s:v1.37.2-k3s1 \
  --api-port 127.0.0.1:6445 \
  --volume "$ROOT/.state/k3s/server:/var/lib/rancher/k3s@server:0" \
  --volume "$ROOT/.state/k3s/worker:/var/lib/rancher/k3s@agent:0" \
  --volume "$ROOT/.state/persistent-data:/var/lib/rancher/k3s/storage/causal-lab@agent:0" \
  --k3s-node-label 'eks.amazonaws.com/nodegroup=causal-lab-workers@agent:0' \
  --k3s-arg '--disable=traefik@server:0' --k3s-arg '--disable=servicelb@server:0' \
  --k3s-arg '--node-taint=node-role.kubernetes.io/control-plane=true:NoSchedule@server:0' \
  --kubeconfig-update-default=false --kubeconfig-switch-context=false --timeout 180s
 created=true
fi
docker start k3d-causal-lab-persistent-server-0 k3d-causal-lab-persistent-agent-0 k3d-causal-lab-persistent-serverlb >/dev/null
# Preserve this exact file inode: LocalStack bind-mounts the file.
"$k3d" kubeconfig get causal-lab-persistent > "$ROOT/.kube/local-provider.yaml"
python3 - "$ROOT/.kube/local-provider.yaml" "$created" <<'PYCONFIG'
import docker,sys,yaml,os,json,ipaddress
from pathlib import Path
path=sys.argv[1]
client=docker.from_env()
network=client.networks.get('k3d-causal-lab-persistent')
subnet=ipaddress.ip_network(network.attrs['IPAM']['Config'][0]['Subnet'])
names=['k3d-causal-lab-persistent-server-0','k3d-causal-lab-persistent-agent-0','k3d-causal-lab-persistent-serverlb']
addresses={name:str(subnet.network_address+index+2) for index,name in enumerate(names)}
addresses['localstack-aws']=str(subnet.network_address+5)
runtime={'node_prefix':'k3d-causal-lab-persistent-','nodes':names,'network':network.name,'addresses':addresses}
(Path(path).parents[1]/'.state/runtime.json').write_text(json.dumps(runtime,indent=2))
if sys.argv[2]=='true':
    for name in reversed(names): client.containers.get(name).stop(timeout=20)
    for name in names: network.disconnect(client.containers.get(name))
    for name in names: network.connect(client.containers.get(name),ipv4_address=addresses[name],aliases=[name])
    for name in names: client.containers.get(name).start()
server=docker.from_env().containers.get('k3d-causal-lab-persistent-server-0')
ip=server.attrs['NetworkSettings']['Networks']['k3d-causal-lab-persistent']['IPAddress']
with open(path) as stream: config=yaml.safe_load(stream)
config['clusters'][0]['cluster']['server']='https://'+ip+':6443'
with open(path,'w') as stream: yaml.safe_dump(config,stream)
os.chmod(path,0o600)
PYCONFIG
