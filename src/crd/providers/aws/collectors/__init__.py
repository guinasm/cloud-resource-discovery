"""AWS collectors.

All ten Phase 1 collectors from docs/ROADMAP.md are implemented:
`ec2.Ec2InstanceCollector`, `network.VpcCollector`,
`network.SubnetCollector`, `network.SecurityGroupCollector`,
`s3.S3BucketCollector`, `iam.IamRoleCollector`, `iam.IamUserCollector`,
`iam.IamPolicyCollector`, `lambda_function.LambdaFunctionCollector`,
`rds.RdsInstanceCollector`, `elb.LoadBalancerCollector`,
`dynamodb.DynamoDbTableCollector`, `sqs.SqsQueueCollector`,
`sns.SnsTopicCollector`. To add another, see docs/CONTRIBUTING.md "Adding
an AWS collector": implement `ResourceCollector` here, isolate boto3 calls
and pagination inside it, and register it in `crd.providers.aws.bootstrap`.
"""
