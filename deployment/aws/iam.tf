# Least-privilege execution role: log write access to the discovery
# Lambda's own log group only, plus SSM read of its own config parameter.
# Per-collector IAM actions are added here as each collector is implemented
# (docs/CONTRIBUTING.md "Add only required IAM actions and document them").

resource "aws_iam_role" "lambda_execution" {
  name = "${var.project}-${var.environment}-discovery-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "lambda.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda_logging" {
  name = "${var.project}-${var.environment}-discovery-logging"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "${aws_cloudwatch_log_group.discovery.arn}:*"
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda_config_read" {
  name = "${var.project}-${var.environment}-discovery-config-read"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ssm:GetParameter"]
        Resource = aws_ssm_parameter.discovery_config.arn
      }
    ]
  })
}

# Read-only actions for the Phase 1 collectors currently registered in
# crd.providers.aws.bootstrap. Extend this policy's statements when a new
# collector needs a new action - do not grant broader access speculatively.
resource "aws_iam_role_policy" "discovery_read" {
  name = "${var.project}-${var.environment}-discovery-read"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # aws.ec2.instance, aws.ec2.vpc, aws.ec2.subnet, aws.ec2.security_group
        Sid    = "Ec2Describe"
        Effect = "Allow"
        Action = [
          "ec2:DescribeInstances",
          "ec2:DescribeVpcs",
          "ec2:DescribeSubnets",
          "ec2:DescribeSecurityGroups",
        ]
        # EC2 describe/list actions do not support resource-level restriction.
        Resource = "*"
      },
      {
        # aws.s3.bucket - account-level bucket listing has no ARN to scope to.
        Sid      = "S3ListBuckets"
        Effect   = "Allow"
        Action   = ["s3:ListAllMyBuckets"]
        Resource = "*"
      },
      {
        # aws.s3.bucket - per-bucket location and tag reads.
        Sid    = "S3BucketRead"
        Effect = "Allow"
        Action = [
          "s3:GetBucketLocation",
          "s3:GetBucketTagging",
        ]
        Resource = "arn:aws:s3:::*"
      },
      {
        # aws.iam.role, aws.iam.user, aws.iam.policy - IAM list/read actions
        # do not support resource-level restriction.
        Sid    = "IamRead"
        Effect = "Allow"
        Action = [
          "iam:ListRoles",
          "iam:ListRoleTags",
          "iam:ListUsers",
          "iam:ListUserTags",
          "iam:ListPolicies",
          "iam:ListPolicyTags",
        ]
        Resource = "*"
      },
      {
        # aws.lambda.function
        Sid    = "LambdaRead"
        Effect = "Allow"
        Action = [
          "lambda:ListFunctions",
          "lambda:ListTags",
        ]
        Resource = "*"
      },
      {
        # aws.rds.instance
        Sid      = "RdsDescribe"
        Effect   = "Allow"
        Action   = ["rds:DescribeDBInstances"]
        Resource = "*"
      },
      {
        # aws.elb.load_balancer (ALB/NLB via the elbv2 API)
        Sid    = "ElbDescribe"
        Effect = "Allow"
        Action = [
          "elasticloadbalancing:DescribeLoadBalancers",
          "elasticloadbalancing:DescribeTags",
        ]
        Resource = "*"
      },
      {
        # aws.dynamodb.table
        Sid    = "DynamoDbRead"
        Effect = "Allow"
        Action = [
          "dynamodb:ListTables",
          "dynamodb:DescribeTable",
          "dynamodb:ListTagsOfResource",
        ]
        Resource = "*"
      },
      {
        # aws.sqs.queue
        Sid    = "SqsRead"
        Effect = "Allow"
        Action = [
          "sqs:ListQueues",
          "sqs:GetQueueAttributes",
          "sqs:ListQueueTags",
        ]
        Resource = "*"
      },
      {
        # aws.sns.topic
        Sid    = "SnsRead"
        Effect = "Allow"
        Action = [
          "sns:ListTopics",
          "sns:GetTopicAttributes",
          "sns:ListTagsForResource",
        ]
        Resource = "*"
      }
    ]
  })
}

# aws.cost enricher (providers/aws/enrichers/cost.py): Cost Explorer for
# actual EC2 instance spend, Pricing API / spot price history as a fallback
# estimate. None of these actions support resource-level restriction.
# Note: ce:GetCostAndUsageWithResources also requires "resource-level data"
# to be enabled manually in the account's Billing preferences - Terraform
# cannot turn this on.
resource "aws_iam_role_policy" "discovery_cost_read" {
  name = "${var.project}-${var.environment}-discovery-cost-read"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "CostExplorerRead"
        Effect   = "Allow"
        Action   = ["ce:GetCostAndUsageWithResources"]
        Resource = "*"
      },
      {
        Sid      = "PricingRead"
        Effect   = "Allow"
        Action   = ["pricing:GetProducts"]
        Resource = "*"
      },
      {
        Sid      = "SpotPriceHistoryRead"
        Effect   = "Allow"
        Action   = ["ec2:DescribeSpotPriceHistory"]
        Resource = "*"
      }
    ]
  })
}
