# TODO

## Foundation follow-ups (open decisions, not silently resolved)

- **Lambda dependency packaging.** `pydantic` and `aws-lambda-powertools` are not in the base Lambda runtime. `deployment/aws/lambda.tf` zips `src/` only and exposes `var.lambda_layers` for a dependency layer. Decide between: the public AWS Lambda Powertools layer (bundles Powertools + pydantic, ARN varies by region/architecture), a custom-built layer, or a container image runtime. Verify against a real deployment before relying on it.
- **Terraform remote state.** `deployment/aws` currently has no backend configuration; state is local. Add an `S3` + `DynamoDB` (or `S3` native locking) backend before any shared/team usage.
- **API adapter boundary.** The prompt defers public API endpoints. `runtime_hosts/aws_lambda/handler.py` already distinguishes scheduled vs. on-demand event shapes; a future API Gateway integration should reuse `DiscoveryApplicationService` without changing core.
- **S3 snapshot exporter.** `InMemoryExporter` is the only exporter today. An AWS `S3Exporter` (writing `RunResult` snapshots) belongs in `providers/aws/` once Phase 1 collectors produce something worth snapshotting.
- **DynamoDB / SQS.** Still deferred per ADR-001. Revisit only if snapshot querying or async fan-out become real requirements (Phase 2).
- **Scheduled discovery is still disabled by default** (`var.schedule_enabled = false` in `deployment/aws/eventbridge.tf`) even though collectors now exist. Flip it once a real deployment has been validated end-to-end.

## Cost model (implemented ahead of Phase 4, by explicit request)

ROADMAP originally deferred cost to Phase 4. `providers/aws/enrichers/cost.py` (`CostEnricher`) populates `Resource.cost`, combining two sources as requested, scoped by resource type:

- **AWS Cost Explorer** (`ce:GetCostAndUsageWithResources`) for the resource's actual spend over the last day — tried first for every cost-enriched resource type. `source="aws-cost-explorer"`, `confidence="high"`.
- A **rate-based estimate**, used only when Cost Explorer has no data, and only implemented where a fixed hourly rate genuinely exists:
  - EC2 instances: AWS Price List API (on-demand) or EC2 spot price history (spot). `source="aws-pricing-api"` / `"aws-ec2-spot-price-history"`.
  - RDS instances: AWS Price List API (on-demand only). `source="aws-pricing-api"`.
  - Lambda, DynamoDB, SQS, SNS, ELB: **no estimate** - these are usage-based (requests, GB-seconds, capacity units, RCU/WCU-hours), so a static per-resource rate would be meaningless. Only actual Cost Explorer spend is attempted; `cost` stays `None` without it.

`Cost.metadata["pricing_model"]` always records which cost model produced the figure (`"on-demand"`, `"spot"`, or `"usage-based"`) alongside the amount itself.

Known limitations, not silently papered over:

- **Cost Explorer requires manual opt-in.** `ce:GetCostAndUsageWithResources` only returns data if the account has "resource-level data" enabled in Billing preferences - Terraform cannot toggle this. Without it, every cost-enriched resource falls back to its rate estimate (EC2/RDS) or stays uncosted (everything else).
- **14-day lookback ceiling.** Cost Explorer resource-level data is only available for roughly the last two weeks; `_LOOKBACK_DAYS = 1` in `cost.py` stays well within that window.
- **EC2 on-demand price assumes Linux + Shared tenancy + no bundled license.** `_ec2_on_demand_price` in `cost.py` hardcodes these Pricing API filters. A Windows or dedicated-tenancy instance will get an incorrect (or missing) estimate. Reading the actual OS/tenancy off the instance and threading it through the filter is a follow-up.
- **RDS on-demand price only covers MySQL, PostgreSQL, MariaDB, and Aurora (MySQL/PostgreSQL).** Oracle and SQL Server are deliberately excluded from `_RDS_ENGINE_TO_PRICING_ENGINE` in `cost.py`: their Pricing API license-model filter depends on the specific edition, which `describe_db_instances` doesn't expose unambiguously.
- **RDS Reserved Instances are not matched.** `pricing_model` is always reported as `"on-demand"` for RDS (there's no RDS spot equivalent); if the account actually holds a Reserved Instance for that instance class, the estimate will overstate the real cost. Cost Explorer, when available, reports the true figure regardless.
- **Region coverage is partial.** `enrichers/_regions.py` maps common commercial regions to their Pricing API `location` name; an unmapped region skips the on-demand/RDS estimate (not an error).
- **IAM roles/users/policies, VPCs, subnets, and security groups have no AWS charge** - `CostEnricher` intentionally leaves them untouched (no API calls made at all for these resource types).
- **S3 buckets are not cost-enriched.** S3 is billed by usage (GB stored, requests), not a fixed per-bucket rate, and Cost Explorer's resource-level dimension doesn't resolve to bucket ARNs the way it does for EC2/RDS. A meaningful per-bucket estimate would need CloudWatch storage metrics (`BucketSizeBytes`) multiplied by the relevant storage-class price - flagged here, not built, since it needs its own confirmation of approach.

## Phase 1 — AWS collectors (complete)

All ten collectors from `docs/ROADMAP.md` Phase 1 are implemented, registered in `providers/aws/bootstrap.py`, and covered by mocked unit tests (empty/pagination/normalization/error-propagation) in `tests/providers/aws/collectors/`. IAM read actions for each are documented inline in `deployment/aws/iam.tf` (`aws_iam_role_policy.discovery_read`); cost-lookup actions are in `aws_iam_role_policy.discovery_cost_read`.

- **EC2 instances** (`aws.ec2.instance`, `collectors/ec2.py`)
- **VPC, subnets, security groups** (`aws.ec2.vpc` / `aws.ec2.subnet` / `aws.ec2.security_group`, `collectors/network.py`) - three independent collectors in one module
- **S3 buckets** (`aws.s3.bucket`, `collectors/s3.py`)
- **IAM roles, users, customer-managed policies** (`aws.iam.role` / `aws.iam.user` / `aws.iam.policy`, `collectors/iam.py`) - AWS-managed policies (~1,500+) are deliberately excluded; global service, `region=None`
- **Lambda functions** (`aws.lambda.function`, `collectors/lambda_function.py`)
- **RDS DB instances** (`aws.rds.instance`, `collectors/rds.py`) - covers Aurora cluster members; does not separately model the cluster resource
- **Load balancers** (`aws.elb.load_balancer`, `collectors/elb.py`) - ALB/NLB via the `elbv2` API only; **Classic Load Balancers are not covered** (separate, legacy `elb` API - add a dedicated collector if CLBs are still in use)
- **DynamoDB tables** (`aws.dynamodb.table`, `collectors/dynamodb.py`)
- **SQS queues** (`aws.sqs.queue`, `collectors/sqs.py`)
- **SNS topics** (`aws.sns.topic`, `collectors/sns.py`)

Next steps for this layer are Phase 2/3 per `docs/ROADMAP.md`: scheduled discovery hardening (retries/backoff, dashboards/alarms), relationship resolvers (EC2↔VPC↔security-group, RDS↔VPC, load balancer↔target), and the API adapter foundation - not new collectors.
