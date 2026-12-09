#!/usr/bin/env python3
"""PDF 5.3.C  --  Secondary Cascade Rate (SCR) and control-plane overhead.

SCR      : share of automated actions after which a service that was healthy just before the action
           starts failing (error ratio >= ERR for >= 3 consecutive 5 s steps within 120 s).
           'none' trials are the control: they show how often a secondary outage happens without any action.
Overhead : CPU / memory of causal-system as a percentage of measured machine capacity.
Both are computed after the fact from Prometheus + results/trials.csv. Read-only.
"""
import argparse, csv, json, math, os, time, urllib.parse, urllib.request

PROM = os.environ.get('PROM', 'http://127.0.0.1:9090')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR, STEP, CONSEC, PRE, POST = 0.05, 5, 3, 60, 120
CALLS = {'frontend': ['adservice', 'cartservice', 'checkoutservice', 'currencyservice', 'productcatalogservice',
                      'recommendationservice', 'shippingservice'],
         'checkoutservice': ['cartservice', 'currencyservice', 'emailservice', 'paymentservice',
                             'productcatalogservice', 'shippingservice'],
         'recommendationservice': ['productcatalogservice'], 'cartservice': ['redis-cart']}
ERR_Q = ('sum by (service_name)(rate(traces_spanmetrics_calls_total{span_kind=~".*SERVER.*",status_code=~".*ERROR.*"}[30s]))'
         ' / sum by (service_name)(rate(traces_spanmetrics_calls_total{span_kind=~".*SERVER.*"}[30s]))')


def prom_range(query, start, end, step=STEP):
    url = PROM + '/api/v1/query_range?' + urllib.parse.urlencode(
        dict(query=query, start=start, end=end, step=step))
    with urllib.request.urlopen(url, timeout=30) as r:
        d = json.load(r)
    return d['data']['result'] if d.get('status') == 'success' else []


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 1.0
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def callers(svc):
    return [c for c, callees in CALLS.items() if svc in callees]


def action_scope(action, target):
    if action == 'restart_callers':
        return {target, *callers(target)}
    return {target}


def overhead(hours, end):
    start = end - int(hours * 3600)
    sel = 'namespace="causal-system",container!="",container!="POD"'
    print(f'## Control-plane overhead (namespace causal-system, last {hours} h, target < 3 %)')
    for label, numerator, machine in (
        ('CPU (cores)', f'sum(rate(container_cpu_usage_seconds_total{{{sel}}}[5m]))', 'machine_cpu_cores'),
        ('memory (bytes)', f'sum(container_memory_working_set_bytes{{{sel}}})', 'machine_memory_bytes'),
    ):
        # The two k3d nodes report the same physical guest, identified by system_uuid.
        denominator = f'sum(max by (system_uuid) ({machine}{{system_uuid!=""}}))'
        raw = prom_range(numerator, start, end, 60)
        cap = prom_range(denominator, start, end, 60)
        caps = {t: float(v) for series in cap for t, v in series['values'] if float(v) > 0}
        points = [(t, float(v)) for series in raw for t, v in series['values']
                  if t in caps and math.isfinite(float(v))]
        if not points:
            print(f'- {label}: no samples with a measured VM capacity')
            continue
        pct = [100 * v / caps[t] for t, v in points]
        first = time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(points[0][0]))
        last = time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(points[-1][0]))
        print(f'- {label}: mean {sum(pct) / len(pct):.2f} %, peak {max(pct):.2f} % '
              f'({len(pct)} samples, {first} to {last})')
    print()


def locate_action(row):
    """Prefer the logged action epoch; estimate it from diagnosis only for legacy trials."""
    if row.get('t_action_epoch'):
        return float(row['t_action_epoch'])
    start = int(row['run_id'].rsplit('-', 1)[1]); root = row['diagnosed_root']
    res = prom_range(f'causal_diagnosis_root{{service="{root}"}}', start, start + 900)
    pts = [(float(t), float(v)) for t, v in res[0]['values']] if res else []
    if not pts or pts[0][1] == 1:
        return None                      # series missing, or stale from the previous trial
    for t, v in pts:
        if v == 1:
            return t + 3
    return None


def victims(t_act):
    res = prom_range(ERR_Q, int(t_act - PRE), int(t_act + POST))
    found = {}
    observable = False
    for s in res:
        svc = s['metric'].get('service_name', '?')
        pts = [(float(t), float(v)) for t, v in s['values'] if math.isfinite(float(v))]
        pre = [v for t, v in pts if t < t_act]
        post = [(t, v) for t, v in pts if t >= t_act]
        if not pre or not post:
            continue
        observable = True
        if max(pre) >= ERR:
            continue                     # already failing before the action: not a secondary outage
        run = best = 0
        prior = None
        for t, v in post:
            run = (run + 1 if prior is not None and t - prior == STEP else 1) if v >= ERR else 0
            best = max(best, run)
            prior = t
        if best >= CONSEC:
            found[svc] = round(max(v for _, v in post), 2)
    return found if observable else None


def scr(path):
    with open(path, newline='') as stream:
        rows = [r for r in csv.DictReader(stream)
            if r['diagnosed_root'] and r['recovered'] in ('0', '1')]
    stats, detail = {}, []
    for r in rows:
        action = r['action']
        if action == 'b2_rule' and not r['target']:
            continue
        t_act = locate_action(r)
        s = stats.setdefault(action, dict(n=0, any=0, outside=0, skipped=0))
        if t_act is None:
            s['skipped'] += 1; continue
        v = victims(t_act)
        if v is None:
            s['skipped'] += 1
            continue
        scope = set() if action == 'none' else action_scope(
            'restart' if action == 'b2_rule' else action, r['target'] or r['diagnosed_root'])
        outside = {k: x for k, x in v.items() if k not in scope}
        s['n'] += 1; s['any'] += bool(v); s['outside'] += bool(outside)
        if v:
            detail.append((r['run_id'], action, v, sorted(scope)))
    print('## Secondary Cascade Rate (target < 2 %); control = action "none"')
    print('| action | trials | any new failing service | outside the restarted set | skipped |')
    print('|---|---|---|---|---|')
    for a, s in sorted(stats.items()):
        if not s['n']:
            print(f"| {a} | 0 | unmeasured | unmeasured | {s['skipped']} |")
            continue
        lo, hi = wilson(s['any'], s['n']); lo2, hi2 = wilson(s['outside'], s['n'])
        print(f"| {a} | {s['n']} | {s['any']} ({100 * s['any'] / max(s['n'], 1):.0f} %, CI {lo:.2f}-{hi:.2f}) "
              f"| {s['outside']} ({100 * s['outside'] / max(s['n'], 1):.0f} %, CI {lo2:.2f}-{hi2:.2f}) | {s['skipped']} |")
    print('\nTrials with a new failing service (run_id, action, {service: peak error ratio}, restarted set):')
    for d in detail:
        print(' ', d)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--hours', type=float, default=12)
    ap.add_argument('--end-epoch', type=int, help='End the overhead window at a historical Unix timestamp')
    ap.add_argument('--trials', default=os.path.join(ROOT, 'results/trials.csv'))
    ap.add_argument('--skip-scr', action='store_true')
    a = ap.parse_args()
    overhead(a.hours, a.end_epoch if a.end_epoch is not None else int(time.time()))
    if not a.skip_scr:
        scr(a.trials)
