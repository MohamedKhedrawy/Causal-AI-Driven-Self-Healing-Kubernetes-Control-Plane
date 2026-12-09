#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
localstack_guard
if [[ "${1:-}" != "--yes" ]]; then
  echo "This deletes the LocalStack EKS cluster, emulated VPC, IAM, ECR and S3 bucket."
  read -r -p "Type DESTROY to continue: " reply
  [[ "$reply" == "DESTROY" ]] || die "Cancelled"
fi
"$ROOT/scripts/access.sh" stop
log "Deleting provisioned LocalStack resources"
terraform -chdir="$ROOT/terraform" destroy -input=false -auto-approve \
  -var="region=$AWS_REGION" -var="cluster_name=$CLUSTER_NAME" \
  -var="project=$CLUSTER_NAME" -var="node_count=$NODE_COUNT"
rm -f "$KUBECONFIG"
log "Resources destroyed. Any intentionally exported results/ remain on your host."
