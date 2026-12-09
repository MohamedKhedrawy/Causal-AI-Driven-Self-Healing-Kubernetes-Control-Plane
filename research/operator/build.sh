#!/bin/bash
# Kubebuilder flow without make: tools -> generate (deepcopy + CRD) -> build.
set -euo pipefail
cd "$(dirname "$0")"
go run sigs.k8s.io/controller-tools/cmd/controller-gen@v0.17.3 \
  object crd paths=./api/... output:crd:dir=config/crd
go vet ./...
go build -buildvcs=false -o bin/operator ./cmd
echo "BUILD OK"
