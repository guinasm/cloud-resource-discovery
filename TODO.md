# TODO

## Foundation follow-ups (open decisions, not silently resolved)

- **Lambda dependency packaging.** Resolved for first-deploy purposes: `deployment/aws/build.sh` vendors `pydantic`, `pydantic-settings`, and `aws-lambda-powertools` into `build/package` (cross-platform, via `pip install --platform manylinux2014_x86_64 --only-binary=:all:`, so it works from a Windows/macOS dev machine), and `lambda.tf` zips that directory. `boto3` ships with the runtime and isn't vendored. `terraform apply` does **not** run `build.sh` automatically - that was deliberate: a `null_resource`/`local-exec` auto-build was considered, but it requires `bash` on the machine running Terraform and can't be verified without a real deploy, so a visible, debuggable manual step won out for a first test. `var.lambda_layers` (e.g. the public AWS Powertools layer) remains available as an alternative if vendoring becomes unwieldy later.
- **Terraform remote state.** Neither `deployment/aws` nor `deployment/azure` has a backend configured; state is local for both. Add an `S3` + `DynamoDB` (or `S3` native locking) backend for AWS and an `azurerm` backend (Storage Account + container) for Azure **before** a real `apply` ever runs anywhere - CI's `plan.yml` (see `docs/CI-CD-SETUP.md`) is fine without one only because nothing has been applied yet, so "create everything" is currently the accurate diff.
- **API adapter boundary - partially resolved.** The prompt deferred public API endpoints until an actual caller needed one; TransformIQ now does (ADR-005), so a first API Gateway adapter exists (`deployment/aws/control_plane.tf`, off by default). It covers control operations only (trigger a run, manage the schedule) - reading the discovered inventory itself over HTTP is still not built; that would be a separate route reusing `DiscoveryApplicationService`/`InMemoryExporter`'s data, not part of this delivery.
- **S3 snapshot exporter - implemented.** `providers/aws/spreadsheet_exporter.py::S3SpreadsheetExporter` writes a default, always-on XLSX snapshot of every completed `RunResult` to S3 - see the "Spreadsheet export" section below and `docs/ADR-007-spreadsheet-export-default.md`. This is also what a future "read the inventory" API route could read from instead of nothing persisting today.
- **DynamoDB / SQS.** Still deferred per ADR-001. Revisit only if snapshot querying or async fan-out become real requirements (Phase 2).
- **Scheduled discovery is still disabled by default** (`var.schedule_enabled = false` in `deployment/aws/eventbridge.tf`) even though collectors now exist. Flip it once a real deployment has been validated end-to-end - or, once `control_plane_enabled = true`, toggle it live via `PUT /schedule` instead of a redeploy.

## CI/CD (plan-only; apply deliberately not built yet)

`.github/workflows/ci.yml`'s `deployment-check` job matrixes `build.sh` + `terraform fmt`/`validate` + a Checkov static security scan across both clouds without any cloud credential - see that workflow's header for why a real `terraform plan` isn't possible there. `.github/workflows/plan.yml` adds a real, credentialed `plan` (posted as a PR comment) for whichever cloud(s) have their OIDC setup done, per `docs/CI-CD-SETUP.md`. Both AWS's and Azure's plan credentials are read-only by construction (`ReadOnlyAccess` / `Reader`), not merely by the workflow not calling `apply` - a defense-in-depth choice, not an assumption of good behavior.

Known limitations, not silently papered over:

