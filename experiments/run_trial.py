#!/usr/bin/env python3
"""One experiment trial: inject fault -> wait for diagnosis -> apply an intervention -> measure recovery.

Usage: python3 experiments/run_trial.py --cls A --action restart [--run 1]
Interventions are executed here (kubectl), as randomised experiments: the recovery rate of each
action per fault class is the empirical estimate of P(Recovery | do(Action), FaultClass).
Action 'none' is the control: the fault expires naturally after its chaos duration.
Results are appended to results/trials.csv.
"""
import argparse, csv, fcntl, json, os, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = {'A': ('chaos/class-a.yaml', 'redis-cart'),
           'B': ('chaos/class-b.yaml', 'productcatalogservice'),
           'C': ('chaos/class-c.yaml', 'cartservice')}
ACTIONS = ('none', 'restart', 'restart_callers', 'scale_up', 'quarantine', 'b2_rule', 'isolate_network')
# documented Online Boutique call graph (same edges the Brain uses): caller -> callee
EDGES = ([('frontend', s) for s in ('adservice', 'cartservice', 'checkoutservice', 'currencyservice',
                                    'productcatalogservice', 'recommendationservice', 'shippingservice')]
         + [('checkoutservice', s) for s in ('cartservice', 'currencyservice', 'emailservice', 'paymentservice',
                                            'productcatalogservice', 'shippingservice')]
         + [('recommendationservice', 'productcatalogservice'), ('cartservice', 'redis-cart')])
QUARANTINED = []


def callers(svc):
    return sorted({a for a, b in EDGES if b == svc})
FAULT_SECONDS = 600          # chaos duration in the class files (10m): the fault must not expire by itself
WINDOW = 300                 # seconds allowed for recovery after the action
NONE_WINDOW = 700            # B1 (no action): long enough to see the fault expire by itself (FAULT_SECONDS)
FIELDS = ['run_id', 'time', 'cls', 'action', 'expected_root', 'diagnosed_root', 'correct', 'heuristic_root',
          'inject_to_diagnosis_s', 'inject_to_recovery_s', 'action_to_recovery_s', 'recovered',
          'recovered_before_expiry', 'timed_out', 'notes', 'target', 'rule', 't_action_epoch', 'fault_kind']
KUBE = os.environ.get('KUBECONFIG') or os.path.join(ROOT, '.kube/config')
BRAIN_CMD = ("import urllib.request,json;g=lambda p:json.load(urllib.request.urlopen('http://127.0.0.1:8000'+p));"
             "print(json.dumps({'diag':g('/diagnosis'),'cd':g('/causal-decision')}))")


def sh(args, check=True, timeout=120):
    out = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                         env=dict(os.environ, KUBECONFIG=KUBE), cwd=ROOT)
    if check and out.returncode:
        raise RuntimeError(f"{' '.join(args)}: {out.stderr.strip()[:300]}")
    return out.stdout


def brain():
    """Return {'diag':..., 'cd':...} or None if the call failed (transient kubectl errors happen)."""
    try:
        text = sh(['kubectl', '-n', 'causal-system', 'exec', 'deploy/causal-brain', '--', 'python', '-c', BRAIN_CMD],
                  timeout=30)
        return json.loads(text)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired):
        return None


def healthy(snap):
    return bool(snap) and snap['diag'].get('state') == 'healthy'


def wait_for(pred, timeout, step=3):
    start = time.time()
    while time.time() - start < timeout:
        snap = brain()
        if pred(snap):
            return snap, time.time()
        time.sleep(step)
    return None, None


def wait_sustained(timeout, stable=30, step=3):
    """Time from which the system stays healthy for `stable` seconds (a single healthy reading is not recovery)."""
    end, since, first = time.time() + timeout + stable, None, None
    while time.time() < end:
        snap = brain()
        if healthy(snap):
            since, first = since or time.time(), first or snap
            if time.time() - since >= stable:
                return first, since
        elif snap is not None:
            since, first = None, None
        time.sleep(step)
    return None, None


def wait_healthy(timeout=420, stable=30):
    """Healthy for `stable` consecutive seconds and enough samples for PC."""
    since, end = None, time.time() + timeout
    while time.time() < end:
        snap = brain()
        ok = healthy(snap) and snap['diag'].get('series_samples', 0) >= 40
        since = (since or time.time()) if ok else None
        if since and time.time() - since >= stable:
            return True
        time.sleep(3)
    return False


