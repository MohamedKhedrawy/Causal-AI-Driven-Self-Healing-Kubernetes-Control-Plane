#!/usr/bin/env python3
"""Keep localhost-only service forwards alive across Kubernetes pod rollouts."""
import os
from pathlib import Path
import signal
import subprocess
import time
ROOT = Path(__file__).resolve().parents[1]
SERVICES = [('demo','frontend',8088,80),('observability','prometheus',9090,9090),
            ('observability','grafana',3000,3000),('observability','tempo',3200,3200),
            ('demo','benchmark-gateway',18080,8080),('causal-system','causal-brain',8000,8000),('causal-system','causal-actor',8081,8081)]
processes = {}
running = True

def stop(*_):
    global running
    running = False
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGINT,stop)
try:
    while running:
        for namespace,name,local,remote in SERVICES:
            if name not in processes or processes[name].poll() is not None:
                processes[name] = subprocess.Popen(['kubectl','--kubeconfig',str(ROOT/'.kube/config'),
                    '-n',namespace,'port-forward','--address','127.0.0.1',f'svc/{name}',f'{local}:{remote}'])
        time.sleep(2)
finally:
    for process in processes.values():
        process.terminate()
    for process in processes.values():
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
