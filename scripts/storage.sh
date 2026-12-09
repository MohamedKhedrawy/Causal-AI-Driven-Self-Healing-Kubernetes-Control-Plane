#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
cluster_guard
worker="$(kubectl get nodes -l eks.amazonaws.com/nodegroup=causal-lab-workers -o jsonpath='{.items[0].metadata.name}')"
[[ -n "$worker" ]] || die 'Project worker not found'
python3 "$ROOT/scripts/prepare-data.py" redis-cart
python3 - "$worker" <<'PYVOLUMES' | kubectl apply -f -
import sys,yaml
node=sys.argv[1]
pv={'apiVersion':'v1','kind':'PersistentVolume','metadata':{'name':'causal-lab-redis-cart'},'spec':{
 'capacity':{'storage':'128Mi'},'accessModes':['ReadWriteOnce'],'persistentVolumeReclaimPolicy':'Retain',
 'storageClassName':'','claimRef':{'namespace':'demo','name':'redis-cart-data'},
 'hostPath':{'path':'/var/lib/rancher/k3s/storage/causal-lab/redis-cart','type':'DirectoryOrCreate'},
 'nodeAffinity':{'required':{'nodeSelectorTerms':[{'matchExpressions':[{'key':'kubernetes.io/hostname','operator':'In','values':[node]}]}]}}}}
pvc={'apiVersion':'v1','kind':'PersistentVolumeClaim','metadata':{'name':'redis-cart-data','namespace':'demo'},'spec':{
 'accessModes':['ReadWriteOnce'],'storageClassName':'','volumeName':'causal-lab-redis-cart','resources':{'requests':{'storage':'128Mi'}}}}
print(yaml.safe_dump_all([pv,pvc]))
PYVOLUMES
