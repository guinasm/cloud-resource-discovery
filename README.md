# Cloud Resource Discovery (CRD)

CRD is a serverless, plugin-oriented framework that discovers cloud resources and exposes a normalized, provider-independent inventory. It is not a one-off inventory script: it is an extensible multi-cloud framework for asset discovery, metadata enrichment, resource relationships, and future cost, governance, compliance, and optimization capabilities.

CRD now discovers both **AWS and Azure**. The cloud-agnostic core proved itself in ADR-006: a second provider was added with zero changes to `Resource`, `CollectionContext`, or any core contract - Google Cloud and Oracle Cloud can follow the same pattern.

**AWS Phase 1 is complete**: ten collectors (EC2, VPC/subnet/security group, S3, IAM, Lambda, RDS, ELB, DynamoDB, SQS, SNS), cost enrichment via Cost Explorer and the Price List API, an optional TransformIQ Cloud Collector export ([`ADR-004`](docs/ADR-004-transformiq-http-exporter.md)), and an optional control-plane API to trigger runs and manage the schedule remotely ([`ADR-005`](docs/ADR-005-control-plane-for-transformiq.md)). Deploy guide: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

**Azure is complete** ([`ADR-006`](docs/ADR-006-azure-provider.md)): the same ten services' Azure equivalents (Virtual Machines, VNet/subnet/NSG, Storage Accounts, RBAC, Function Apps, SQL Database, Load Balancer, Cosmos DB, Service Bus), cost enrichment via Cost Management and the Retail Prices API, running on a new Azure Functions runtime host authenticated by Managed Identity - no long-lived credential stored anywhere.

See [`TODO.md`](TODO.md) for known limitations (per-provider) and what's next (Phase 2/3: relationship resolvers, operational hardening; cross-provider contract tests).

## Architecture at a glance

```text
Runtime Host -> Discovery Engine -> Provider -> registered Collectors -> Normalize -> resolve Relationships -> Enrich -> Export
```

- **Core** (`src/crd/core`) is completely cloud-agnostic: contracts, domain models, the registry, and the pipeline. It never imports `boto3`, `azure-*`, or any cloud SDK.
- **Providers** (`src/crd/providers/aws`, `src/crd/providers/azure`) implement the contracts per cloud using that cloud's own SDK. Every service is an independent collector plugin, registered explicitly at bootstrap — no central switch statement.
- **Integrations** (`src/crd/integrations`) hold outbound plugins that are neither a provider nor part of core, such as the optional TransformIQ HTTP exporter.
- **Runtime hosts** (`src/crd/runtime_hosts/aws_lambda`, `src/crd/runtime_hosts/aws_api`, `src/crd/runtime_hosts/azure_functions`) are thin adapters that start the core application on their platform. None contain discovery business logic.
- **Deployment** (`deployment/aws`, `deployment/azure`) is Terraform, organized per cloud.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and the ADRs below for the full rationale.

## Repository layout

```text
src/crd/core/                       cloud-agnostic contracts, models, pipeline, registry
src/crd/providers/aws/              AWS provider (boto3): collectors, cost enricher, secrets, control-plane ops
src/crd/providers/azure/            Azure provider (azure-mgmt-*): collectors, cost enricher
src/crd/integrations/               outbound plugins (e.g. TransformIQ HTTP exporter)
src/crd/runtime_hosts/aws_lambda/   Lambda entrypoint (scheduled + on-demand discovery)
src/crd/runtime_hosts/aws_api/      API Gateway entrypoint (control plane: trigger a run, manage the schedule)
src/crd/runtime_hosts/azure_functions/  Azure Functions entrypoint (timer + HTTP trigger)
deployment/aws/                     Terraform for the AWS baseline + Lambda build script
deployment/azure/                   Terraform for the Azure baseline + Functions build script
tests/                              pytest suite (no cloud account required)
docs/                               architecture, ADRs, roadmap, contributing, standards, deployment guide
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

`dev` installs both the `aws` and `azure` extras; a deployment package for one cloud vendors only that cloud's dependencies (see each `build.sh`), not both.

Terraform (validates without cloud credentials; does not plan or apply):

```bash
terraform -chdir=deployment/aws init -backend=false && terraform -chdir=deployment/aws validate
terraform -chdir=deployment/azure init -backend=false && terraform -chdir=deployment/azure validate
```

To deploy CRD into an AWS account, see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for the full step-by-step guide. There is no equivalent Azure walkthrough yet - `deployment/azure`'s Terraform and `docs/ADR-006-azure-provider.md` are the current reference.

## Document index

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — target architecture and operational model.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — step-by-step AWS deployment guide.
- [`docs/ADR-001-project-foundation.md`](docs/ADR-001-project-foundation.md) — project structure and baseline stack.
- [`docs/ADR-002-plugin-architecture.md`](docs/ADR-002-plugin-architecture.md) — collectors and extension mechanisms.
- [`docs/ADR-003-provider-abstraction.md`](docs/ADR-003-provider-abstraction.md) — provider and deployment boundaries.
- [`docs/ADR-004-transformiq-http-exporter.md`](docs/ADR-004-transformiq-http-exporter.md) — optional TransformIQ Cloud Collector export.
- [`docs/ADR-005-control-plane-for-transformiq.md`](docs/ADR-005-control-plane-for-transformiq.md) — optional control-plane API (trigger a run, manage the schedule).
- [`docs/ADR-006-azure-provider.md`](docs/ADR-006-azure-provider.md) — Azure provider, Azure Functions runtime host, and the AWS-to-Azure service mapping.
- [`docs/CI-CD-SETUP.md`](docs/CI-CD-SETUP.md) — OIDC setup for the `terraform plan` CI workflow (read-only credentials, no secrets stored).
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — phased delivery plan.
- [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md) — contribution workflow, including how to add a collector.
- [`docs/CODING-STANDARDS.md`](docs/CODING-STANDARDS.md) — implementation rules.
- [`TODO.md`](TODO.md) — known limitations and what's next.

## Read before making structural changes

Read `docs/ARCHITECTURE.md` and the applicable ADRs before changing core contracts, deployment topology, persistence strategy, or public schemas. Propose a new ADR for material architectural decisions, per [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md).
