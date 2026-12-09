"""Build the interventional table P(recovery | do(action), fault kind) from results/trials.csv.
Chaos classes were injected by the harness (randomised order, fixed seed) and the action was
applied by us, so every cell is an interventional estimate, not an observational one."""
import csv, json, math, os, statistics, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'results/trials.csv')
DST = os.path.join(ROOT, 'research/brain/counterfactual_table.json')
CLASS_KIND = {'A': 'resource', 'B': 'latency', 'C': 'errors'}   # verify against ACTIONS keys in causal.py


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


rows = [r for r in csv.DictReader(open(SRC)) if r['recovered'] in ('0', '1')]
kinds = {}
for kind in CLASS_KIND.values():
    kinds[kind] = {}
for cls, kind in CLASS_KIND.items():
    for action in sorted({r['action'] for r in rows if r['cls'] == cls}):
        sel = [r for r in rows if r['cls'] == cls and r['action'] == action]
        n, k = len(sel), sum(int(r['recovered']) for r in sel)
        times = [float(r['action_to_recovery_s']) for r in sel if r['recovered'] == '1' and r['action_to_recovery_s']]
        lo, hi = wilson(k, n)
        kinds[kind][action] = dict(n=n, k=k, p=round(k / n, 3), lo=round(lo, 3), hi=round(hi, 3),
                                   median_s=round(statistics.median(times), 1) if times else None)
json.dump(dict(generated=__import__('time').strftime('%Y-%m-%d %H:%M:%S'), trials=len(rows), kinds=kinds),
          open(DST, 'w'), indent=1)
print('wrote', DST, 'from', len(rows), 'trials')
for kind, t in kinds.items():
    print(kind, {a: f"{v['k']}/{v['n']}" for a, v in t.items()})
