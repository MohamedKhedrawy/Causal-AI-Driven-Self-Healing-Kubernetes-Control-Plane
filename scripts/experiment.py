#!/usr/bin/env python3
"""Controlled local comparison; outcomes are censored, never fabricated MTTRs."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
STAMP = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
DEST = ROOT/'results'/f'experiment-{STAMP}'
DEST.mkdir(parents=True)
WINDOW = int(os.getenv('EXPERIMENT_WINDOW_SECONDS','60'))
if WINDOW < 10:
    raise SystemExit('Experiment window must be at least 10 seconds')
KUBE = ['kubectl', '--kubeconfig', str(ROOT/'.kube/config')]
URL = 'http://127.0.0.1:18080/work'
BRAIN = 'http://127.0.0.1:8000'
ACTIONS = []


def command(args):
    start = time.time()
    result = subprocess.run(KUBE+args,capture_output=True,text=True,timeout=100)
    ACTIONS.append({'time':start,'end':time.time(),'argv':args,'returncode':result.returncode,
                    'stdout':result.stdout,'stderr':result.stderr})
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result


def actor(dry):
    command(['-n','causal-system','set','env','deployment/causal-actor',
             f'REMEDIATION_DRY_RUN={str(dry).lower()}',
             f'ALLOW_BENCHMARK_FAULT_CLEAR={str(not dry).lower()}'])
    command(['-n','causal-system','rollout','status','deployment/causal-actor','--timeout=90s'])


def reset():
    actor(True)
    command(['-n','demo','set','env','deployment/benchmark-store','FAULT_MODE=none'])
    for name in ('store','gateway'):
        command(['-n','demo','rollout','status',f'deployment/benchmark-{name}','--timeout=90s'])
    # Clear the brain's failure streak and previous episode before every case.
    deadline = time.monotonic()+30
    while time.monotonic()<deadline:
        with urllib.request.urlopen(BRAIN+'/status',timeout=3) as response:
            status = json.load(response)
        if status['decision'] is None and all(status['probes'].get(n,{}).get('ok') for n in ('store','backend','gateway')):
            return
        time.sleep(1)
    raise RuntimeError('Healthy baseline could not be established')


def request(sequence,start):
    begun = time.monotonic()
    code = 0
    error = None
    try:
        with urllib.request.urlopen(URL,timeout=2) as response:
            code = response.status
            response.read()
    except urllib.error.HTTPError as exc:
        code = exc.code
    except OSError as exc:
        error = str(exc)
    end = time.monotonic()
    return {'sequence':sequence,'started_seconds':begun-start,'finished_seconds':end-start,
            'status':code,'success':code==200,'latency_ms':(end-begun)*1000,'error':error}


summaries = []
try:
    for case in os.getenv('EXPERIMENT_CASES','B1,B2,B3').split(','):
        if case not in ('B1','B2','B3'):
            raise ValueError('Unknown experiment case')
        ACTIONS.clear()
        reset()
        if case == 'B3':
            actor(False)
        folder = DEST/case
        folder.mkdir()
        baseline_deadline = time.monotonic()+45
        consecutive = 0
        while time.monotonic()<baseline_deadline:
            consecutive = consecutive+1 if request(0,time.monotonic())['success'] else 0
            if consecutive >= 6:
                break
            time.sleep(.5)
        else:
            raise RuntimeError('Stable healthy baseline could not be established')
        probes = []
        diagnoses = []
        started = time.monotonic()
        action = None
        failure_streak = 0
        next_probe = started
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            injection = pool.submit(command,['-n','demo','set','env','deployment/benchmark-store','FAULT_MODE=fail'])
            jobs = []
            sequence = 0
            while time.monotonic()-started < WINDOW:
                if time.monotonic() >= next_probe:
                    jobs.append(pool.submit(request,sequence,started))
                    sequence += 1
                    next_probe += .5
                for future in list(jobs):
                    if not future.done():
                        continue
                    row = future.result();probes.append(row);jobs.remove(future)
                    failure_streak = 0 if row['success'] else failure_streak+1
                    if case=='B2' and failure_streak>=2 and action is None:
                        # Illustrative symptom-first policy; deliberately record its choice.
                        action = pool.submit(command,['-n','demo','rollout','restart','deployment/benchmark-gateway'])
                if case=='B3':
                    try:
                        with urllib.request.urlopen(BRAIN+'/decision',timeout=1) as response:
                            if response.status==200:
                                diagnoses.append({'time_seconds':time.monotonic()-started,'decision':json.load(response)})
                    except OSError:
                        pass
                time.sleep(.05)
            probes.extend(f.result() for f in jobs)
            injection.result()
            if action is not None:
                action.result()
        probes.sort(key=lambda p:p['sequence'])
        measured = [p for p in probes if p['finished_seconds'] <= WINDOW]
        failures = [p for p in measured if not p['success']]
        final_successes = []
        for row in measured:
            if row['success']:
                final_successes.append(row)
            else:
                final_successes=[]
        recovered = bool(failures and len(final_successes)>=3)
        onset = failures[0]['finished_seconds'] if failures else None
        confirmed = final_successes[2]['finished_seconds'] if recovered else None
        summary = {'case':case,'policy':{'B1':'native Kubernetes probes','B2':'illustrative threshold restart of symptom gateway','B3':'live controller with topology-guided controlled-fault policy'}[case],
            'fault':'benchmark-store FAULT_MODE=fail','window_seconds':WINDOW,
            'valid':bool(failures),'first_failure_seconds':onset,
            'recovery_seconds_after_first_failure':confirmed-onset if recovered else None,
            'right_censored':bool(failures and not recovered),'failed_requests':len(failures),
            'requests':len(probes),'completed_within_window':len(measured),'offered_rate_hz':2,'recovery_successes_required':3,
            'diagnosed_target':diagnoses[0]['decision']['target'] if diagnoses else None,
            'diagnosis_seconds_after_first_failure':diagnoses[0]['time_seconds']-onset if diagnoses and onset is not None else None}
        (folder/'probes.json').write_text(json.dumps(probes,indent=2))
        (folder/'actions.json').write_text(json.dumps(ACTIONS,indent=2))
        (folder/'diagnoses.json').write_text(json.dumps(diagnoses,indent=2))
        result = command(['-n','causal-system','logs','deployment/causal-actor','--tail=100'])
        (folder/'actor.log').write_text(result.stdout)
        (folder/'summary.json').write_text(json.dumps(summary,indent=2))
        summaries.append(summary)
        print(json.dumps(summary),flush=True)
finally:
    reset()
    (DEST/'summary.json').write_text(json.dumps({'trials':summaries,
        'limitations':['single controlled application fault','fixed case order','shared laptop',
        'topology-guided policy, not identified counterfactual effects','B2 is an illustrative symptom-first rule',
        'censored cases do not have measured MTTR','no F1 or overhead claims']},indent=2))
print(f'Raw evidence: {DEST}',flush=True)
