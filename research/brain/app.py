"""Local research prototype: real probes, trace topology and observational PC."""
import collections
import concurrent.futures
import gzip
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from fastapi import FastAPI, HTTPException, Request, Response
from inference import discover, root_candidates
import state_store
import observer
import causal

app = FastAPI(title='Causal Lab research prototype')
LOCK = threading.RLock()
HISTORY = collections.deque(maxlen=120)
SPANS = collections.OrderedDict()
EDGES = set()
COUNTS = collections.Counter()
LATEST = {}
DECISION = None
EPISODE = 0
# Declared topology remains labeled separately from trace-derived observations.
DECLARED = [('gateway','backend'), ('backend','store')]
SERVICES = {'gateway':'http://benchmark-gateway.demo:8080/work',
            'backend':'http://benchmark-backend.demo:8080/work',
            'store':'http://benchmark-store.demo:8080/work',
            'frontend':'http://frontend.demo/'}
INTERVAL = max(2, int(os.getenv('PROBE_INTERVAL_SECONDS','3')))
FAIL_STREAK = collections.Counter()
STATE_PATH = os.getenv('STATE_PATH', '')
PERSISTENCE = {'enabled':bool(STATE_PATH), 'restored_samples':0, 'restored_spans':0,
               'last_saved_at':None, 'error':None}


def checkpoint():
    if not STATE_PATH:
        return
    with LOCK:
        observations = {'history':list(HISTORY),
            'spans':[[*key,*value] for key,value in SPANS.items()],
            'edges':sorted(EDGES), 'counts':[[*key,value] for key,value in COUNTS.items()],
            'episode':EPISODE, 'saved_at':time.time()}
    try:
        state_store.save(STATE_PATH, observations)
        PERSISTENCE.update(last_saved_at=observations['saved_at'], error=None)
    except (OSError,ValueError,TypeError) as exc:
        PERSISTENCE['error'] = str(exc)



def probe(item):
    name,url = item
    started = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            code = response.status
            response.read(1024)
    except urllib.error.HTTPError as exc:
        code = exc.code
    except (OSError, ValueError):
        code = 0
    return name, {'code':code, 'ok':code == 200,
                  'latency':time.monotonic()-started, 'time':time.time()}


def monitor():
    global DECISION, EPISODE
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            snapshot = dict(pool.map(probe, SERVICES.items()))
            with LOCK:
                LATEST.update(snapshot)
                HISTORY.append({name:row['latency'] for name,row in snapshot.items()})
                for name,row in snapshot.items():
                    FAIL_STREAK[name] = 0 if row['ok'] else FAIL_STREAK[name]+1
                    COUNTS[(name,str(row['code']))] += 1
                failing = [name for name in ('gateway','backend','store') if FAIL_STREAK[name] >= 2]
                observed = [(a,b) for a,b in EDGES if a in SERVICES and b in SERVICES]
                topology = observed or DECLARED
                roots = root_candidates(failing,topology)
                if roots == ['store'] and snapshot['store']['code'] == 503:
                    if DECISION is None:
                        EPISODE += 1
                        DECISION = {'id':f'fault-{int(time.time())}-{EPISODE}', 'target':'benchmark-store',
                            'action':'clear_fault', 'confidence':0.95,
                            'confidence_type':'heuristic_policy_score_not_probability',
                            'reason':'sustained direct store 503 and cascading callers; controlled benchmark policy',
                            'topology_source':'observed_traces' if observed else 'declared_configuration',
                            'created_at':time.time()}
                else:
                    DECISION = None
            if time.time()-(PERSISTENCE['last_saved_at'] or 0) >= 15:
                checkpoint()
            time.sleep(INTERVAL)


@app.on_event('startup')
def startup():
    global EPISODE
    if STATE_PATH:
        try:
            state = state_store.load(STATE_PATH)
            history = state.get('history', [])[-120:]
            spans = state.get('spans', [])[-5000:]
            edges = {tuple(edge) for edge in state.get('edges', [])}
            counts = {(name,code):int(count) for name,code,count in state.get('counts', [])}
            # Validate before assigning anything; current health and proposals start fresh.
            if any(set(row) != set(SERVICES) or any(not isinstance(v,(int,float)) for v in row.values()) for row in history):
                raise ValueError('invalid latency history')
            restored_spans = collections.OrderedDict(((trace,span),(service,parent)) for trace,span,service,parent in spans)
            HISTORY.extend(history)
            SPANS.update(restored_spans)
            EDGES.update(edges)
            COUNTS.update(counts)
            EPISODE = int(state.get('episode', 0))
            PERSISTENCE.update(restored_samples=len(HISTORY),restored_spans=len(SPANS))
        except (OSError,ValueError,TypeError,KeyError) as exc:
            PERSISTENCE['error'] = str(exc)
    threading.Thread(target=monitor, daemon=True).start()
    if os.getenv('BOUTIQUE_OBSERVER','true').lower() == 'true':
        observer.start(lambda: list(EDGES))


@app.on_event('shutdown')
def shutdown():
    checkpoint()


@app.get('/healthz')
def health():
    return {'ok':True}


