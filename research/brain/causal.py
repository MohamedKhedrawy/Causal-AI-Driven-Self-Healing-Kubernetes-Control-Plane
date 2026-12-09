"""Causal decision layer: PC skeleton on a window of Prometheus-derived series + call-graph orientation.

What is real here: PC-stable (Fisher-Z) runs on the observed window; edges it removes
(conditional independence) are dropped. What is background knowledge: the *direction*
of an edge comes from the documented call graph (a fault propagates callee -> caller) and
from the physical order resource -> latency of the same service. PC itself orients only
colliders. Assumes linear Gaussian, no latent confounders, and ignores autocorrelation:
state these limitations in the report.
"""
import itertools
import time

import observer
import counterfactual
from inference import discover

MIN_SAMPLES = 30
WINDOW = 60
MAX_VARS = 10
ALPHA = 0.01
ACTIONS = {'resource': ['restart', 'scale_up'], 'latency': ['restart', 'isolate_network'],
           'errors': ['restart', 'isolate_network']}


def _fill(rows, service, key):
    out, last = [], 0.0
    for row in rows:
        value = row.get(service, {}).get(key)
        last = last if value is None else value
        out.append(float(last))
    return out


def build_variables(rows, services):
    data = {}
    for s in services:
        data['lat:' + s] = _fill(rows, s, 'p99_in')
        cpu, mem = _fill(rows, s, 'cpu_limit_usage'), _fill(rows, s, 'memory')
        data['res:' + s] = [max(a, b) for a, b in zip(cpu, mem)]
    return data


def _scope(suspects, edges):
    """Suspects plus their call-graph neighbours, capped so PC stays cheap."""
    chosen = list(suspects)
    for s in suspects:
        for a, b in edges:
            for n in ((b,) if a == s else (a,) if b == s else ()):
                if n not in chosen:
                    chosen.append(n)
    return chosen[:MAX_VARS // 2 + 1]


def _orient(u, v, edges):
    """Return (cause, effect) service-variable pair or None if direction is not justified."""
    (ku, su), (kv, sv) = u.split(':', 1), v.split(':', 1)
    if su == sv:
        if ku == kv:
            return None
        return (u, v) if ku == 'res' else (v, u)
    if (su, sv) in edges:      # su calls sv: sv's problem shows up at su
        return (v, u)
    if (sv, su) in edges:
        return (u, v)
    return None


def decide(rows, diagnosis, edges):
    edges = {tuple(e) for e in edges}
    suspects = list(diagnosis.get('suspect_scores') or {})
    base = {'method': 'pc_skeleton_plus_callgraph_orientation', 'created_at': time.time(),
            'heuristic_root': diagnosis.get('root_cause'), 'candidate_actions_ranked': False,
            'intervention_probability': None,
            'limitations': ['linear Gaussian Fisher-Z', 'samples are autocorrelated (not IID)',
                            'direction comes from the call graph, not from PC',
                            'action ranking = empirical P(recovery | do(action)) from randomised chaos trials; small n, per fault kind']}
    if not suspects:
        return dict(base, status='no_anomaly', root_cause=None)
    window = rows[-WINDOW:]
    services = _scope(suspects, edges)
    data = build_variables(window, services)
    if len(window) < MIN_SAMPLES:
        return dict(base, status='insufficient_samples_for_pc', samples=len(window),
                    root_cause=diagnosis.get('root_cause'), root_source='heuristic_fallback')
    graph = discover(data, alpha=ALPHA, max_condition=2)
    pc_edges = [tuple(e) for e in graph.get('undirected', [])] + [tuple(e) for e in graph.get('directed', [])]
    causal, unoriented = [], []
    for u, v in pc_edges:
        pair = _orient(u, v, edges)
        (causal if pair else unoriented).append(pair or (u, v))
    svc = lambda name: name.split(':', 1)[1]
    incoming = {s: 0 for s in suspects}
    for cause, effect in causal:
        if svc(effect) in incoming and svc(cause) in incoming and svc(cause) != svc(effect):
            incoming[svc(effect)] += 1
    # a suspect is a root cause if no other suspect causes it in the PC-supported graph
    roots = sorted((s for s in suspects if incoming[s] == 0),
                   key=lambda s: (-diagnosis['suspect_scores'][s], s))
    demoted = sorted(set(suspects) - set(roots))
    root = roots[0] if roots else None
    evidence = [e for e in diagnosis.get('evidence', [])
                if root in (e.get('service'), *(e.get('edge') or [])[1:])]
    kinds = {'resource' if e['signal'] in ('cpu_throttle_ratio', 'memory_limit_ratio') else
             'errors' if e['signal'] == 'edge_error_ratio' else 'latency' for e in evidence}
    kind = 'resource' if 'resource' in kinds else 'errors' if 'errors' in kinds else 'latency'
    ranked = counterfactual.rank(kind)
    return dict(base, status='decided' if root else 'no_root', root_cause=root,
                root_source='pc_demoted_downstream_suspects' if demoted else 'pc_found_no_suspect_to_demote',
                demoted_suspects=demoted,
                confirmed=diagnosis.get('state') == 'diagnosed',
                agrees_with_heuristic=(root == diagnosis.get('root_cause')
                                       if diagnosis.get('state') == 'diagnosed' else None),
                fault_kind=kind, candidate_actions=[r['action'] for r in ranked] if ranked else ACTIONS[kind],
                candidate_actions_ranked=bool(ranked), intervention_probability=ranked,
                samples=len(window),
                variables=sorted(data), pc={'status': graph.get('status'), 'tests': graph.get('tests'),
                                            'alpha': ALPHA},
                causal_edges=[[a, b] for a, b in causal], unoriented_edges=[list(e) for e in unoriented])
