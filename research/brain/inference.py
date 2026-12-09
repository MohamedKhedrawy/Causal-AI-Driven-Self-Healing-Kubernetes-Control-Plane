"""Small PC-stable skeleton with Fisher-Z tests and conservative orientations.

Assumes IID samples, causal sufficiency, faithfulness and linear Gaussian data.
Temporal dependence, latent causes and selection bias invalidate causal claims.
Unoriented edges stay unoriented; topology is reported independently.
"""
import itertools
import math


def solve(matrix, vector):
    a = [list(row) + [v] for row, v in zip(matrix, vector)]
    n = len(a)
    for i in range(n):
        pivot = max(range(i, n), key=lambda k: abs(a[k][i]))
        a[i], a[pivot] = a[pivot], a[i]
        if abs(a[i][i]) < 1e-10:
            raise ValueError('singular conditioning matrix')
        divisor = a[i][i]
        a[i] = [v / divisor for v in a[i]]
        for j in range(n):
            if j != i:
                f = a[j][i]
                a[j] = [v - f * w for v, w in zip(a[j], a[i])]
    return [row[-1] for row in a]


def residual(values, conditions):
    centered = [x - sum(values)/len(values) for x in values]
    if not conditions:
        return centered
    cols = [[x - sum(c)/len(c) for x in c] for c in conditions]
    gram = [[sum(x*y for x,y in zip(a,b)) for b in cols] for a in cols]
    beta = solve(gram, [sum(x*y for x,y in zip(c,centered)) for c in cols])
    return [y - sum(b*c[i] for b,c in zip(beta,cols)) for i,y in enumerate(centered)]


def fisher_z(x, y, conditions=()):
    n = len(x)
    if n <= len(conditions) + 3:
        raise ValueError('insufficient samples')
    a, b = residual(x,conditions), residual(y,conditions)
    denom = math.sqrt(sum(v*v for v in a) * sum(v*v for v in b))
    if denom < 1e-12:
        raise ValueError('constant variable')
    r = max(-0.9999999, min(0.9999999, sum(u*v for u,v in zip(a,b))/denom))
    z = math.sqrt(n-len(conditions)-3) * abs(math.atanh(r))
    return math.erfc(z/math.sqrt(2))


def discover(data, alpha=0.01, max_condition=2):
    if not data:
        return {'status': 'insufficient_data', 'samples': 0, 'undirected': [], 'directed': []}
    lengths = {len(v) for v in data.values()}
    if len(lengths) != 1:
        raise ValueError('columns must have equal lengths')
    if any(not math.isfinite(x) for v in data.values() for x in v):
        raise ValueError('observations must be finite')
    n = next(iter(lengths))
    names = sorted(k for k,v in data.items() if n and max(v)-min(v) > 1e-9)
    if n < 30 or len(names) < 2:
        return {'status':'insufficient_variation_or_samples', 'samples':n, 'variables':names,
                'undirected':[], 'directed':[]}
    adj = {a:set(names)-{a} for a in names}
    sep = {}
    tests = 0
    for size in range(max_condition+1):
        snapshot = {a:set(v) for a,v in adj.items()}
        removes = []
        for a,b in itertools.combinations(names,2):
            if b not in snapshot[a]:
                continue
            pools = [snapshot[a]-{b},snapshot[b]-{a}]
            removed = False
            for pool in pools:
                for cond in itertools.combinations(sorted(pool),size):
                    try:
                        p = fisher_z(data[a],data[b],[data[c] for c in cond])
                    except ValueError:
                        continue
                    tests += 1
                    if p > alpha:
                        removes.append((a,b)); sep[frozenset((a,b))] = set(cond)
                        removed = True
                        break
                if removed:
                    break
        for a,b in removes:
            adj[a].discard(b); adj[b].discard(a)
    arrows = set()
    for b in names:
        for a,c in itertools.combinations(sorted(adj[b]),2):
            if c not in adj[a] and b not in sep.get(frozenset((a,c)),set()):
                arrows.add((a,b)); arrows.add((c,b))
    # Conflicting orientations are left ambiguous.
    arrows = {edge for edge in arrows if edge[::-1] not in arrows}
    undirected = [[a,b] for a,b in itertools.combinations(names,2)
                  if b in adj[a] and (a,b) not in arrows and (b,a) not in arrows]
    return {'status':'observational_cpdag_partial', 'algorithm':'PC-stable bounded conditioning + collider orientation',
            'samples':n, 'alpha':alpha, 'tests':tests, 'variables':names,
            'undirected':undirected, 'directed':[list(e) for e in sorted(arrows)]}


def root_candidates(failing, edges):
    """Caller -> callee topology; prefer failing nodes without a failing callee."""
    failing = set(failing)
    return sorted(a for a in failing if not any(x == a and y in failing for x,y in edges))
