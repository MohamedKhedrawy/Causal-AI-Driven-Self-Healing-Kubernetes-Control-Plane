#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/_common.sh"
# Only use when LocalStack's ephemeral cloud has been RESET and Terraform
# has stale references. This does NOT delete orphan Docker containers.
[[ "${1:-}" == "--lost-emulator-state" ]] || die "Run only with --lost-emulator-state after LocalStack has lost all resources"
localstack_guard
[[ "$(lstk aws eks list-clusters --query 'clusters' --output text)" == "" ]] || die "EKS clusters still exist in emulator; do not throw away Terraform state"
remaining="$(lstk aws ec2 describe-vpcs --filters "Name=tag:Project,Values=$CLUSTER_NAME" --query 'Vpcs[].VpcId' --output text)"
[[ -z "$remaining" ]] || die "Project VPCs still exist; do not discard state: $remaining"
read -r -p "Type RESET-LOCAL-STATE to discard saved Terraform state: " answer
[[ "$answer" == "RESET-LOCAL-STATE" ]] || die "Cancelled"
rm -f "$ROOT/terraform/terraform.tfstate" "$ROOT/terraform/terraform.tfstate.backup" "$KUBECONFIG"
log "State discarded; verify no orphaned resources, then run ./scripts/up.sh"
