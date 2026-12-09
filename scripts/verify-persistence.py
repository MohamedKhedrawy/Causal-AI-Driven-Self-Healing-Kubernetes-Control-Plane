#!/usr/bin/env python3
"""Capture/verify persisted observations across a controlled project restart."""
import json
import docker
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
ENV=dict(os.environ,KUBECONFIG=str(ROOT/'.kube/config'))
record=ROOT/'.state/restart-before.json'


def fetch(url):
    failure=None
    for _ in range(90):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"Accept":"application/json"}),timeout=10) as response:
                return json.load(response)
        except (OSError,ValueError) as exc:
            failure=exc
            time.sleep(2)
    raise failure


def redis():
    for attempt in range(30):
        try:
            return subprocess.check_output(['kubectl','-n','demo','exec','deployment/redis-cart','--','redis-cli','GET','causal_lab:persistence_check'],env=ENV,text=True,stderr=subprocess.PIPE,timeout=15).strip()
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if attempt==29:
                raise
            time.sleep(2)


def prom(timestamp):
    query=urllib.parse.urlencode({'query':'up{job="prometheus"}','time':timestamp})
    result=fetch('http://127.0.0.1:9090/api/v1/query?'+query)
    assert result['status']=='success' and result['data']['result'],result
    return result['data']['result']


mode=sys.argv[1]
if mode=='before':
    brain=fetch('http://127.0.0.1:8000/status')
    assert brain['persistence']['enabled'] and brain['persistence']['last_saved_at'] and not brain['persistence']['error'],brain
    timestamp=time.time()-20
    traces=fetch('http://127.0.0.1:3200/api/search?limit=1&end='+str(int(time.time()-60))+'&start='+str(int(time.time()-3600))).get('traces',[])
    assert traces,'Tempo search returned no retained traces'
    runtime=json.loads((ROOT/'.state/runtime.json').read_text())
    identities={name:docker.from_env().containers.get(name).id for name in ['localstack-aws',*runtime['nodes']]}
    checkpoint=json.loads(subprocess.check_output(['docker','exec',runtime['nodes'][1],'cat','/var/lib/rancher/k3s/storage/causal-lab/brain/state.json'],text=True))
    state={'checkpoint':checkpoint,'container_ids':identities,'captured_at':time.time(),'prom_timestamp':timestamp,'prom_sample':prom(timestamp),
      'brain':brain,'graph':fetch('http://127.0.0.1:8000/graph'),
      'trace_id':traces[0]['traceID'],'redis':redis()}
    assert state['redis']=='restart-verification',state['redis']
    record.write_text(json.dumps(state,indent=2))
    print('Captured Redis marker, Prometheus historical sample, Tempo trace and brain checkpoint')
elif mode=='after':
    state=json.loads(record.read_text())
    assert all(docker.from_env().containers.get(name).id==identity for name,identity in state['container_ids'].items()), 'Project containers were replaced during restore'
    assert redis()==state['redis']
    assert prom(state['prom_timestamp'])==state['prom_sample']
    brain=fetch('http://127.0.0.1:8000/status')
    assert brain['persistence']['enabled'] and brain['persistence']['restored_samples']>0 and not brain['persistence']['error'],brain
    assert not brain['decision'],brain
    graph=fetch('http://127.0.0.1:8000/graph')
    assert set(map(tuple,state['checkpoint']['edges'])) <= set(map(tuple,graph['trace_topology']))
    trace=fetch('http://127.0.0.1:3200/api/traces/'+state['trace_id'])
    assert trace
    assert fetch('http://127.0.0.1:3000/api/health')['database']=='ok'
    actor=fetch('http://127.0.0.1:8081/status')
    assert actor['dry_run'] is True,actor
    result={'verified_at':time.time(),'container_ids_unchanged':True,'redis_marker':True,'historical_prometheus_sample':True,
      'tempo_trace_id':state['trace_id'],'grafana_database':True,'brain':brain,
      'trace_topology_edges':len(graph['trace_topology']),'actor':actor}
    (ROOT/'.state/restart-verification.json').write_text(json.dumps(result,indent=2))
    print('PASS: persisted Redis, Prometheus history, Tempo trace, Grafana database, brain observations; controller dry-run')
else:
    raise SystemExit('Usage: verify-persistence.py before|after')
