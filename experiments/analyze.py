#!/usr/bin/env python3
"""Analyze a trial CSV and, when present, its archived diagnosis failures."""
import argparse
import csv
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'results'
PIVOTAL = ('none', 'b2_rule', 'restart_callers')


def read_trials(path):
    with path.open(newline='') as stream:
        rows = [row for row in csv.DictReader(stream) if row.get('run_id')]
    valid = [row for row in rows if 'aborted' not in row.get('notes', '').lower()]
    return valid, len(rows) - len(valid)


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def timings(rows, field):
    return [float(row[field]) for row in rows if row.get(field)]


def seconds(values):
    return f'{statistics.median(values):.1f}' if values else '—'


def diagnosis(rows):
    lines = [
        '| Class | Expected root | TP | FP | FN | Precision | Recall | F1 | TTDi median (s) | Confirmed / all |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    scores = []
    for cls, label in sorted({(row['cls'], row['expected_root']) for row in rows}):
        group = [row for row in rows if row['cls'] == cls]
        tp = sum(row['diagnosed_root'] == label for row in group)
        fn = len(group) - tp
        fp = sum(row['cls'] != cls and row['diagnosed_root'] == label for row in rows)
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / len(group)
        f1 = 2 * tp / (2 * tp + fp + fn)
        scores.append(f1)
        times = timings(group, 'inject_to_diagnosis_s')
        lines.append(f'| {cls} | {label} | {tp} | {fp} | {fn} | {precision:.3f} | '
                     f'{recall:.3f} | {f1:.3f} | {seconds(times)} | {len(times)}/{len(group)} |')
    if scores:
        lines.extend(['', f'Macro-F1 {statistics.mean(scores):.3f}. TTDi is conditional on a timed diagnosis.'])
    return lines


def reduction(a, b, statistic):
    point = 100 * (1 - statistic(b) / statistic(a))
    rng = random.Random(42)
    draws = sorted(
        100 * (1 - statistic(rng.choices(b, k=len(b))) / statistic(rng.choices(a, k=len(a))))
        for _ in range(10_000)
    )
    lo, hi = (draws[i - 1] for i in (250, 9750))
    return f'{point:.1f}% [{lo:.1f}%, {hi:.1f}%]'


def summarize(rows, aborted, archive):
    lines = [f'# Experiment summary ({len(rows)} scored trials, {aborted} aborted)', '',
             '## Root-cause diagnosis', '', *diagnosis(rows)]
    if archive:
        lines.extend(['', f'## Sensitivity including {len(archive)} archived trials', '',
                      *diagnosis(rows + archive)])
    lines.extend(['', '## Recovery by action', '',
                  'Recovery requires 30 s of sustained observer health. Windows start after diagnosis '
                  'at the action timestamp (300 s for active arms and 700 s for B1). '
                  'The intervention table conditions on trials that reached that stage. '
                  'The final B1 cohort has a 600 s configured fault duration.', '',
                  '| Class | Arm | Recovered / evaluated | 95% Wilson CI | Before 600 s | Median action to recovery (s) |',
                  '|---|---|---:|---|---:|---:|'])
    cells = defaultdict(list)
    for row in rows:
        if row.get('diagnosed_root') and row.get('recovered') in ('0', '1'):
            cells[row['cls'], row['action']].append(row)
    for (cls, action), group in sorted(cells.items()):
        recovered = [row for row in group if row['recovered'] == '1']
        before_expiry = sum(row['recovered_before_expiry'] == '1' for row in recovered)
        lo, hi = wilson(len(recovered), len(group))
        lines.append(f'| {cls} | {action} | {len(recovered)}/{len(group)} | [{lo:.3f}, {hi:.3f}] | '
                     f'{before_expiry} | {seconds(timings(recovered, "action_to_recovery_s"))} |')
    lines.extend(['', '## B3 vs B1 time to recovery from injection', '',
                  'Reduction is 100 × (1 − B3/B1). Brackets are 95% percentile intervals from '
                  '10,000 within-arm bootstrap resamples (seed 42). Comparisons require complete recovery '
                  'times in both arms. Intervals describe sampling variability within the retained lab cohort.', '',
                  '| Class | B1 / B3 n | B1/B3 mean (s) | Mean reduction [95% CI] | B1/B3 median (s) | Median reduction [95% CI] |',
                  '|---|---:|---:|---|---:|---|'])
    for cls in sorted({row['cls'] for row in rows}):
        arms = [[row for row in rows if row['cls'] == cls and row['action'] == action]
                for action in (PIVOTAL[0], PIVOTAL[-1])]
        a, b = [timings([row for row in arm if row.get('recovered') == '1'], 'inject_to_recovery_s')
                for arm in arms]
        if not a or not b or [len(a), len(b)] != [len(arm) for arm in arms]:
            lines.append(f'| {cls} | {len(a)}/{len(b)} observed | — | incomplete | — | incomplete |')
            continue
        lines.append(f'| {cls} | {len(a)} / {len(b)} | {statistics.mean(a):.1f} / {statistics.mean(b):.1f} | '
                     f'{reduction(a, b, statistics.mean)} | {seconds(a)} / {seconds(b)} | '
                     f'{reduction(a, b, statistics.median)} |')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='?', type=Path, default=RESULTS / 'trials.csv')
    parser.add_argument('--archive', type=Path, help='Additional diagnosis attempts for sensitivity analysis')
    parser.add_argument('--output', type=Path, default=RESULTS / 'summary.md')
    args = parser.parse_args()
    rows, aborted = read_trials(args.csv)
    archive_path = args.archive
    if archive_path is None and args.csv.resolve() == RESULTS / 'trials.csv':
        archive_path = RESULTS / 'trials-A-diagnosis-failures.csv'
    archive = read_trials(archive_path)[0] if archive_path and archive_path.is_file() else []
    summary = summarize(rows, aborted, archive)
    args.output.write_text(summary, encoding='utf-8')
    print(summary, end='')


if __name__ == '__main__':
    main()
