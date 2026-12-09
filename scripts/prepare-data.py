#!/usr/bin/env python3
"""Prepare only this project's host-backed volumes for non-root application UIDs.
Kubernetes does not apply fsGroup ownership to hostPath volumes.
"""
import json
from pathlib import Path
import sys
import docker
root=Path(__file__).resolve().parents[1]
runtime=json.loads((root/'.state/runtime.json').read_text())
worker=runtime['nodes'][1]
node=docker.from_env().containers.get(worker)
owners={'prometheus':65534,'grafana':472,'tempo':10001,'redis-cart':1000,'brain':65532}
for name in sys.argv[1:]:
    uid=owners[name]
    path='/var/lib/rancher/k3s/storage/causal-lab/'+name
    for args in (['mkdir','-p',path],['chown',f'{uid}:{uid}',path],['chmod','2770',path]):
        result=node.exec_run(args)
        if result.exit_code:
            raise RuntimeError(result.output.decode())
