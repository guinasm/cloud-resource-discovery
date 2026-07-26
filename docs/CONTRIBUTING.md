# Contributing to CRD

## Before coding

Read `ARCHITECTURE.md`, applicable ADRs, and coding standards. Propose an ADR before changing core contracts, deployment topology, persistence strategy, or public schemas.

## Contribution workflow

1. Define the scoped outcome and acceptance criteria.
2. Keep a change inside one architectural boundary whenever practical.
3. Add or update unit tests with the implementation.
4. Run formatting, linting, type checks, unit tests, and Terraform validation where relevant.
5. Update documentation, roadmap, or ADRs when behavior or decisions change.

## Adding an AWS collector

1. Implement `ResourceCollector` in `providers/aws/collectors`.
2. Isolate boto3 calls, pagination, and AWS response mapping in that collector.
3. Return normalized core models or provider observations as defined by the contract.
4. Register it at the AWS composition root.
5. Add mocked unit tests for empty results, pagination, normal results, and provider errors.
6. Add only required IAM actions and document them.

## Pull-request expectations

- No unrelated refactors.
- No provider SDK import in the core.
- No credentials, account identifiers, or sensitive resource data in code, fixtures, or logs.
- Explain operational impact, IAM changes, and rollback approach.