- **Checkov runs `soft_fail: true`.** First pass: findings are reported, nothing is triaged yet, so it doesn't block merges. Tighten to `soft_fail: false` once an initial pass has been reviewed for false positives (e.g. an intentionally wildcard-scoped `Describe`/`List` action, which is expected per `deployment/*/iam.tf`'s comments, not a misconfiguration).
- **No `apply` anywhere in CI.** Deliberate, per this conversation's explicit scope - `docs/CI-CD-SETUP.md`'s closing section spells out what enabling it later needs (different, more privileged credentials; remote state for both clouds first; a GitHub Environment with required reviewers as the natural approval gate).
- **`plan.yml` only triggers on `pull_request`.** It won't re-plan after a merge to `main` on its own. Azure's federated credential is scoped to the exact subject `repo:.../...:pull_request`; extending to `push` on `main` needs a second federated credential (documented in `docs/CI-CD-SETUP.md`) since Azure, unlike AWS's `StringLike` trust condition, has no wildcard subject matching.
- **Plan-role permission scope was a pragmatic call, not a verified-narrow one.** Unlike the runtime IAM/RBAC roles (built action-by-action against the collector code), "everything `terraform plan` needs to read" wasn't independently re-derived here - the managed `ReadOnlyAccess`/`Reader` roles are trusted as a correct, broad, and safe upper bound instead.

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

Off by default: `var.control_plane_enabled = false`. Auth is a shared bearer token (Secrets Manager container provisioned by Terraform, value set out-of-band, same pattern as the TransformIQ API key). `events:PutRule` (used by `PUT /schedule`) is this control-plane role's only AWS write permission - no longer the project's only write permission anywhere, since the discovery Lambda's own role now also gets one (a scoped `s3:PutObject` for the default spreadsheet export, see the "Spreadsheet export" section below and `docs/ADR-007-spreadsheet-export-default.md`). Every other IAM statement in the whole deployment remains read-only.

Known limitations, not silently papered over:

- **No `correlation_id` plumbing.** `POST /runs` returns `202 {"status": "accepted"}` with no `run_id` - the eventual run's `run_id` is only known once TransformIQ receives the `begin_run` call from `TransformIQHttpExporter`. Fine with one caller and one run per click; would need a correlation mechanism if concurrent triggers from multiple sources become real.
- **No rate limiting beyond Lambda concurrency and API Gateway HTTP API's defaults.** HTTP API (v2) has no native usage-plan/API-key throttling like REST API (v1) does. Acceptable for a single trusted caller; revisit (WAF rate-based rule, or move to REST API) if this is ever exposed more broadly.
- **No status/history route.** There's no `GET /runs/{run_id}` to poll - nothing stores run state to answer it from yet (ties into the S3 snapshot exporter gap above).
- **`PUT /schedule` accepts any EventBridge-syntactically-valid expression without CRD-side sanity limits** (e.g. nothing stops an absurdly tight cadence like `rate(1 minute)`). EventBridge itself is the only guardrail today.
- **Both control-plane Lambdas share one deployment package** (`build.sh`'s output, different `handler` entrypoints) - simple today, but means every control-plane deploy also redeploys the exact same code the discovery Lambda runs, and vice versa. Not an issue while both are small; revisit if they diverge enough to want independent release cadence.

## Spreadsheet export (implemented, CRD side of ADR-007)

`src/crd/integrations/transformiq/spreadsheet.py` (`build_workbook_bytes`) builds a two-sheet
XLSX workbook (`Run` key/value header, `Resources` one row per resource) for every completed
`RunResult`, exactly per `docs/TRANSFORMIQ-SPREADSHEET-CONTRACT.md`. `src/crd/providers/aws/spreadsheet_exporter.py`
(`S3SpreadsheetExporter`) uploads it to S3 (`deployment/aws/spreadsheet_export.tf`), wired into
`runtime_hosts/aws_lambda/handler.py`'s `_build_service()` alongside `InMemoryExporter` and the
optional `TransformIQHttpExporter`. See `docs/ADR-007-spreadsheet-export-default.md` for the full
design.

On by default (`var.spreadsheet_export_enabled = true` in `deployment/aws/spreadsheet_export.tf`,
mirroring how `transformiq_enabled` already gates the API side), so `S3SpreadsheetSettings()`
still requires `CRD_SPREADSHEET_BUCKET` and fails loud at Lambda cold start if it's unset in that
default case - a deliberate divergence from every other integration's "missing config degrades
gracefully" pattern, since silently producing nothing durable at a passively-deployed client site
could go unnoticed for weeks. Setting `spreadsheet_export_enabled = false` is a clean, deliberate
per-client opt-out (`CRD_SPREADSHEET_ENABLED=false`, no bucket required, no `S3SpreadsheetExporter`
constructed) for a client that only wants the TransformIQ API export, or that can't take the one
new `s3:PutObject` write permission at all - see ADR-007's addendum and
`docs/DEPLOYMENT.md` "Choosing an output mechanism" for the three supported deployment shapes
(spreadsheet only / API only / both), plus the now-possible-but-valid fourth (neither, no durable
output at all).

Known limitations, not silently papered over:

- **Azure side is designed, not implemented.** `providers/azure/spreadsheet_exporter.py`
  (`BlobSpreadsheetExporter`/`BlobSpreadsheetSettings`) is specified in the ADR but not built this
  pass - needs a new `azure-storage-blob` dependency, a storage container in
  `deployment/azure/function_app.tf`, and unconditional wiring in
  `azure_functions/function_app.py::_build_exporters()`. `deployment/azure/build.sh`/
  `requirements.txt` are deliberately untouched until that follow-up starts.
- **No session/client caching across invocations.** `S3SpreadsheetExporter` builds its S3 client
  fresh (via `build_session()`) on every Lambda invocation, same tradeoff `TransformIQHttpExporter`
  already accepts for its Secrets Manager reads.
- **`spreadsheet_export_retention_days` (default 90) is a judgment call, not a validated
  requirement.** No client feedback has confirmed 90 days is the right default lifecycle window.
- **Normal-mode `openpyxl` memory footprint is untested against a very large inventory.**
  `write_only=True` mode was considered and rejected (it applies to the whole `Workbook`, not
  per-sheet, so it can't mix with the `Run` sheet's normal-mode key/value writes) - revisit only if
  a real account's `Resources` sheet grows large enough to matter (see
  `docs/TRANSFORMIQ-SPREADSHEET-CONTRACT.md` §6's same open item, from TransformIQ's side).
