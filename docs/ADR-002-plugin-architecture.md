# ADR-002: Use explicit plugin contracts and a collector registry

**Status:** Accepted  
**Date:** 2026-07-26

## Context

Cloud inventory spans many services. A single provider implementation with service conditionals becomes difficult to test and unsafe to extend.

## Decision

Define stable contracts for `DiscoveryProvider`, `ResourceCollector`, `RelationshipResolver`, `ResourceEnricher`, and `Exporter`. Build a registry through the application composition root. Every AWS service/resource family is implemented as a small collector plugin. The engine executes an explicitly configured collector list in a deterministic order.

## Consequences

- Adding a collector does not require editing a central service switch.
- Unit tests can exercise each collector and the core pipeline independently.
- Plugin auto-discovery by filesystem scanning is not required; explicit registration is clearer for Lambda packaging and least surprise.
- Shared contracts must evolve carefully and use semantic versioning once external providers exist.
