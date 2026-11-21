"""Optional AWS role scoped to operating the DevOps demo's existing resources."""

import json

import pulumi_aws as aws

from . import config


def create_devops_access(task_role):
    if not config.enable_devops_demo:
        return None
    account = aws.get_caller_identity().account_id
    region = aws.get_region().name
    prefix = f"arn:aws:ecs:{region}:{account}"
    image_repo = f"arn:aws:ecr:{region}:{account}:repository/python-devops-demo"
    log_group = f"arn:aws:logs:{region}:{account}:log-group:/ecs/devops-demo"
    execution_role = aws.ecs.get_task_definition(task_definition="devops-demo").execution_role_arn
    role = aws.iam.Role(
        "paperclip-devops-demo-operations", name="devops-demo-operations",
        assume_role_policy=task_role.arn.apply(lambda arn: json.dumps({
            "Version": "2012-10-17", "Statement": [{
                "Effect": "Allow", "Principal": {"AWS": arn}, "Action": "sts:AssumeRole",
            }],
        })),
    )
    statements = [
        {"Effect": "Allow", "Action": [
            "ec2:DescribeVpcs", "ec2:DescribeVpcAttribute", "ec2:DescribeSubnets",
            "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
            "logs:DescribeLogGroups", "ecs:ListClusters",
        ], "Resource": "*"},
        {"Effect": "Allow", "Action": [
            "ecs:DescribeClusters", "ecs:DescribeServices", "ecs:DescribeTasks",
            "ecs:DescribeTaskDefinition", "ecs:ListTasks", "ecs:ListServices",
            "ecs:ListTagsForResource",
        ], "Resource": [
            f"{prefix}:cluster/devops-demo", f"{prefix}:service/devops-demo/devops-demo",
            f"{prefix}:task/devops-demo/*", f"{prefix}:task-definition/devops-demo:*",
            f"{prefix}:container-instance/devops-demo/*",
        ]},
        {"Effect": "Allow", "Action": [
            "ecr:DescribeRepositories", "ecr:DescribeImages", "ecr:ListImages",
            "ecr:ListTagsForResource", "ecr:GetRepositoryPolicy", "ecr:GetLifecyclePolicy",
            "ecr:DescribeImageScanFindings",
        ], "Resource": image_repo},
        {"Effect": "Allow", "Action": [
            "logs:DescribeLogStreams", "logs:GetLogEvents", "logs:FilterLogEvents",
            "logs:ListTagsForResource", "logs:ListTagsLogGroup", "logs:GetDataProtectionPolicy",
        ], "Resource": [log_group, log_group + ":*"]},
        {"Effect": "Allow", "Action": [
            "iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies",
            "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole",
        ], "Resource": execution_role},
        {"Effect": "Allow", "Action": "ecs:UpdateService",
         "Resource": f"{prefix}:service/devops-demo/devops-demo"},
        {"Effect": "Allow", "Action": "ecs:RegisterTaskDefinition", "Resource": "*",
         "Condition": {"StringEquals": {"aws:RequestTag/application": "devops-demo"}}},
        {"Effect": "Allow", "Action": ["ecs:DeregisterTaskDefinition", "ecs:TagResource"],
         "Resource": f"{prefix}:task-definition/devops-demo:*"},
        {"Effect": "Allow", "Action": "iam:PassRole", "Resource": execution_role,
         "Condition": {"StringEquals": {"iam:PassedToService": "ecs-tasks.amazonaws.com"}}},
    ]
    aws.iam.RolePolicy(
        "paperclip-devops-demo-operations", role=role.id,
        policy=json.dumps({"Version": "2012-10-17", "Statement": statements}),
    )
    aws.iam.RolePolicy(
        "paperclip-assume-devops-demo", role=task_role.id,
        policy=role.arn.apply(lambda arn: json.dumps({
            "Version": "2012-10-17", "Statement": [{
                "Effect": "Allow", "Action": "sts:AssumeRole", "Resource": arn,
            }],
        })),
    )
    return role