- **`account`/`regions` on the `Run` sheet are inferred from resources**, not carried from the
  originating `DiscoveryRequest` - identical, deliberate limitation to `TransformIQHttpExporter`'s
  `begin` payload (see its TODO.md section above); both now share the same `infer_account`/
  `infer_regions` helpers (`integrations/transformiq/_util.py`).
- **`cost_json` reconciliation against the uploaded cost-report channel is undecided** - same open
  item ADR-004 already flags for the API channel, applies identically here since it's the same
  `Resource.cost` field.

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

## Phase 5 — Azure provider (complete, CRD side of ADR-006)

All thirteen collectors mapping the AWS Phase 1 set onto Azure equivalents are implemented in `providers/azure/`, registered in `providers/azure/bootstrap.py`, covered by mocked unit tests in `tests/providers/azure/`, and enriched with cost via `providers/azure/enrichers/cost.AzureCostEnricher`. Runs from a new runtime host, `runtime_hosts/azure_functions/`, deployed via `deployment/azure/` (Terraform + `build.sh`, mirroring the AWS layout). Full service-mapping table and rationale: `docs/ADR-006-azure-provider.md`.

- **Virtual Machines** (`azure.compute.virtual_machine`, `collectors/virtual_machine.py`) - equivalent of `aws.ec2.instance`
- **Virtual Networks, subnets, NSGs** (`azure.network.virtual_network` / `azure.network.subnet` / `azure.network.security_group`, `collectors/network.py`) - equivalent of VPC/subnet/security group
- **Storage Accounts** (`azure.storage.storage_account`, `collectors/storage.py`) - equivalent of `aws.s3.bucket`
- **RBAC role definitions and assignments** (`azure.authorization.role_definition` / `azure.authorization.role_assignment`, `collectors/rbac.py`) - **partial** equivalent of AWS IAM only; no Microsoft Entra ID users/groups collector exists (Graph API, a separate auth scope - see below)
- **Function Apps** (`azure.web.function_app`, `collectors/function_app.py`) - equivalent of `aws.lambda.function`
- **Azure SQL databases** (`azure.sql.database`, `collectors/sql_database.py`) - equivalent of `aws.rds.instance`; SQL Database only, not Postgres/MySQL flexible servers or Managed Instance
- **Load Balancers** (`azure.network.load_balancer`, `collectors/load_balancer.py`) - equivalent of ALB/NLB; Load Balancer (L4/NLB) only, not Application Gateway (L7/ALB)
- **Cosmos DB accounts** (`azure.cosmosdb.database_account`, `collectors/cosmos_db.py`) - equivalent of `aws.dynamodb.table`
- **Service Bus queues and topics** (`azure.servicebus.queue` / `azure.servicebus.topic`, `collectors/service_bus.py`) - equivalent of SQS/SNS

