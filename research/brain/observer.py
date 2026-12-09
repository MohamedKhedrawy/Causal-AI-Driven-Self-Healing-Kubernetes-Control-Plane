"""Online Boutique observer: Prometheus signals + merged topology -> root-cause localization.

Signals (all read from Prometheus, nothing is guessed):
  * edge latency p99 and error ratio  <- traces_spanmetrics_* (CLIENT spans, caller -> callee)
  * CPU throttling ratio per service  <- cAdvisor cfs_throttled_periods / cfs_periods
  * memory saturation per service     <- cAdvisor working_set / spec_memory_limit
Topology = documented Online Boutique call graph merged with trace-derived edges.
Localization = a suspect service with no suspect downstream of it (topology walk).
This step is localization only; causal discovery / do-calculus come in later steps.
"""
import collections
import json
import math
import os
import re
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PROM = os.getenv('PROMETHEUS_URL', 'http://prometheus.observability:9090').rstrip('/')
NAMESPACE = os.getenv('BOUTIQUE_NAMESPACE', 'demo')
FRONTEND = os.getenv('BOUTIQUE_FRONTEND_URL', 'http://frontend.demo').rstrip('/')
POLL = max(5, int(os.getenv('OBSERVER_INTERVAL_SECONDS', '5')))
GENERATE_TRAFFIC = os.getenv('OBSERVER_TRAFFIC', 'true').lower() == 'true'

SERVICES = ['frontend', 'adservice', 'cartservice', 'checkoutservice', 'currencyservice',
            'emailservice', 'paymentservice', 'productcatalogservice',
            'recommendationservice', 'shippingservice', 'redis-cart']
DOCUMENTED = [('frontend', s) for s in ('adservice', 'cartservice', 'checkoutservice', 'currencyservice',
                                        'productcatalogservice', 'recommendationservice', 'shippingservice')]
DOCUMENTED += [('checkoutservice', s) for s in ('cartservice', 'currencyservice', 'emailservice',
                                                'paymentservice', 'productcatalogservice', 'shippingservice')]
DOCUMENTED += [('recommendationservice', 'productcatalogservice'), ('cartservice', 'redis-cart')]

# Thresholds (kept explicit so they can be reported in the methodology chapter).
LAT_FACTOR, LAT_MARGIN, LAT_WARMUP_ABS = 3.0, 0.25, 1.0
ERR_RATIO = 0.05
THROTTLE_MIN, MEMORY_RATIO = 0.25, 0.85
CPU_SATURATION = 0.5      # throttling only counts when usage is near the CPU limit
MEAN_FACTOR, MEAN_MARGIN = 2.0, 0.1   # mean latency must also shift (p99 alone is noisy at low traffic)
MIN_BASELINE = 6          # samples before a baseline is trusted
CONFIRM_POLLS = 3         # consecutive anomalous polls before a diagnosis is published

_SEL = f'namespace="{NAMESPACE}",container!="",container!="POD"'
Q_P99 = ('histogram_quantile(0.99, sum by (le, service_name, span_name, span_kind)'
         '(rate(traces_spanmetrics_duration_seconds_bucket[1m])))')
Q_MEAN = ('sum by (service_name, span_name, span_kind)(rate(traces_spanmetrics_duration_seconds_sum[1m]))'
          ' / sum by (service_name, span_name, span_kind)(rate(traces_spanmetrics_duration_seconds_count[1m]))')
Q_CALLS = 'sum by (service_name, span_name, span_kind, status_code)(rate(traces_spanmetrics_calls_total[1m]))'
Q_THROTTLE = (f'sum by (pod)(rate(container_cpu_cfs_throttled_periods_total{{{_SEL}}}[1m]))'
              f' / sum by (pod)(rate(container_cpu_cfs_periods_total{{{_SEL}}}[1m]))')
Q_MEMORY = (f'sum by (pod)(container_memory_working_set_bytes{{{_SEL}}})'
            f' / sum by (pod)(container_spec_memory_limit_bytes{{{_SEL}}} > 0)')

Q_CPU_SAT = (f'sum by (pod)(rate(container_cpu_usage_seconds_total{{{_SEL}}}[1m]))'
             f' / sum by (pod)(container_spec_cpu_quota{{{_SEL}}} / container_spec_cpu_period{{{_SEL}}})')

_KEYS = sorted(((re.sub(r'[^a-z0-9]', '', s), s) for s in SERVICES), key=lambda k: -len(k[0]))

LOCK = threading.RLock()
STATE = {'ok': False, 'error': None, 'last_poll': None, 'polls': 0}
BASELINE = collections.defaultdict(lambda: collections.deque(maxlen=60))
STREAK = collections.Counter()
SERIES = collections.deque(maxlen=360)      # per-poll service-level rows, for causal discovery later
DIAGNOSIS = {'state': 'warming_up'}
EPISODE = {'id': 0, 'first_anomaly_at': None, 'diagnosed_at': None, 'root_cause': None}
TRAFFIC = collections.Counter()


