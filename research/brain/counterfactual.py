"""Rank candidate actions by empirical P(recovery | do(action), fault kind).
Order: Wilson lower bound (penalises small n), then point estimate, then faster median recovery."""
import json
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'counterfactual_table.json')
REFERENCE = {'none', 'b2_rule'}      # baselines B1/B2: measured, never offered as Brain actions


def load():
    try:
        with open(_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def rank(kind):
    """Return a ranked list of actions for a fault kind, or None when no table exists."""
    table = load().get('kinds', {}).get(kind)
    if not table:
        return None
    cands = [(a, v) for a, v in table.items() if a not in REFERENCE]
    cands.sort(key=lambda av: (-av[1]['lo'], -av[1]['p'],
                               av[1]['median_s'] if av[1]['median_s'] is not None else 1e9))
    return [dict(action=a, p_recovery=v['p'], ci95=[v['lo'], v['hi']], n=v['n'],
                 median_action_to_recovery_s=v['median_s']) for a, v in cands]