Known limitations, not silently papered over:

- **No Microsoft Entra ID (Azure AD) users/groups collector.** ARM RBAC (used here) governs *what a principal can do*; *who the principal is* lives in Entra ID, reachable only through Microsoft Graph - a different API, auth scope, and permission grant than this provider's `Reader`-equivalent role. `RoleAssignmentCollector.principal_id` is a Graph object ID CRD cannot resolve to a human-readable name without it.
- **`AzureCollectionContext.credential` is typed `Any`, not `TokenCredential`.** Deliberate - see ADR-006 and `provider.py`'s docstring; avoids a guess about `azure-core`'s `Protocol` being `@runtime_checkable` that could break pydantic validation for every Azure run if wrong.
- **Azure Functions packaging is unverified.** `deployment/azure/build.sh` vendors dependencies into `.python_packages/lib/site-packages` (the documented convention for skipping Oryx remote build) and the Function App targets the Python 3.13 runtime - neither has been validated against a real deployment. Treat the way `deployment/aws`'s packaging was treated before its first real deploy: plausible, not proven.
- **Cost estimates are best-effort for VMs and SQL databases only**, mirroring AWS's EC2/RDS treatment - Function Apps, Cosmos DB, Service Bus, Load Balancers, and Storage Accounts get actual Cost Management spend only, never an estimate.
  - VM on-demand estimate assumes Linux pricing (a Windows VM's licensing surcharge isn't accounted for).
  - **Spot VMs get no rate estimate at all** - the Retail Prices API's spot filter is unmapped, and mislabeling the pay-as-you-go rate as a spot estimate would be actively misleading. Cost Management, tried first, still reports the real figure once a spot VM has billed.
  - SQL database `skuName` matching against the Retail Prices API is best-effort, not validated against real billing data.
