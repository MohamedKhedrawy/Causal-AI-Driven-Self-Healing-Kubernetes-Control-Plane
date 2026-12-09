#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_common.sh"
cluster_guard
localstack_guard
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
dir="$ROOT/results/$stamp"
mkdir -p "$dir"
kubectl get nodes -o json > "$dir/nodes.json"
kubectl get pods -A -o json > "$dir/pods.json"
kubectl get events -A -o json > "$dir/events.json"
kubectl top pods -A > "$dir/pod-resources.txt" 2>&1 || true
helm list -A -o json > "$dir/helm-releases.json"
terraform -chdir="$ROOT/terraform" output -json > "$dir/infrastructure.json"
for component in causal-brain causal-actor; do
 kubectl -n causal-system logs "deployment/$component" --tail=300 > "$dir/$component.log" 2>&1 || true
done
docker stats --no-stream > "$dir/docker-stats.txt"
free -h > "$dir/host-memory.txt"
df -h > "$dir/host-disks.txt"
python3 - "$dir" <<'PY'
import json,sys,time,urllib.request,urllib.parse
from pathlib import Path
folder=Path(sys.argv[1])
end=time.time()
queries={
 'probe_health':'causal_probe_success',
 'benchmark_errors':'sum by(service,code) (rate(demo_requests_total[1m]))',
 'container_cpu':'sum by(namespace,pod) (rate(container_cpu_usage_seconds_total{namespace=~"demo|causal-system|observability",container!=""}[1m]))',
 'container_memory':'sum by(namespace,pod) (container_memory_working_set_bytes{namespace=~"demo|causal-system|observability",container!=""})',
 'span_requests':'sum by(service_name) (rate(traces_spanmetrics_calls_total[1m]))',
 'actor_actions':'causal_actor_decisions_total',
}
urls={'brain-status':'http://127.0.0.1:8000/status','brain-graph':'http://127.0.0.1:8000/graph',
      'actor-status':'http://127.0.0.1:8081/status','prometheus-targets':'http://127.0.0.1:9090/api/v1/targets',
      'tempo-traces':'http://127.0.0.1:3200/api/search?limit=20'}
for name,query in queries.items():
 urls['prometheus-'+name]='http://127.0.0.1:9090/api/v1/query_range?'+urllib.parse.urlencode({'query':query,'start':end-900,'end':end,'step':5})
for name,url in urls.items():
 try:
  with urllib.request.urlopen(url,timeout=10) as response: data=json.load(response)
  (folder/(name+'.json')).write_text(json.dumps(data,indent=2))
 except Exception as exc:
  (folder/(name+'.error.txt')).write_text(str(exc))
PY
log "Host-side evidence saved at $dir"
bucket="$(terraform -chdir="$ROOT/terraform" output -raw results_bucket)"
lstk aws s3 cp "$dir" "s3://$bucket/$stamp/" --recursive
# Include exact raw experiment records in both authoritative local storage and S3.
for experiment in "$ROOT"/results/experiment-*; do
 [[ -d "$experiment" ]] || continue
 lstk aws s3 cp "$experiment" "s3://$bucket/$(basename "$experiment")/" --recursive
done
