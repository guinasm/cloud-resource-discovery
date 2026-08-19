# TODO

## Foundation follow-ups (open decisions, not silently resolved)

- **Lambda dependency packaging.** Resolved for first-deploy purposes: `deployment/aws/build.sh` vendors `pydantic`, `pydantic-settings`, and `aws-lambda-powertools` into `build/package` (cross-platform, via `pip install --platform manylinux2014_x86_64 --only-binary=:all:`, so it works from a Windows/macOS dev machine), and `lambda.tf` zips that directory. `boto3` ships with the runtime and isn't vendored. `terraform apply` does **not** run `build.sh` automatically - that was deliberate: a `null_resource`/`local-exec` auto-build was considered, but it requires `bash` on the machine running Terraform and can't be verified without a real deploy, so a visible, debuggable manual step won out for a first test. `var.lambda_layers` (e.g. the public AWS Powertools layer) remains available as an alternative if vendoring becomes unwieldy later.
- **Terraform remote state.** `deployment/aws` currently has no backend configuration; state is local. Add an `S3` + `DynamoDB` (or `S3` native locking) backend before any shared/team usage.
- **API adapter boundary - partially resolved.** The prompt deferred public API endpoints until an actual caller needed one; TransformIQ now does (ADR-005), so a first API Gateway adapter exists (`deployment/aws/control_plane.tf`, off by default). It covers control operations only (trigger a run, manage the schedule) - reading the discovered inventory itself over HTTP is still not built; that would be a separate route reusing `DiscoveryApplicationService`/`InMemoryExporter`'s data, not part of this delivery.
- **S3 snapshot exporter.** `InMemoryExporter` is the only exporter today besides TransformIQ's. An AWS `S3Exporter` (writing `RunResult` snapshots) belongs in `providers/aws/` once Phase 1 collectors produce something worth snapshotting - this is also what a future "read the inventory" API route would read from instead of nothing persisting today.
- **DynamoDB / SQS.** Still deferred per ADR-001. Revisit only if snapshot querying or async fan-out become real requirements (Phase 2).
- **Scheduled discovery is still disabled by default** (`var.schedule_enabled = false` in `deployment/aws/eventbridge.tf`) even though collectors now exist. Flip it once a real deployment has been validated end-to-end - or, once `control_plane_enabled = true`, toggle it live via `PUT /schedule` instead of a redeploy.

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

## TransformIQ Cloud Collector export (implemented, CRD side of ADR-004)

`src/crd/integrations/transformiq/` (`TransformIQHttpExporter` + `TransformIQClient`) publishes every completed `RunResult` to TransformIQ's Cloud Collector API via begin/append/finalize, wired into `runtime_hosts/aws_lambda/handler.py`'s `_build_service()` alongside `InMemoryExporter`. `src/crd/providers/aws/secrets.py` resolves the API key from Secrets Manager. See `docs/ADR-004-transformiq-http-exporter.md` for the full design and the "CRD-TransformIQ Implementation Context" briefing for the cross-repo contract.

Off by default: the export only activates when both `CRD_TRANSFORMIQ_API_URL` and `CRD_TRANSFORMIQ_API_KEY_SECRET_ID` are set (Terraform: `var.transformiq_enabled = true` in `deployment/aws/transformiq.tf`, default `false`). Every failure mode - unset config, an unreadable secret, a network/API error mid-export - degrades to "no TransformIQ export this run" rather than failing discovery; nothing here can break the existing AWS collection path.

Known limitations, not silently papered over:

- **No secret caching across invocations.** `_build_exporters()` calls Secrets Manager's `GetSecretValue` on every Lambda invocation - it's rebuilt fresh each call, same as the rest of `_build_service()`. Fine at low invocation volume; revisit (module-level cache, or a Powertools `parameters` cache) if this integration is enabled on a frequent schedule.
- **No dependency added for HTTP.** `TransformIQClient` uses stdlib `urllib.request` specifically to avoid touching `deployment/aws/build.sh`'s manual vendoring step. Revisit if retry/connection-pooling needs outgrow what's practical to hand-roll.
- **A mid-export failure leaves a run open on the TransformIQ side.** If `begin` succeeds but a later `append` or `finalize` call fails, TransformIQ has partial `tq_cloud_collector_resource_snapshots` rows for a run that's never finalized. CRD does not retry the whole run or send an explicit abort signal - cleaning up or expiring stale, never-finalized runs is a TransformIQ-side concern (not in the agreed API contract's three endpoints).
- **`account`/`regions` in the `begin` payload are inferred from the collected resources**, not carried from the originating `DiscoveryRequest` (the `Exporter` contract only receives `RunResult`). A run that discovers zero resources with an account/region scope sends `account: null, regions: []` - evidence-before-inference, not a bug.
- **Batch size (`CRD_TRANSFORMIQ_BATCH_SIZE`, default 250) is untuned.** The implementation context doc flags 200-500 as a starting range pending validation against real Lambda timeout and Postgres function performance (Phase 4 of the integration plan) - not yet load-tested.
- **`Resource.cost` is transported as-is, with no decision on how TransformIQ should reconcile it against the uploaded cost-report channel's figures.** Explicitly deferred - see ADR-004's consequences.

## Control-plane API (implemented, CRD side of ADR-005)

`src/crd/runtime_hosts/aws_api/handler.py` + `src/crd/providers/aws/control.py` give an external caller (TransformIQ) an HTTP entry point: `POST /runs` to trigger an on-demand discovery run, `GET`/`PUT /schedule` to read or change the scheduled-discovery cadence at runtime. Fronted by a dedicated API Gateway HTTP API and a **separate** Lambda from discovery (`deployment/aws/control_plane.tf`), with its own minimally-scoped IAM role - it never gets the discovery Lambda's broad read-only permissions. See `docs/ADR-005-control-plane-for-transformiq.md` for the full design.

Off by default: `var.control_plane_enabled = false`. Auth is a shared bearer token (Secrets Manager container provisioned by Terraform, value set out-of-band, same pattern as the TransformIQ API key). `events:PutRule` (used by `PUT /schedule`) is this project's only AWS write permission anywhere - every other IAM statement in the whole deployment is read-only.

Known limitations, not silently papered over:

- **No `correlation_id` plumbing.** `POST /runs` returns `202 {"status": "accepted"}` with no `run_id` - the eventual run's `run_id` is only known once TransformIQ receives the `begin_run` call from `TransformIQHttpExporter`. Fine with one caller and one run per click; would need a correlation mechanism if concurrent triggers from multiple sources become real.
- **No rate limiting beyond Lambda concurrency and API Gateway HTTP API's defaults.** HTTP API (v2) has no native usage-plan/API-key throttling like REST API (v1) does. Acceptable for a single trusted caller; revisit (WAF rate-based rule, or move to REST API) if this is ever exposed more broadly.
- **No status/history route.** There's no `GET /runs/{run_id}` to poll - nothing stores run state to answer it from yet (ties into the S3 snapshot exporter gap above).
- **`PUT /schedule` accepts any EventBridge-syntactically-valid expression without CRD-side sanity limits** (e.g. nothing stops an absurdly tight cadence like `rate(1 minute)`). EventBridge itself is the only guardrail today.
- **Both control-plane Lambdas share one deployment package** (`build.sh`'s output, different `handler` entrypoints) - simple today, but means every control-plane deploy also redeploys the exact same code the discovery Lambda runs, and vice versa. Not an issue while both are small; revisit if they diverge enough to want independent release cadence.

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