@app.get('/decision')
def decision():
    with LOCK:
        if DECISION and time.time()-DECISION['created_at'] < 120:
            return dict(DECISION)
    return Response(status_code=204)


@app.get('/status')
def status():
    with LOCK:
        return {'mode':'observe', 'persistence':dict(PERSISTENCE), 'probes':dict(LATEST), 'decision':DECISION,
                'samples':len(HISTORY), 'trace_spans_retained':len(SPANS),
                'boutique':{k:v for k,v in observer.diagnosis().items() if k not in ('topology','evidence')},
                'limitations':['topology ranking is a heuristic', 'PC does not identify intervention effects',
                               'shared laptop samples violate IID assumptions', 'in-cluster controller is not out-of-band']}


@app.get('/graph')
def graph():
    with LOCK:
        rows = list(HISTORY)
        edges = sorted(EDGES)
    data = {k:[row[k] for row in rows] for k in SERVICES} if rows else {}
    return {'trace_topology':[list(e) for e in edges], 'declared_topology':DECLARED,
            'discovery':discover(data), 'intervention_probability':None}


@app.get('/diagnosis')
def boutique_diagnosis():
    return observer.diagnosis()


@app.get('/diagnosis/series')
def boutique_series():
    return observer.series()


@app.get('/causal-decision')
def causal_decision():
    diag = observer.diagnosis()
    return causal.decide(observer.series(), diag, diag.get('topology') or observer.DOCUMENTED)


@app.post('/analyze')
async def analyze(request: Request):
    data = await request.json()
    if len(data) > 30 or any(len(v) > 2000 for v in data.values()):
        raise HTTPException(413,'too many observations')
    try:
        return discover(data)
    except (ValueError,TypeError) as exc:
        raise HTTPException(400,str(exc))


@app.post('/v1/traces')
async def traces(request: Request):
    body = await request.body()
    if len(body) > 4*1024*1024:
        raise HTTPException(413,'trace batch too large')
    if request.headers.get('content-encoding') == 'gzip':
        body = gzip.decompress(body)
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(415,'OTLP JSON required')
    with LOCK:
        for resource in payload.get('resourceSpans',[]):
            attrs = resource.get('resource',{}).get('attributes',[])
            service = next((a.get('value',{}).get('stringValue') for a in attrs if a.get('key') == 'service.name'),'unknown')
            for scope in resource.get('scopeSpans',[]):
                for span in scope.get('spans',[]):
                    key = (span.get('traceId'),span.get('spanId'))
                    SPANS[key] = (service,span.get('parentSpanId'))
        # Parents and children can arrive in different collector batches.
        for (trace,span),(service,parent) in SPANS.items():
            upstream = SPANS.get((trace,parent))
            if upstream and upstream[0] != service:
                EDGES.add((upstream[0],service))
        while len(SPANS) > 5000:
            SPANS.popitem(last=False)
    return {}


@app.get('/metrics')
def metrics():
    with LOCK:
        lines = ['# TYPE causal_probe_requests_total counter']
        for (name,code),count in sorted(COUNTS.items()):
            lines.append(f'causal_probe_requests_total{{service="{name}",code="{code}"}} {count}')
        lines += ['# TYPE causal_probe_success gauge']
        for name,row in LATEST.items():
            lines.append(f'causal_probe_success{{service="{name}"}} {int(row["ok"])}')
        lines += ['# TYPE causal_trace_edges gauge', f'causal_trace_edges {len(EDGES)}',
                  '# TYPE causal_observation_samples gauge', f'causal_observation_samples {len(HISTORY)}']
    diag = observer.diagnosis()
    lines += ['# TYPE causal_boutique_anomalous gauge',
              f'causal_boutique_anomalous {int(diag.get("state") in ("diagnosed","anomaly_unconfirmed"))}',
              '# TYPE causal_diagnosis_root gauge']
    for name in observer.SERVICES:
        lines.append(f'causal_diagnosis_root{{service="{name}"}} {int(diag.get("root_cause") == name)}')
    lines += ['# TYPE causal_diagnosis_suspect_score gauge']
    for name,score in sorted((diag.get('suspect_scores') or {}).items()):
        lines.append(f'causal_diagnosis_suspect_score{{service="{name}"}} {score}')
    ttd = (diag.get('episode') or {}).get('detection_to_diagnosis_seconds')
    if ttd is not None:
        lines += ['# TYPE causal_diagnosis_ttd_seconds gauge', f'causal_diagnosis_ttd_seconds {ttd}']
    decision = causal.decide(observer.series(), diag, diag.get('topology') or observer.DOCUMENTED)
    lines += ['# TYPE causal_pc_root gauge']
    for name in observer.SERVICES:
        lines.append(f'causal_pc_root{{service="{name}"}} {int(decision.get("root_cause") == name)}')
    lines += ['# TYPE causal_pc_agrees_with_heuristic gauge',
              f'causal_pc_agrees_with_heuristic {int(bool(decision.get("agrees_with_heuristic")))}']
    lines += ['# TYPE causal_observer_up gauge', f'causal_observer_up {int(bool(diag["observer"]["ok"]))}']
    return Response('\n'.join(lines)+'\n',media_type='text/plain; version=0.0.4')
