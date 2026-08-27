"""IBM Cloud collectors - the AWS Phase 1 / Azure Phase 5 set, mapped to IBM
Cloud equivalents.

`vpc_instance.VpcInstanceCollector`, `network.VpcCollector`,
`network.SubnetCollector`, `network.SecurityGroupCollector`,
`load_balancer.LoadBalancerCollector`, `cos.CosInstanceCollector`,
`iam.AccessGroupCollector`, `iam.ServiceIdCollector`, `iam.PolicyCollector`,
`databases.DatabaseInstanceCollector`, `cloudant.CloudantInstanceCollector`,
`event_streams.EventStreamsInstanceCollector`. Service-equivalence rationale
and known gaps (no Cloud Functions collector, no per-resource tag lookup,
Resource-Controller instance-level granularity) are documented in
docs/ADR-008-ibm-cloud-provider.md and TODO.md. To add another, follow the
same recipe as docs/CONTRIBUTING.md's AWS one: isolate the IBM Cloud SDK
calls here, register in `crd.providers.ibm.bootstrap`.
"""
