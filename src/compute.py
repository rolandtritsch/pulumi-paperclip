import json

import pulumi
import pulumi_aws as aws

from . import company_secrets
from . import config
from . import secrets
from . import storage
from .devops_access import create_devops_access

_region = aws.get_region()

image_uri = f"{config.image_repository}:{config.image_tag}"

log_group = aws.cloudwatch.LogGroup(
    "paperclip-log-group",
    name="/ecs/paperclip",
    retention_in_days=config.log_retention_days,
    tags={"Name": "paperclip-log-group"},
)

cluster = aws.ecs.Cluster("paperclip-cluster", name="paperclip", tags={"Name": "paperclip-cluster"})

_ecs_tasks_assume_role_policy = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": {"Service": "ecs-tasks.amazonaws.com"},
        "Action": "sts:AssumeRole",
    }],
})

execution_role = aws.iam.Role(
    "paperclip-ecs-execution-role",
    name="paperclip-ecs-execution",
    assume_role_policy=_ecs_tasks_assume_role_policy,
    tags={"Name": "paperclip-ecs-execution-role"},
)

execution_role_policy_attachment = aws.iam.RolePolicyAttachment(
    "paperclip-ecs-execution-role-policy",
    role=execution_role.name,
    policy_arn="arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
)

_managed_secret_arns = [
    secrets.database_url_secret.arn,
    secrets.better_auth_secret.arn,
    secrets.claude_code_oauth_token_secret.arn,
]
if secrets.github_token_secret is not None:
    _managed_secret_arns.append(secrets.github_token_secret.arn)
if secrets.pulumi_access_token_secret is not None:
    _managed_secret_arns.append(secrets.pulumi_access_token_secret.arn)

execution_role_secrets_policy = aws.iam.RolePolicy(
    "paperclip-ecs-execution-secrets-policy",
    role=execution_role.id,
    policy=pulumi.Output.all(*_managed_secret_arns).apply(lambda arns: json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": ["secretsmanager:GetSecretValue"],
            "Resource": arns,
        }],
    })),
)

task_role = aws.iam.Role(
    "paperclip-ecs-task-role",
    name="paperclip-ecs-task",
    assume_role_policy=_ecs_tasks_assume_role_policy,
    tags={"Name": "paperclip-ecs-task-role"},
)
devops_operations_role = create_devops_access(task_role)

# Required for `aws ecs execute-command` (ECS Exec) — used to run one-off
# CLI commands like `paperclipai auth bootstrap-ceo` inside the running
# task, since Fargate has no SSH/host access.
task_role_exec_policy = aws.iam.RolePolicy(
    "paperclip-ecs-task-exec-policy",
    role=task_role.id,
    policy=json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": [
                "ssmmessages:CreateControlChannel",
                "ssmmessages:CreateDataChannel",
                "ssmmessages:OpenControlChannel",
                "ssmmessages:OpenDataChannel",
            ],
            "Resource": "*",
        }],
    }),
)

# Runtime read access to the company-vault backing secrets for the server
# process: linked `external_reference` vault secrets resolve via the AWS SDK
# with task-role credentials. Scoped to exactly the ARNs Pulumi manages
# (see src/company_secrets.py). Only created while at least one such secret
# exists — an IAM policy with an empty Resource list is invalid.
task_role_secrets_policy = None
if company_secrets.runtime_secret_arns:
    task_role_secrets_policy = aws.iam.RolePolicy(
        "paperclip-ecs-task-secrets-policy",
        role=task_role.id,
        policy=pulumi.Output.all(*company_secrets.runtime_secret_arns).apply(lambda arns: json.dumps({
            "Version": "2012-10-17",
            "Statement": [{
                "Effect": "Allow",
                "Action": [
                    "secretsmanager:GetSecretValue",
                    "secretsmanager:DescribeSecret",
                ],
                "Resource": arns,
            }],
        })),
    )