- **No control-plane equivalent for Azure.** ADR-005's trigger-a-run/manage-the-schedule HTTP API was built specifically for TransformIQ's AWS-side integration; nothing has asked for it on Azure, so it wasn't spec-matched here. The Azure host's on-demand HTTP trigger is synchronous (matches AWS's pre-ADR-005 shape), not the async-invoke-and-202 pattern.
- **No shared contract-test suite across providers yet.** ROADMAP's Phase 5 asked for tests verifying every provider produces valid unified resources; both providers now exist, making this possible, but the shared suite itself isn't built - each provider's tests currently only check its own collectors' output shape.
- **Terraform remote state, again.** `deployment/azure`, like `deployment/aws`, has no backend configured - state is local.

## Phase 6 — IBM Cloud provider (collectors only, no deployment)

All twelve collectors mapping the AWS Phase 1 / Azure Phase 5 set onto IBM Cloud equivalents are implemented in `providers/ibm/`, registered in `providers/ibm/bootstrap.py`, covered by mocked unit tests in `tests/providers/ibm/`, and enriched with cost via `providers/ibm/enrichers/cost.IbmCostEnricher`. **Deployment was deliberately not built this pass** - no `deployment/ibm/` Terraform, no `runtime_hosts/ibm_*` runtime host, by explicit request. This delivery proves collection + cost + the provider-agnostic TransformIQ/XLSX export flow only (`tests/integrations/transformiq/test_ibm_flow.py`). Full service-mapping table and rationale: `docs/ADR-008-ibm-cloud-provider.md`.

- **VPC instances** (`ibm.vpc.instance`, `collectors/vpc_instance.py`) - equivalent of `aws.ec2.instance` / `azure.compute.virtual_machine`
- **VPCs, subnets, security groups** (`ibm.vpc.vpc` / `.subnet` / `.security_group`, `collectors/network.py`) - equivalent of VPC/subnet/security group and VNet/subnet/NSG
- **Load Balancers** (`ibm.vpc.load_balancer`, `collectors/load_balancer.py`) - equivalent of ALB/NLB and Azure Load Balancer; IBM has one Load Balancer type covering both L4 and L7, so unlike AWS/Azure there is no variant carve-out here
- **Cloud Object Storage instances** (`ibm.cos.instance`, `collectors/cos.py`) - equivalent of `aws.s3.bucket` / Storage Account; instance-level, not per-bucket
- **IAM access groups, service IDs, policies** (`ibm.iam.access_group` / `.service_id` / `.policy`, `collectors/iam.py`) - equivalent of `aws.iam.role`/`.user`/`.policy`; **no human-user collector** - IBM Cloud has no account-scoped "list every human user" API, service IDs (non-person identities) are the closest analog
- **Databases-for-X instances** (`ibm.databases.instance`, `collectors/databases.py`) - equivalent of `aws.rds.instance` / SQL Database; one collector across every engine (Postgres, MySQL, Redis, Mongo, ...), engine parsed from the CRN
- **Cloudant instances** (`ibm.cloudant.instance`, `collectors/cloudant.py`) - equivalent of DynamoDB / Cosmos DB; instance-level
- **Event Streams instances** (`ibm.event_streams.instance`, `collectors/event_streams.py`) - equivalent of SQS+SNS / Service Bus queue+topic, **coarser than both**: instance-level only, individual Kafka topics are a data-plane (Kafka Admin API) concept, not Resource-Controller-listable

Known limitations, not silently papered over:

- **No IBM Cloud Functions collector.** No clean SDK in `ibm-platform-services` - it's OpenWhisk's own REST API, a different integration shape than every other collector here.
- **No per-resource tags.** `tags={}` for every IBM resource type in v1: the `ibm-vpc` SDK's VPC-family resources carry no tags field in the installed SDK version (the original plan assumed otherwise - corrected during implementation, see ADR-008), and Resource-Controller-listed instances would need a separate Global Tagging API call per resource, not built this pass.
- **Cost estimates are actual-spend-only** (`UsageReportsV4.get_resource_usage_account`, current billing month) - **no rate-estimate fallback tier**, unlike AWS's Price List API/EC2 spot pricing and Azure's Retail Prices API. IBM's Global Catalog pricing API needs live account plan data to turn into a meaningful per-resource rate; not solved speculatively.
- **Resource Controller service classification uses the CRN's service-name segment, not `resource_id`.** The original plan assumed a `resource_id` "prefix" filter; verified during implementation that `ResourceInstance.resource_id` is an opaque Global Catalog GUID, not a shared human-readable prefix - see `collectors/_util.py::list_resource_instances_by_prefix` and ADR-008's "verified deviation" section.
- **`IamAccessGroupsV2`, not `V1`.** The installed `ibm-platform-services` package only ships `V2` of that client; the plan's `V1` name was a guess, corrected during implementation.
- **`ServiceIdCollector` paginates by hand.** `IamIdentityV1.list_service_ids` has no generated `*Pager` helper (unlike access groups/policies) - implemented via its own documented `pagetoken`/`next` cursor contract instead.
- **`IbmCollectionContext.authenticator` is typed `Any`, not `Authenticator`.** Deliberate - see ADR-008 and `provider.py`'s docstring; same reasoning as `AzureCollectionContext.credential`.
- **No deployment artifacts of any kind.** By explicit request - see ADR-008's "Deployment" section. A future `deployment/ibm/` + `runtime_hosts/ibm_*` follow-up would mirror `deployment/azure`'s shape.
- **No shared contract-test suite across all three providers yet** - same open item Azure's Phase 5 section already flags; three providers now exist, making it more valuable, but the shared suite itself still isn't built.