def apply_action(action, svc):
    if action == 'none':
        return
    if action in ('restart', 'restart_callers'):
        for name in [svc] + (callers(svc) if action == 'restart_callers' else []):
            sh(['kubectl', '-n', 'demo', 'rollout', 'restart', f'deploy/{name}'])
    elif action == 'scale_up':
        sh(['kubectl', '-n', 'demo', 'scale', f'deploy/{svc}', '--replicas=2'])
    elif action == 'quarantine':
        for pod in sh(['kubectl', '-n', 'demo', 'get', 'pods', '-l', f'app={svc}', '-o', 'name']).split():
            sh(['kubectl', '-n', 'demo', 'label', pod, 'app-'])
            QUARANTINED.append(pod)
    elif action == 'isolate_network':
        policy = (f"apiVersion: networking.k8s.io/v1\nkind: NetworkPolicy\nmetadata: {{name: isolate-{svc}, namespace: demo}}\n"
                  f"spec:\n  podSelector: {{matchLabels: {{app: {svc}}}}}\n  policyTypes: [Ingress]\n")
        subprocess.run(['kubectl', 'apply', '-f', '-'], input=policy, text=True, check=True,
                       env=dict(os.environ, KUBECONFIG=KUBE), capture_output=True)


def cleanup(cls, svc):
    sh(['kubectl', 'delete', '-f', CLASSES[cls][0], '--ignore-not-found'], check=False)
    sh(['kubectl', '-n', 'demo', 'delete', 'networkpolicy', f'isolate-{svc}', '--ignore-not-found'], check=False)
    sh(['kubectl', '-n', 'demo', 'scale', f'deploy/{svc}', '--replicas=1'], check=False)
    while QUARANTINED:
        sh(['kubectl', '-n', 'demo', 'delete', QUARANTINED.pop(), '--ignore-not-found', '--wait=false'], check=False)


def trial(cls, action, run):
    manifest, expected = CLASSES[cls]
    row = dict.fromkeys(FIELDS, '')
    row.update(run_id=f'{cls}-{action}-{run}-{int(time.time())}', time=time.strftime('%Y-%m-%d %H:%M:%S'),
               cls=cls, action=action, expected_root=expected, timed_out='')
    if not wait_healthy():
        row.update(notes='aborted: system never became healthy before injection')
        return row
    t0 = time.time()
    sh(['kubectl', 'apply', '-f', manifest])
    try:
        snap, t_diag = wait_for(lambda s: s and s['diag'].get('state') == 'diagnosed' and s['cd'].get('confirmed'), 150)
        if not snap:
            row.update(timed_out='diagnosis', notes='no confirmed diagnosis within 150s')
            return row
        root = snap['cd'].get('root_cause')
        row.update(diagnosed_root=root, correct=int(root == expected), heuristic_root=snap['diag'].get('root_cause'),
                   inject_to_diagnosis_s=round(t_diag - t0, 1), fault_kind=snap['cd'].get('fault_kind', ''))
        target, rule, act = root or expected, '', action     # act on what the Brain diagnosed, not on ground truth
        if action == 'b2_rule':
            from b2_rule import choose_target
            target, rule = choose_target(snap['diag'].get('evidence', []))
            act = 'restart' if target else 'none'
        row.update(target=target or '', rule=rule)
        t_act = time.time()
        row['t_action_epoch'] = f'{t_act:.3f}'
        apply_action(act, target)
        snap, t_rec = wait_sustained(NONE_WINDOW if action == 'none' else WINDOW)
        if snap:
            row.update(recovered=1, inject_to_recovery_s=round(t_rec - t0, 1), action_to_recovery_s=round(t_rec - t_act, 1),
                       recovered_before_expiry=int(t_rec - t0 < FAULT_SECONDS))
        else:
            row.update(recovered=0, timed_out='recovery')
    finally:
        for svc_ in {expected, row.get('diagnosed_root') or expected, row.get('target') or expected}:
            cleanup(cls, svc_)
    return row


def append_trial(path, row):
    """Append a trial and upgrade a legacy CSV header under the same writer lock."""
    with open(path + '.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(path) and os.path.getsize(path):
            with open(path, newline='') as source:
                reader = csv.DictReader(source)
                fields = reader.fieldnames
                if fields == FIELDS:
                    with open(path, 'a', newline='') as stream:
                        csv.DictWriter(stream, FIELDS).writerow(row)
                    return
                if fields != FIELDS[:-2]:
                    raise ValueError(f'Unexpected trial CSV columns in {path}')
                previous = list(reader)
        else:
            previous = []
        with tempfile.NamedTemporaryFile(mode='w', newline='', dir=os.path.dirname(path) or '.',
                                         delete=False) as stream:
            temporary = stream.name
            try:
                writer = csv.DictWriter(stream, FIELDS)
                writer.writeheader()
                writer.writerows(previous)
                writer.writerow(row)
                stream.flush()
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cls', required=True, choices=CLASSES)
    ap.add_argument('--action', required=True, choices=ACTIONS)
    ap.add_argument('--run', type=int, default=1)
    ap.add_argument('--output', default=os.path.join(ROOT, 'results/trials.csv'),
                    help='Write dedicated measurements to a separate CSV when needed')
    args = ap.parse_args()
    row = trial(args.cls, args.action, args.run)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    append_trial(args.output, row)
    print(json.dumps(row, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