def _render_container_definitions(args: dict) -> str:
    container_secrets = [
        {"name": "DATABASE_URL", "valueFrom": args["database_url_arn"]},
        {"name": "BETTER_AUTH_SECRET", "valueFrom": args["better_auth_arn"]},
        {"name": "CLAUDE_CODE_OAUTH_TOKEN", "valueFrom": args["claude_oauth_arn"]},
    ]
    if "github_arn" in args:
        container_secrets.append({"name": "GITHUB_TOKEN", "valueFrom": args["github_arn"]})
    if "pulumi_arn" in args:
        container_secrets.append({"name": "PULUMI_ACCESS_TOKEN", "valueFrom": args["pulumi_arn"]})

    devops_environment = []
    if "devops_role_arn" in args:
        devops_environment.append({"name": "PCCD_AWS_ROLE_ARN", "value": args["devops_role_arn"]})
    return json.dumps([{
        "name": "paperclip-server",
        "image": image_uri,
        "essential": True,
        "portMappings": [{"containerPort": 3100, "protocol": "tcp"}],
        "environment": devops_environment + [
            {"name": "NODE_ENV", "value": "production"},
            {"name": "HOST", "value": "0.0.0.0"},
            {"name": "PORT", "value": "3100"},
            {"name": "SERVE_UI", "value": "true"},
            {"name": "PAPERCLIP_HOME", "value": "/paperclip"},
            {"name": "PAPERCLIP_INSTANCE_ID", "value": "default"},
            {"name": "PAPERCLIP_CONFIG", "value": "/paperclip/instances/default/config.json"},
            {"name": "PAPERCLIP_DEPLOYMENT_MODE", "value": "authenticated"},
            {"name": "PAPERCLIP_DEPLOYMENT_EXPOSURE", "value": "public"},
            {"name": "PAPERCLIP_PUBLIC_URL", "value": f"https://{config.hostname}"},
            {"name": "PAPERCLIP_MIGRATION_AUTO_APPLY", "value": "true"},
            {"name": "PAPERCLIP_AUTH_DISABLE_SIGN_UP", "value": "true" if config.disable_sign_up else "false"},
            {"name": "HEARTBEAT_SCHEDULER_ENABLED", "value": "true"},
            # Instance vault backed by AWS Secrets Manager (single place for
            # agent secrets: Pulumi owns values, instance links external
            # references — see src/company_secrets.py).
            {"name": "PAPERCLIP_SECRETS_PROVIDER", "value": "aws_secrets_manager"},
            {"name": "PAPERCLIP_SECRETS_AWS_REGION", "value": _region.name},
            {"name": "PAPERCLIP_SECRETS_AWS_DEPLOYMENT_ID", "value": config.secrets_aws_deployment_id},
            {"name": "PAPERCLIP_SECRETS_AWS_KMS_KEY_ID", "value": company_secrets.aws_default_kms_key_id},
        ],
        "secrets": container_secrets,
        "mountPoints": [{"sourceVolume": "paperclip-data", "containerPath": "/paperclip", "readOnly": False}],
        "healthCheck": {
            "command": ["CMD-SHELL", "curl -f http://localhost:3100/api/health || exit 1"],
            "interval": 30,
            "timeout": 5,
            "retries": 3,
            "startPeriod": 60,
        },
        "logConfiguration": {
            "logDriver": "awslogs",
            "options": {
                "awslogs-group": args["log_group_name"],
                "awslogs-region": _region.name,
                "awslogs-stream-prefix": "server",
            },
        },
    }])


_container_definition_inputs = {
    "log_group_name": log_group.name,
    "database_url_arn": secrets.database_url_secret.arn,
    "better_auth_arn": secrets.better_auth_secret.arn,
    "claude_oauth_arn": secrets.claude_code_oauth_token_secret.arn,
}
if secrets.github_token_secret is not None:
    _container_definition_inputs["github_arn"] = secrets.github_token_secret.arn
if secrets.pulumi_access_token_secret is not None:
    _container_definition_inputs["pulumi_arn"] = secrets.pulumi_access_token_secret.arn
if devops_operations_role is not None:
    _container_definition_inputs["devops_role_arn"] = devops_operations_role.arn

container_definitions = pulumi.Output.all(**_container_definition_inputs).apply(_render_container_definitions)

# The container's "secrets" block references Secret ARNs, which exist as soon
# as the (initially empty) aws.secretsmanager.Secret is created — Pulumi's
# Output-based dependency tracking alone doesn't force the ECS service to
# wait for the corresponding SecretVersion (the thing that actually puts an
# AWSCURRENT value in it) to finish. Without this explicit depends_on, ECS can
# start placing tasks that fail with "can't find secret value for staging
# label: AWSCURRENT" while a slow dependency (e.g. RDS becoming available for
# database_url) is still in flight.
_secret_version_resources = [
    secrets.database_url_secret_version,
    secrets.better_auth_secret_version,
    secrets.claude_code_oauth_token_secret_version,
]
if secrets.github_token_secret_version is not None:
    _secret_version_resources.append(secrets.github_token_secret_version)
if secrets.pulumi_access_token_secret_version is not None:
    _secret_version_resources.append(secrets.pulumi_access_token_secret_version)

task_definition = aws.ecs.TaskDefinition(
    "paperclip-task",
    family="paperclip-server",
    network_mode="awsvpc",
    requires_compatibilities=["FARGATE"],
    cpu=config.task_cpu,
    memory=config.task_memory,
    execution_role_arn=execution_role.arn,
    task_role_arn=task_role.arn,
    container_definitions=container_definitions,
    volumes=[{
        "name": "paperclip-data",
        "efs_volume_configuration": {
            "file_system_id": storage.filesystem.id,
            "root_directory": "/",
            "transit_encryption": "ENABLED",
        },
    }],
    tags={"Name": "paperclip-task"},
    opts=pulumi.ResourceOptions(depends_on=_secret_version_resources),
)
