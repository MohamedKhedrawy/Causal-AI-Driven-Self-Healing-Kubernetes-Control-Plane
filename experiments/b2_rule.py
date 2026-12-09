"""Baseline B2: rule-based AIOps with static thresholds and no causal localisation.

It reads the same detector evidence as B3 (so detection time is identical), but chooses the
remediation target the way a typical alert rule set would:
  1. a pod whose CPU-throttle or memory-limit alert fired            -> restart that service
  2. otherwise, a symptom on a frontend call (p99 or error ratio)    -> restart the frontend
No call graph, no PC, no root-cause isolation. Returns (target_service, rule_name) or (None, None).
"""
RESOURCE = ('cpu_throttle_ratio', 'memory_limit_ratio')
EDGE = ('edge_p99_seconds', 'edge_error_ratio')


def choose_target(evidence):
    resource = [e for e in evidence if e.get('signal') in RESOURCE and e.get('service')]
    if resource:
        worst = max(resource, key=lambda e: e['value'] / max(e.get('threshold') or 1e-9, 1e-9))
        return worst['service'], 'resource_threshold'
    if any(e.get('signal') in EDGE and (e.get('edge') or [None])[0] == 'frontend' for e in evidence):
        return 'frontend', 'frontend_symptom'
    return None, None
