#!/usr/bin/env python3
"""Run the randomised experiment matrix; resumable (skips cells already in results/trials.csv).

Usage: python3 experiments/run_matrix.py --runs 3 [--classes A,B,C] [--actions none,restart,...] [--dry]
"""
import argparse, csv, os, random, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, 'results/trials.csv')


def done():
    if not os.path.exists(CSV):
        return set()
    with open(CSV) as f:
        return {tuple(r['run_id'].split('-')[:3]) for r in csv.DictReader(f) if r.get('run_id')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--classes', default='A,B,C')
    ap.add_argument('--actions', default='none,restart,restart_callers,scale_up,quarantine,b2_rule')
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    plan = [(c, x, r) for c in a.classes.split(',') for x in a.actions.split(',') for r in range(1, a.runs + 1)]
    random.Random(a.seed).shuffle(plan)
    finished = done()
    todo = [p for p in plan if (p[0], p[1], str(p[2])) not in finished]
    print(f'{len(plan)} cells planned, {len(plan) - len(todo)} already done, {len(todo)} to run', flush=True)
    for i, (c, x, r) in enumerate(todo, 1):
        print(f'[{time.strftime("%H:%M:%S")}] {i}/{len(todo)}  class={c} action={x} run={r}', flush=True)
        if not a.dry:
            subprocess.run([sys.executable, os.path.join(ROOT, 'experiments/run_trial.py'),
                            '--cls', c, '--action', x, '--run', str(r)], cwd=ROOT)
    print('MATRIX DONE', flush=True)


if __name__ == '__main__':
    main()