def _norm(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def match_service(text):
    """Map a span/service label to a Boutique service (longest name first)."""
    flat = _norm(text)
    return next((name for key, name in _KEYS if key in flat), None)


def pod_service(pod):
    parts = (pod or '').split('-')
    name = '-'.join(parts[:-2]) if len(parts) > 2 else pod
    return name if name in SERVICES else None


def query(promql):
    url = f'{PROM}/api/v1/query?' + urllib.parse.urlencode({'query': promql})
    with urllib.request.urlopen(url, timeout=5) as response:
        body = json.loads(response.read())
    if body.get('status') != 'success':
        raise ValueError(body.get('error', 'prometheus query failed'))
    out = []
    for row in body['data']['result']:
        try:
            value = float(row['value'][1])
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        if not math.isnan(value) and not math.isinf(value):
            out.append((row['metric'], value))
    return out


def _edge(labels):
    if 'CLIENT' not in (labels.get('span_kind') or '').upper():
        return None
    caller = match_service(labels.get('service_name'))
    callee = match_service(labels.get('span_name'))
    if caller and callee and caller != callee:
        return caller, callee
    return None


def collect():
    """One snapshot of edge and resource signals from Prometheus."""
    p99, mean, calls, errors = {}, {}, collections.Counter(), collections.Counter()
    for target, promql in ((p99, Q_P99), (mean, Q_MEAN)):
        for labels, value in query(promql):
            edge = _edge(labels)
            if edge:
                target[edge] = max(target.get(edge, 0.0), value)
    for labels, value in query(Q_CALLS):
        edge = _edge(labels)
        if edge:
            calls[edge] += value
            if 'ERROR' in (labels.get('status_code') or '').upper():
                errors[edge] += value
    throttle, memory, cpu_sat = {}, {}, {}
    for target, promql in ((throttle, Q_THROTTLE), (memory, Q_MEMORY), (cpu_sat, Q_CPU_SAT)):
        for labels, value in query(promql):
            service = pod_service(labels.get('pod'))
            if service:
                target[service] = max(target.get(service, 0.0), value)
    err_ratio = {e: errors[e] / calls[e] for e in calls if calls[e] > 0}
    return {'p99': p99, 'mean': mean, 'err': err_ratio, 'throttle': throttle, 'memory': memory,
            'cpu_sat': cpu_sat}


def _baseline(key):
    rows = BASELINE[key]
    return statistics.median(rows) if len(rows) >= MIN_BASELINE else None


def _downstream(node, edges):
    seen, stack = set(), [node]
    while stack:
        current = stack.pop()
        for a, b in edges:
            if a == current and b not in seen:
                seen.add(b)
                stack.append(b)
    return seen


def localize(snapshot, edges):
    """Return (suspect scores, evidence list, root list). Pure function: unit-testable."""
    scores, evidence, anomalous_keys = collections.Counter(), [], set()
    for edge, value in snapshot['p99'].items():
        base = _baseline(('p99',) + edge)
        limit = max(base * LAT_FACTOR, base + LAT_MARGIN) if base is not None else LAT_WARMUP_ABS
        mean_value = snapshot.get('mean', {}).get(edge)
        mean_base = _baseline(('mean',) + edge)
        mean_limit = (max(mean_base * MEAN_FACTOR, mean_base + MEAN_MARGIN) if mean_base is not None
                      else LAT_WARMUP_ABS / 2)
        mean_shifted = mean_value is None or mean_value > mean_limit
        if value > limit:
            anomalous_keys.add(('p99',) + edge)   # never learn from it, even if not scored
        if value > limit and mean_shifted:
            anomalous_keys.add(('mean',) + edge)
            scores[edge[1]] += 1.0
            evidence.append({'signal': 'edge_p99_seconds', 'edge': list(edge), 'value': round(value, 4),
                             'threshold': round(limit, 4), 'baseline': base,
                             'mean_seconds': None if mean_value is None else round(mean_value, 4),
                             'mean_threshold': round(mean_limit, 4)})
    for edge, value in snapshot['err'].items():
        if value > ERR_RATIO:
            anomalous_keys.add(('err',) + edge)
            scores[edge[1]] += 1.0
            evidence.append({'signal': 'edge_error_ratio', 'edge': list(edge), 'value': round(value, 4),
                             'threshold': ERR_RATIO})
    for service, value in snapshot['throttle'].items():
        base = _baseline(('throttle', service))
        limit = max(THROTTLE_MIN, 2 * base) if base is not None else THROTTLE_MIN
        saturation = snapshot.get('cpu_sat', {}).get(service)
        saturated = saturation > CPU_SATURATION if saturation is not None else value > 2 * THROTTLE_MIN
        if value > limit:
            anomalous_keys.add(('throttle', service))
        if value > limit and saturated:
            scores[service] += 2.0      # a saturated resource is direct evidence on the node itself
            evidence.append({'signal': 'cpu_throttle_ratio', 'service': service, 'value': round(value, 4),
                             'threshold': round(limit, 4), 'baseline': base,
                             'cpu_limit_usage': None if saturation is None else round(saturation, 4),
                             'cpu_limit_usage_threshold': CPU_SATURATION})
    for service, value in snapshot['memory'].items():
        if value > MEMORY_RATIO:
            anomalous_keys.add(('memory', service))
            scores[service] += 2.0
            evidence.append({'signal': 'memory_limit_ratio', 'service': service, 'value': round(value, 4),
                             'threshold': MEMORY_RATIO})
    suspects = set(scores)
    roots = sorted((s for s in suspects if not (_downstream(s, edges) & suspects)),
                   key=lambda s: (-scores[s], s))
    return dict(scores), evidence, roots, anomalous_keys


def _learn(snapshot, anomalous_keys):
    """Only healthy observations feed the baseline, so a long fault cannot become 'normal'."""
    for edge, value in snapshot['p99'].items():
        if ('p99',) + edge not in anomalous_keys:
            BASELINE[('p99',) + edge].append(value)
    for edge, value in snapshot.get('mean', {}).items():
        if ('p99',) + edge not in anomalous_keys and ('mean',) + edge not in anomalous_keys:
            BASELINE[('mean',) + edge].append(value)
    for service, value in snapshot['throttle'].items():
        if ('throttle', service) not in anomalous_keys:
            BASELINE[('throttle', service)].append(value)


def _series_row(snapshot, now):
    row = {'time': now}
    for service in SERVICES:
        incoming = [v for (a, b), v in snapshot['p99'].items() if b == service]
        row[service] = {'p99_in': max(incoming) if incoming else None,
                        'throttle': snapshot['throttle'].get(service),
                        'memory': snapshot['memory'].get(service),
                        'cpu_limit_usage': snapshot.get('cpu_sat', {}).get(service)}
    return row


def step(trace_edges=()):
    global DIAGNOSIS
    snapshot = collect()
    now = time.time()
    with LOCK:
        edges = sorted(set(DOCUMENTED) | {(a, b) for a, b in trace_edges if a in SERVICES and b in SERVICES})
        scores, evidence, roots, anomalous_keys = localize(snapshot, edges)
        _learn(snapshot, anomalous_keys)
        SERIES.append(_series_row(snapshot, now))
        if roots:
            if EPISODE['first_anomaly_at'] is None:
                EPISODE.update(id=EPISODE['id'] + 1, first_anomaly_at=now, diagnosed_at=None, root_cause=None)
            STREAK[roots[0]] += 1
            for other in list(STREAK):
                if other != roots[0]:
                    STREAK[other] = 0
            confirmed = STREAK[roots[0]] >= CONFIRM_POLLS
            if confirmed and EPISODE['diagnosed_at'] is None:
                EPISODE.update(diagnosed_at=now, root_cause=roots[0])
            state = 'diagnosed' if confirmed else 'anomaly_unconfirmed'
        else:
            STREAK.clear()
            if EPISODE['first_anomaly_at'] is not None:
                EPISODE.update(first_anomaly_at=None)
            state = 'healthy'
        ttd = (EPISODE['diagnosed_at'] - EPISODE['first_anomaly_at']
               if EPISODE['diagnosed_at'] and EPISODE['first_anomaly_at'] else None)
        DIAGNOSIS = {'state': state, 'root_cause': roots[0] if state == 'diagnosed' else None,
                     'root_candidates': roots, 'suspect_scores': scores, 'evidence': evidence,
                     'episode': dict(EPISODE, detection_to_diagnosis_seconds=ttd),
                     'topology': [list(e) for e in edges],
                     'method': 'topology_localization_over_prometheus_signals',
                     'note': 'localization heuristic; causal discovery and do-calculus are separate steps',
                     'updated_at': now}
        STATE.update(ok=True, error=None, last_poll=now, polls=STATE['polls'] + 1)


def _traffic():
    """Light synthetic shopper so spanmetrics exist even when nobody browses."""
    paths = ['/', '/cart', '/product/OLJCESPC7Z']
    while True:
        for path in paths:
            try:
                with urllib.request.urlopen(FRONTEND + path, timeout=5) as response:
                    response.read(512)
                    TRAFFIC[str(response.status)] += 1
            except urllib.error.HTTPError as exc:
                TRAFFIC[str(exc.code)] += 1
            except (OSError, ValueError):
                TRAFFIC['0'] += 1
        time.sleep(3)


def run(trace_edges_fn=lambda: ()):
    if GENERATE_TRAFFIC:
        threading.Thread(target=_traffic, daemon=True).start()
    while True:
        try:
            step(trace_edges_fn())
        except Exception as exc:  # keep observing; surface the error in /diagnosis
            with LOCK:
                STATE.update(ok=False, error=f'{type(exc).__name__}: {exc}')
        time.sleep(POLL)


def start(trace_edges_fn=lambda: ()):
    threading.Thread(target=run, args=(trace_edges_fn,), daemon=True).start()


def diagnosis():
    with LOCK:
        return dict(DIAGNOSIS, observer=dict(STATE), traffic=dict(TRAFFIC),
                    prometheus=PROM, namespace=NAMESPACE, series_samples=len(SERIES))


def series():
    with LOCK:
        return list(SERIES)
