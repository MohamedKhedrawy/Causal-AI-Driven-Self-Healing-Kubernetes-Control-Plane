#!/usr/bin/env bash
# Used by the isolated kubeconfig, including outside the interactive shell.
set -euo pipefail
exec env -u AWS_PROFILE -u AWS_DEFAULT_PROFILE -u AWS_SESSION_TOKEN -u AWS_SECURITY_TOKEN \
 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_ENDPOINT_URL=http://127.0.0.1:4566 \
 AWS_EC2_METADATA_DISABLED=true aws "$@"
