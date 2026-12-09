#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
need lstk; need kubectl; need aws
localstack_guard
mkdir -p "$ROOT/.kube"
chmod 700 "$ROOT/.kube"
if [[ -s "$ROOT/.kube/local-provider.yaml" ]]; then
  python3 - "$ROOT/.kube/local-provider.yaml" "$KUBECONFIG" "$KUBE_CONTEXT" <<'LOCALCONFIG'
import os,sys,yaml
source,destination,context=sys.argv[1:]
with open(source) as stream: config=yaml.safe_load(stream)
config['contexts'][0]['name']=context
config['current-context']=context
with open(destination,'w') as stream: yaml.safe_dump(config,stream)
os.chmod(destination,0o600)
LOCALCONFIG
  cluster_guard
  log "Saved X509 kubeconfig points at $KUBE_CONTEXT"
  exit 0
fi
log "Generating isolated kubeconfig at $KUBECONFIG"
lstk aws eks update-kubeconfig \
  --name "$CLUSTER_NAME" \
  --region "$AWS_REGION" \
  --kubeconfig "$KUBECONFIG" \
  --alias "$KUBE_CONTEXT"
# Pin fake credentials in the exec plugin, including when run by a user service.
python3 - "$KUBECONFIG" <<'PYCONFIG'
import os, sys, yaml
path=sys.argv[1]
with open(path) as f: config=yaml.safe_load(f)
for user in config.get('users',[]):
    execute=user.get('user',{}).get('exec')
    if execute:
        execute['command']=os.path.join(os.path.dirname(os.path.dirname(path)),'scripts','aws-local.sh')
        execute['env']=[{'name':k,'value':v} for k,v in {
            'AWS_ACCESS_KEY_ID':'test','AWS_SECRET_ACCESS_KEY':'test',
            'AWS_ENDPOINT_URL':'http://127.0.0.1:4566',
            'AWS_EC2_METADATA_DISABLED':'true'}.items()]
with open(path,'w') as f: yaml.safe_dump(config,f,sort_keys=False)
os.chmod(path,0o600)
PYCONFIG
chmod 600 "$KUBECONFIG"
kubectl --kubeconfig "$KUBECONFIG" config use-context "$KUBE_CONTEXT" >/dev/null
cluster_guard
log "Kubeconfig points at $KUBE_CONTEXT"
