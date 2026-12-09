SHELL := /bin/bash
.PHONY: start check up demo smoke minimal grafana tracing chaos export down fmt lint validate
start:
	lstk start
check:
	./scripts/preflight.sh
validate:
	./scripts/check.sh
up:
	./scripts/up.sh
demo:
	./scripts/demo.sh
smoke:
	./scripts/smoke.sh
minimal:
	./scripts/observability.sh --minimal
grafana:
	./scripts/observability.sh --grafana
tracing:
	./scripts/observability.sh --tracing
chaos:
	./scripts/chaos-install.sh --confirm-privileged
export:
	./scripts/export-results.sh
down:
	./scripts/down.sh
fmt:
	terraform -chdir=terraform fmt -recursive
lint:
	helm lint helm/benchmark --set image.repository=placeholder
	helm lint helm/observability-lite
	helm lint helm/research-components

.PHONY: boutique research experiment access
boutique:
	./scripts/boutique.sh
research:
	./scripts/build-research.sh
	./scripts/research.sh
experiment:
	./scripts/experiment.sh
access:
	./scripts/access.sh start
