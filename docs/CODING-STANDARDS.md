# CRD Coding Standards

## Python

- Target Python 3.13 and use full type hints for public functions and contracts.
- Prefer small modules and cohesive classes. Use composition and constructor injection.
- Use Pydantic v2 for validated public/domain models and serialization boundaries.
- Keep business rules in core services; keep SDK calls in provider adapters.
- Use explicit domain errors and preserve the causal exception for observability.
- Avoid mutable default arguments and untyped `dict`/`Any` unless unavoidable at an SDK boundary.

## Models and compatibility

- Keep the unified `Resource` schema backward compatible; add optional fields rather than changing semantics.
- Put provider-specific attributes in `metadata` with documented keys.
- Use stable lower-case provider and service identifiers.
- Represent money only with currency and period; do not imply per-resource accuracy without a confidence value.

## Observability and security

- Use structured logs through Lambda Powertools. Log run IDs, collector name, provider, account scope (when safe), region, counts, and outcomes.
- Never log credentials, secrets, raw authorization headers, or full sensitive payloads.
- Emit metrics for collector duration, discovered count, error count, and partial failures.
- Request the minimum IAM permissions required by each enabled collector.

## Tests

- Use pytest fixtures and mocked SDK clients; unit tests must not require a cloud account.
- Test pagination, empty inventory, malformed/partial provider responses, throttling/error paths, and normalization.
- Contract-test all provider outputs against the unified resource model.
- Integration tests are opt-in and must target a controlled non-production account.

## Infrastructure

- Terraform must use formatted, validated modules with explicit inputs and outputs.
- Default to encryption, log retention, least privilege, and tags.
- Do not put secrets in Terraform variables, state, source code, or CI logs.
- Keep provider deployment modules idiomatic; do not force resource-level multi-cloud abstractions.

## Naming

- Python: `snake_case` modules/functions, `PascalCase` classes, `UPPER_SNAKE_CASE` constants.
- Tests: state expected behavior in the name, for example `test_ec2_collector_returns_normalized_instances`.
- Terraform: use `crd` prefix and clear component names.
