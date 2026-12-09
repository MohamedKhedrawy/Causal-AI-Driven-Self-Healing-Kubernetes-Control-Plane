#!/usr/bin/env python3
"""Start/stop only the containers recorded for this lab; never provision resources."""
import json
from pathlib import Path
import sys
import subprocess
import yaml
import time
import urllib.request
import docker

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT/'.state/runtime.json'
client = docker.from_env(timeout=120)
configuration = json.loads(CONFIG.read_text())


def container(name):
    item = client.containers.get(name)
    if name != 'localstack-aws' and not name.startswith(configuration['node_prefix']):
        raise RuntimeError('Refusing container outside recorded project: '+name)
    return item


def pin_network():
    network = client.networks.get(configuration['network'])
    changes = []
    for name, address in configuration['addresses'].items():
        item = container(name)
        endpoint = item.attrs['NetworkSettings']['Networks'].get(configuration['network'], {})
        if (endpoint.get('IPAMConfig') or {}).get('IPv4Address') != address:
            if item.status == 'running':
                raise RuntimeError('Stop project containers before changing network reservations')
            changes.append((item, address, bool(endpoint)))
    for item, address, connected in changes:
        if connected:
            network.disconnect(item)
    for item, address, connected in changes:
        network.connect(item, ipv4_address=address, aliases=[item.name])
        print('Reserved '+address+' for '+item.name, flush=True)


def refresh_backend():
    # Update in place: LocalStack bind-mounts this file, so keep the inode.
    path = ROOT/'.kube/local-provider.yaml'
    with path.open() as stream:
        config = yaml.safe_load(stream)
    server = container(configuration['nodes'][0])
    address = server.attrs['NetworkSettings']['Networks'][configuration['network']]['IPAddress']
    config['clusters'][0]['cluster']['server'] = 'https://'+address+':6443'
    with path.open('w') as stream:
        yaml.safe_dump(config, stream)


def healthy():
    for _ in range(120):
        try:
            with urllib.request.urlopen('http://127.0.0.1:4566/_localstack/health', timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError('LocalStack did not become healthy')


def main():
    command = sys.argv[1]
    if command == 'start':
        pin_network()
        container('localstack-aws').start()
        healthy()
        subprocess.run([str(ROOT/'scripts/restore-registry.sh')], check=True)
        for name in configuration['nodes']:
            container(name).start()
            print('Started '+name, flush=True)
        refresh_backend()
    elif command == 'stop':
        print('Stopping LocalStack cleanly', flush=True)
        subprocess.run(['docker','stop','--timeout','60','localstack-aws'], check=True)
        print('Stopping project Kubernetes containers', flush=True)
        subprocess.run(['docker','stop','--timeout','20',*reversed(configuration['nodes'])], check=True)
        print('Stopped project containers', flush=True)
    elif command == 'pin-network':
        pin_network()
    elif command == 'status':
        for name in ['localstack-aws', *configuration['nodes']]:
            item = container(name)
            print(name, item.status, item.attrs['HostConfig']['RestartPolicy']['Name'])
    else:
        raise SystemExit('Usage: runtime.py start|stop|status')


if __name__ == '__main__':
    main()
