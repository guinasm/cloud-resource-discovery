"""AWS collectors.

Phase 1 collectors implemented so far: `ec2.Ec2InstanceCollector`,
`network.VpcCollector`, `network.SubnetCollector`,
`network.SecurityGroupCollector`, `s3.S3BucketCollector`. Remaining Phase 1
collectors (IAM, Lambda, RDS, ELB, DynamoDB, SQS, SNS) are tracked in
TODO.md. To add one, see docs/CONTRIBUTING.md "Adding an AWS collector":
implement `ResourceCollector` here, isolate boto3 calls and pagination
inside it, and register it in `crd.providers.aws.bootstrap`.
"""
