#!/usr/bin/env python3
"""Helm post-renderer: use the shared local OTel collector, never Google APIs."""
import sys
import copy
import yaml
for obj in yaml.safe_load_all(sys.stdin):
    if not obj:
        continue
    if obj.get('kind') == 'Deployment':
        if obj['metadata']['name'] == 'redis-cart':
            obj['spec']['strategy'] = {'type':'Recreate'}
            for volume in obj['spec']['template']['spec'].get('volumes', []):
                if volume['name'] == 'redis-data':
                    volume.pop('emptyDir', None)
                    volume['persistentVolumeClaim'] = {'claimName':'redis-cart-data'}
            obj['spec']['template']['spec']['containers'][0]['args'] = ['--appendonly','yes','--appendfsync','everysec']
        for c in obj['spec']['template']['spec']['containers']:
            if 'readinessProbe' in c:
                startup = copy.deepcopy(c['readinessProbe'])
                startup.pop('initialDelaySeconds', None)
                startup.update(failureThreshold=40, periodSeconds=5, timeoutSeconds=3)
                c['startupProbe'] = startup
            if 'livenessProbe' in c:
                c['livenessProbe'].update(timeoutSeconds=3, failureThreshold=5)
            env = c.setdefault('env', [])
            values = {'COLLECTOR_SERVICE_ADDR': 'otel-collector.observability.svc.cluster.local:4317',
                      'OTEL_SERVICE_NAME': obj['metadata']['name'],
                      'OTEL_EXPORTER_OTLP_ENDPOINT': 'http://otel-collector.observability.svc.cluster.local:4317'}
            for key, val in values.items():
                env[:] = [e for e in env if e['name'] != key]
                env.append({'name': key, 'value': val})
    print('---')
    print(yaml.safe_dump(obj, sort_keys=False))
