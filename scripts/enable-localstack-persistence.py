#!/usr/bin/env python3
"""Retain the existing image, bind data and network IPs while changing Docker env.
The original CLI may enable AutoRemove. A private full specification is saved for
recovery before stopping; no Docker volume is deleted and no image is pulled.
"""
import copy
import json
from pathlib import Path
import time
import urllib.request
import docker

ROOT = Path(__file__).resolve().parents[1]
client = docker.from_env(timeout=180)
path = ROOT/'.state/localstack-before-persistence.json'
try:
    old = client.containers.get('localstack-aws')
except docker.errors.NotFound:
    old = None
if old is not None:
    a = old.attrs
    if 'MANAGED_K8S_PROVIDER=local' in a['Config']['Env'] and not a['HostConfig']['AutoRemove'] and a['Config']['Hostname'] == a['Id'][:12]:
        old.update(restart_policy={'Name':'unless-stopped'})
        print('Persistent LocalStack runtime already configured')
        raise SystemExit(0)
    path.write_text(json.dumps(a,indent=2))
    path.chmod(0o600)
else:
    a = json.loads(path.read_text())
networks = a['NetworkSettings']['Networks']
endpoints = {}
for name, network in networks.items():
    if name.startswith('k3d-') and name != 'k3d-causal-lab-persistent':
        continue
    endpoint = {}
    if name != 'bridge':
        endpoint['IPAMConfig'] = dict(network.get('IPAMConfig') or {}, IPv4Address=network['IPAddress'])
        endpoint['Aliases'] = ['localstack-aws']
    endpoints[name] = endpoint
config = copy.deepcopy(a['Config'])
config['Image'] = a['Image']
# Docker must assign the NEW container ID as hostname; LocalStack uses it for discovery.
config['Hostname'] = ''
config['Env'] = [v for v in config['Env'] if not v.startswith(('EKS_PERSIST_CLUSTER_CONTENTS=', 'PERSISTENCE=', 'MANAGED_K8S_PROVIDER='))] + ['PERSISTENCE=1','EKS_PERSIST_CLUSTER_CONTENTS=0','MANAGED_K8S_PROVIDER=local']
host = copy.deepcopy(a['HostConfig'])
host['Binds'] = [v for v in host.get('Binds',[]) if ':/root/.kube/config' not in v] + [str(ROOT/'.kube/local-provider.yaml')+':/root/.kube/config:ro']
runtime=json.loads((ROOT/'.state/runtime.json').read_text())
endpoints[runtime['network']] = {'IPAMConfig':{'IPv4Address':runtime['addresses']['localstack-aws']},'Aliases':['localstack-aws']}
host['AutoRemove'] = False
host['RestartPolicy'] = {'Name':'unless-stopped','MaximumRetryCount':0}
config['HostConfig'] = host
config['NetworkingConfig'] = {'EndpointsConfig':endpoints}
if old is not None:
    print('Stopping the CLI container; preserving its mounted state and specification',flush=True)
    old.stop(timeout=20)
    try:
        old.remove(v=False)
    except docker.errors.NotFound:
        pass
created = client.api.create_container_from_config(config, name='localstack-aws')
new = client.containers.get(created['Id'])
new.start()
for _ in range(120):
    try:
        with urllib.request.urlopen('http://127.0.0.1:4566/_localstack/health', timeout=2) as response:
            if response.status == 200:
                print('LocalStack ready with restart policy and the persistent local Kubernetes provider',flush=True)
                break
    except OSError:
        pass
    time.sleep(2)
else:
    raise RuntimeError('LocalStack startup failed; private recovery specification: '+str(path))
