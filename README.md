# Cloud Resource Discovery (CRD)

CRD is a serverless, plugin-oriented framework that discovers cloud resources and exposes a normalized, provider-independent inventory. It is not a one-off inventory script: it is an extensible multi-cloud framework for asset discovery, metadata enrichment, resource relationships, and future cost, governance, compliance, and optimization capabilities.

The first implementation targets **AWS only**. The core is cloud-agnostic by design so Azure, Google Cloud, and Oracle Cloud can be added later as provider plugins without changing the core's contracts or data model.

**Phase 1 is complete**: ten AWS collectors (EC2, VPC/subnet/security group, S3, IAM, Lambda, RDS, ELB, DynamoDB, SQS, SNS), cost enrichment via Cost Explorer and the Price List API, and an optional TransformIQ Cloud Collector export ([`ADR-004`](docs/ADR-004-transformiq-http-exporter.md)). To deploy this into an AWS account, see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). See [`TODO.md`](TODO.md) for known limitations and what's next (Phase 2/3: relationship resolvers, operational hardening, an API adapter).

## Architecture at a glance

```text
Runtime Host -> Discovery Engine -> Provider -> registered Collectors -> Normalize -> resolve Relationships -> Enrich -> Export
```

- **Core** (`src/crd/core`) is completely cloud-agnostic: contracts, domain models, the registry, and the pipeline. It never imports `boto3` or any cloud SDK.
- **Provider** (`src/crd/providers/aws`) implements the contracts for AWS using `boto3`. Every AWS service is an independent collector plugin, registered explicitly at bootstrap — no central switch statement.
- **Integrations** (`src/crd/integrations`) hold outbound plugins that are neither a provider nor part of core, such as the optional TransformIQ HTTP exporter.
- **Runtime host** (`src/crd/runtime_hosts/aws_lambda`) is a thin adapter that starts the core application in AWS Lambda. It contains no discovery business logic.
- **Deployment** (`deployment/aws`) is Terraform, organized per cloud.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and the ADRs below for the full rationale.

## Repository layout

```text
src/crd/core/                 cloud-agnostic contracts, models, pipeline, registry
src/crd/providers/aws/        AWS provider (boto3): collectors, cost enricher, secrets
src/crd/integrations/         outbound plugins (e.g. TransformIQ HTTP exporter)
src/crd/runtime_hosts/aws_lambda/   Lambda entrypoint
deployment/aws/                Terraform for the AWS baseline + Lambda build script
tests/                         pytest suite (no cloud account required)
docs/                          architecture, ADRs, roadmap, contributing, standards, deployment guide
```

## Getting started

Requires Python 3.13.

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
ruff format --check src tests
mypy src
```

Terraform (validates without an AWS account; does not plan or apply):

```bash
terraform -chdir=deployment/aws init -backend=false
terraform -chdir=deployment/aws validate
```

To deploy CRD into an AWS account, see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for the full step-by-step guide.

## Document index

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — target architecture and operational model.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — step-by-step AWS deployment guide.
- [`docs/ADR-001-project-foundation.md`](docs/ADR-001-project-foundation.md) — project structure and baseline stack.
- [`docs/ADR-002-plugin-architecture.md`](docs/ADR-002-plugin-architecture.md) — collectors and extension mechanisms.
- [`docs/ADR-003-provider-abstraction.md`](docs/ADR-003-provider-abstraction.md) — provider and deployment boundaries.
- [`docs/ADR-004-transformiq-http-exporter.md`](docs/ADR-004-transformiq-http-exporter.md) — optional TransformIQ Cloud Collector export.
- [`docs/ADR-005-control-plane-for-transformiq.md`](docs/ADR-005-control-plane-for-transformiq.md) — optional control-plane API (trigger a run, manage the schedule).
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — phased delivery plan.
- [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md) — contribution workflow, including how to add an AWS collector.
- [`docs/CODING-STANDARDS.md`](docs/CODING-STANDARDS.md) — implementation rules.
- [`TODO.md`](TODO.md) — known limitations and what's next.

## Read before making structural changes

Read `docs/ARCHITECTURE.md` and the applicable ADRs before changing core contracts, deployment topology, persistence strategy, or public schemas. Propose a new ADR for material architectural decisions, per [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md).
