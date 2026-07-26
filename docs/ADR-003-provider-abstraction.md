# ADR-003: Keep the core portable; keep provider and infrastructure adapters specific

**Status:** Accepted  
**Date:** 2026-07-26

## Context

AWS Lambda, Azure Functions, Cloud Run, and OCI Functions have similar purposes but materially different security, lifecycle, networking, and deployment semantics. Attempting to hide these differences in generic Terraform creates a fragile abstraction.

## Decision

The core never imports a cloud SDK or runtime-host SDK. A provider adapter implements collection and cloud-specific enrichment. A thin runtime-host adapter starts the core. Terraform is organized per cloud: `deployment/aws`, later `deployment/azure`, `deployment/gcp`, and `deployment/oci`.

## Consequences

- Most application behavior is portable.
- Each cloud retains idiomatic deployment and security controls.
- Cross-cloud parity is expressed through core contracts and acceptance tests, not identical infrastructure resources.
- A Docker host remains possible for local use or Kubernetes without changing discovery logic.
