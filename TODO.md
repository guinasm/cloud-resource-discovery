# TODO

## Foundation follow-ups (open decisions, not silently resolved)

- **Lambda dependency packaging.** `pydantic` and `aws-lambda-powertools` are not in the base Lambda runtime. `deployment/aws/lambda.tf` zips `src/` only and exposes `var.lambda_layers` for a dependency layer. Decide between: the public AWS Lambda Powertools layer (bundles Powertools + pydantic, ARN varies by region/architecture), a custom-built layer, or a container image runtime. Verify against a real deployment before relying on it.
- **Terraform remote state.** `deployment/aws` currently has no backend configuration; state is local. Add an `S3` + `DynamoDB` (or `S3` native locking) backend before any shared/team usage.
- **API adapter boundary.** The prompt defers public API endpoints. `runtime_hosts/aws_lambda/handler.py` already distinguishes scheduled vs. on-demand event shapes; a future API Gateway integration should reuse `DiscoveryApplicationService` without changing core.
- **S3 snapshot exporter.** `InMemoryExporter` is the only exporter today. An AWS `S3Exporter` (writing `RunResult` snapshots) belongs in `providers/aws/` once Phase 1 collectors produce something worth snapshotting.
- **DynamoDB / SQS.** Still deferred per ADR-001. Revisit only if snapshot querying or async fan-out become real requirements (Phase 2).
- **Scheduled discovery is still disabled by default** (`var.schedule_enabled = false` in `deployment/aws/eventbridge.tf`) even though collectors now exist. Flip it once a real deployment has been validated end-to-end.

## Cost model (implemented ahead of Phase 4, by explicit request)

ROADMAP originally deferred cost to Phase 4. `providers/aws/enrichers/cost.py` (`CostEnricher`) now populates `Resource.cost` for EC2 instances, combining two sources as requested:

- **AWS Cost Explorer** (`ce:GetCostAndUsageWithResources`) for the resource's actual spend over the last day — used first when it has data. `source="aws-cost-explorer"`, `confidence="high"`.
- **AWS Price List API** (on-demand) or **EC2 spot price history** (spot) as a rate-based estimate, used only when Cost Explorer has no data for that resource. `source="aws-pricing-api"` / `"aws-ec2-spot-price-history"`, `confidence="medium"`.

`Cost.metadata["pricing_model"]` always records which purchase model (on-demand/spot) the estimate or actual figure corresponds to - this is "the cost model chosen" alongside the amount itself.

Known limitations, not silently papered over:

- **Cost Explorer requires manual opt-in.** `ce:GetCostAndUsageWithResources` only returns data if the account has "resource-level data" enabled in Billing preferences - Terraform cannot toggle this. Without it, every EC2 instance falls back to the Price List/spot estimate.
- **14-day lookback ceiling.** Cost Explorer resource-level data is only available for roughly the last two weeks; `_LOOKBACK_DAYS = 1` in `cost.py` stays well within that window.
- **On-demand price assumes Linux + Shared tenancy + no bundled license.** `_on_demand_price` in `cost.py` hardcodes these Pricing API filters. A Windows or dedicated-tenancy instance will get an incorrect (or missing) on-demand estimate. Reading the actual OS/tenancy off the instance and threading it through the filter is a follow-up.
- **Region coverage is partial.** `enrichers/_regions.py` maps common commercial regions to their Pricing API `location` name; an unmapped region skips the on-demand estimate (not an error).
- **VPC, subnets, and security groups have no AWS charge** - `CostEnricher` intentionally leaves them untouched (no API calls made at all for non-EC2-instance resources).
- **S3 buckets are not cost-enriched.** S3 is billed by usage (GB stored, requests), not a fixed per-bucket rate, and Cost Explorer's resource-level dimension doesn't resolve to bucket ARNs the way it does for EC2. A meaningful per-bucket estimate would need CloudWatch storage metrics (`BucketSizeBytes`) multiplied by the relevant storage-class price - flagged here, not built, since it needs its own confirmation of approach.

## Phase 1 — AWS collectors

Matches `docs/ROADMAP.md` Phase 1.

### Implemented

- **EC2 instances** (`aws.ec2.instance`, `providers/aws/collectors/ec2.py`) — highest inventory value, anchors later VPC/security-group relationships.
- **VPC, subnets, security groups** (`aws.ec2.vpc` / `aws.ec2.subnet` / `aws.ec2.security_group`, `providers/aws/collectors/network.py`) — three focused collectors sharing one module (one boto3 client, three independent plugins), needed early because EC2/RDS/ELB relationship resolvers in Phase 3 depend on them.
- **S3 buckets** (`aws.s3.bucket`, `providers/aws/collectors/s3.py`) — account-global, cheap to enumerate, high visibility for governance use cases.

Each is registered in `providers/aws/bootstrap.py` and covered by mocked unit tests (empty/pagination/normalization/error-propagation) in `tests/providers/aws/collectors/`. IAM read actions for each are documented inline in `deployment/aws/iam.tf` (`aws_iam_role_policy.discovery_read`).

### Remaining, in recommended order

1. **IAM (roles, users, policies summary)** — needed for relationship edges (who can access what) and is commonly first for security-review use cases.
2. **Lambda (functions)** — same account CRD runs in; validates the collector pattern end-to-end on infrastructure already present (CRD's own function).
3. **RDS (instances/clusters)** — high-value stateful resource, natural relationship target for VPC/security-group edges.
4. **Elastic Load Balancing (ALB/NLB/CLB)** — completes the compute-network relationship graph with EC2/VPC.
5. **DynamoDB (tables)** — account-global, cheap enumeration, rounds out core data-store visibility.
6. **SQS (queues)** — lower discovery priority than the above; add once a relationship/enrichment use case needs it.
7. **SNS (topics)** — similar priority to SQS; often paired with SQS subscriptions as a relationship edge.

Each collector should follow `docs/CONTRIBUTING.md` "Adding an AWS collector": isolate boto3 + pagination, return normalized `Resource`s, register in `providers/aws/bootstrap.py`, add mocked tests (empty/paginated/normal/error), and request only the IAM read actions it needs.
