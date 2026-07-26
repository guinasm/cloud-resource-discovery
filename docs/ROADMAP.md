# CRD Roadmap

## Phase 0 — Foundation

- Create package boundaries, contracts, models, pipeline, registry, Lambda host skeleton, Terraform baseline, tests, CI, and documentation.
- Define configuration and error/result schemas.

## Phase 1 — AWS discovery MVP

- Implement bounded collectors for EC2, S3, Lambda, RDS, DynamoDB, SQS, SNS, IAM, VPC, and Elastic Load Balancing.
- Normalize resources and tags; capture account and region.
- Produce an S3 snapshot and a structured run result.
- Implement least-privilege IAM per collector set.

## Phase 2 — Operational hardening

- Add scheduled discovery, retries/backoff, pagination safeguards, partial-failure reporting, dashboards/alarms, tracing, and retention controls.
- Add on-demand scoped runs and API adapter foundation.
- Evaluate DynamoDB only if snapshot querying requires it; evaluate SQS only if workload fan-out requires it.

## Phase 3 — Relationships and history

- Add VPC/subnet/security-group/role/storage/load-balancer relationships.
- Add snapshot comparison, historical inventory, and graph-oriented exports.

## Phase 4 — Enrichment

- Add cost enrichment with source and confidence fields; document services where per-resource allocation is not possible.
- Add utilization, compliance, and optimization enrichers as optional plugins.

## Phase 5 — Multi-cloud

- Add Azure provider and deployment package.
- Add GCP provider and deployment package.
- Add OCI provider and deployment package.
- Maintain contract tests that verify each provider produces valid unified resources.
