# CRD Architecture

## Product purpose

Cloud Resource Discovery (CRD) discovers resources across cloud accounts, normalizes them into one portable schema, enriches that inventory, and makes the result available to an API or export target. It starts as AWS-first but is not AWS-shaped at its core.

## Architectural principles

- Cloud-agnostic core; cloud SDKs remain in provider packages.
- Interfaces first; implementations depend on contracts, not concrete providers.
- Plugin-oriented collectors, enrichers, resolvers, and exporters.
- Composition and dependency injection over inheritance-heavy designs.
- One public resource schema; provider-specific details live in `metadata`.
- Least privilege, observable execution, deterministic runs, and explicit provenance.
- Prefer a small deployable baseline; introduce DynamoDB, SQS, or containers only for a demonstrated need.

## Logical architecture

```text
Runtime Host (Lambda / future hosts)
  -> Application service / Discovery Engine
     -> Provider adapter
        -> Collector registry -> collectors
     -> Normalizer
     -> Relationship resolvers
     -> Enrichers
     -> Exporter / persistence adapter
  -> API adapter (future)
```

### Core

Owns the pipeline, contracts, domain models, registry abstractions, validation, and application services. It has no boto3, Terraform, Lambda, or provider imports.

### Provider

Owns cloud authentication/session creation, pagination, SDK calls, cloud-native identifiers, collector implementations, and provider-specific normalization. AWS is implemented with boto3. Each collector owns one focused service/resource family.

### Runtime host

Receives the platform event, builds the composition root, invokes an application service, and serializes the result. It contains no discovery business logic. The first host is AWS Lambda; future hosts may be Azure Functions, Cloud Run, Docker, or Kubernetes.

### Deployment

Terraform deployment modules are provider-specific because equivalent cloud services are not interchangeable. The shared application artifact and configuration contract are portable; infrastructure is not artificially generalized.

## Pipeline

1. A request or scheduled event starts a discovery run.
2. The engine selects a provider and a configured, deterministic collector set.
3. Collectors return provider-native observations.
4. Normalization converts observations into the unified `Resource` model.
5. Relationship resolvers add graph edges where supported.
6. Enrichers add optional data, such as cost in a later phase.
7. An exporter returns the response and/or writes a snapshot.

Failures must be isolated per collector where safe, recorded in the run outcome, and never silently discarded.

## Unified resource model

```json
{
  "provider": "aws",
  "service": "ec2",
  "resource_type": "instance",
  "resource_id": "i-0123456789abcdef0",
  "name": "api-prod",
  "native_id": "arn:aws:ec2:sa-east-1:123456789012:instance/i-0123456789abcdef0",
  "region": "sa-east-1",
  "account": "123456789012",
  "tags": {},
  "metadata": {},
  "relationships": [],
  "cost": null,
  "provenance": {}
}
```

`metadata` contains service details; `relationships` contain typed edges; `cost` is optional and must include currency, period, source, and confidence once implemented. `provenance` records collection time, collector version, and source where useful.

## AWS baseline

AWS uses Lambda for runtime, API Gateway as the future HTTP edge, EventBridge for scheduled runs, CloudWatch and Powertools for observability, S3 for snapshots, and Parameter Store for non-secret configuration. IAM follows least privilege. Secrets Manager is used only when actual external secrets are needed.

Support two modes: on-demand discovery for bounded scopes and scheduled snapshot discovery for large inventories. API calls should read completed data rather than wait for a long full-account scan.
