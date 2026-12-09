#!/usr/bin/env python3
"""Wait for real service connections after boot, beyond cached pod readiness."""
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
code='''import json,time,urllib.request

def get(url):
    with urllib.request.urlopen(url,timeout=3) as response:
        assert response.status==200,url
        return response.read()
state=json.loads(get('http://127.0.0.1:8000/status'))
assert len(state['probes'])==4 and all(row['ok'] and time.time()-row['time']<15 for row in state['probes'].values()), 'probes are not fresh and healthy'
assert state['persistence']['last_saved_at'] and not state['persistence']['error'], 'observation checkpoint is not writable'
assert json.loads(get('http://causal-actor.causal-system:8081/status')).get('brain_connected'), 'actor is not connected'
get('http://prometheus.observability:9090/-/ready')
assert json.loads(get('http://grafana.observability:3000/api/health'))['database']=='ok'
get('http://tempo.observability:3200/ready')
get('http://otel-collector.observability:8889/metrics')
'''
last=''
for _ in range(90):
    try:
        result=subprocess.run(['kubectl','--kubeconfig',str(ROOT/'.kube/config'),'--request-timeout=10s',
            '-n','causal-system','exec','deployment/causal-brain','--','python','-c',code],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=25)
        if result.returncode==0:
            print('Fresh probes, writable brain checkpoint, actor and monitoring connections are ready')
            break
        last=result.stderr[-1200:]
    except subprocess.TimeoutExpired:
        last='Timed out executing service connection check'
    time.sleep(2)
else:
    raise SystemExit(last)
