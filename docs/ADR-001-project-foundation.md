# ADR-001: Establish an AWS-first, Python-based project foundation

**Status:** Accepted  
**Date:** 2026-07-26

## Context

CRD must begin delivering value on AWS while retaining a credible path to additional cloud providers. It is distributed as a package containing runtime code and deployment infrastructure.

## Decision

Use Python 3.13 with Pydantic v2, boto3, AWS Lambda Powertools, pytest, and Terraform. Start in a monorepo with separable packages/modules:

```text
src/crd/core/
src/crd/providers/aws/
src/crd/runtime_hosts/aws_lambda/
deployment/aws/
tests/
docs/
```

Use Lambda, EventBridge, CloudWatch, S3, Parameter Store, and a future API Gateway adapter as the AWS baseline. DynamoDB and SQS are deferred until volume, history/query, or asynchronous fan-out requirements justify them.

## Consequences

- Python gives strong SDK support across AWS, Azure, GCP, and OCI.
- Terraform modules can remain cloud-specific without changing the runtime core.
- The initial footprint and operational cost remain small.
- The project must retain clear package boundaries so the monorepo does not become a monolith.
