import json

import pulumi
import pulumi_aws as aws

from . import config
from . import secrets
from . import storage

_caller_identity = aws.get_caller_identity()
_region = aws.get_region()

repository = aws.ecr.Repository(
    "paperclip-ecr",
    name="paperclip-server",
    image_scanning_configuration={"scan_on_push": True},
    tags={"Name": "paperclip-ecr"},
)

# account_id/region.name resolve synchronously (data sources with no
# upstream Output dependencies), so this can stay a plain f-string.
image_uri = f"{_caller_identity.account_id}.dkr.ecr.{_region.name}.amazonaws.com/paperclip-server:{config.image_tag}"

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

execution_role_secrets_policy = aws.iam.RolePolicy(
    "paperclip-ecs-execution-secrets-policy",
    role=execution_role.id,
    policy=pulumi.Output.all(
        secrets.database_url_secret.arn,
        secrets.better_auth_secret.arn,
        secrets.anthropic_api_key_secret.arn,
        secrets.openai_api_key_secret.arn,
        secrets.github_token_secret.arn,
    ).apply(lambda arns: json.dumps({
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


def _render_container_definitions(args: list[str]) -> str:
    log_group_name, db_arn, auth_arn, anthropic_arn, openai_arn, github_arn = args
    return json.dumps([{
        "name": "paperclip-server",
        "image": image_uri,
        "essential": True,
        "portMappings": [{"containerPort": 3100, "protocol": "tcp"}],
        "environment": [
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
            {"name": "HEARTBEAT_SCHEDULER_ENABLED", "value": "true"},
        ],
        "secrets": [
            {"name": "DATABASE_URL", "valueFrom": db_arn},
            {"name": "BETTER_AUTH_SECRET", "valueFrom": auth_arn},
            {"name": "ANTHROPIC_API_KEY", "valueFrom": anthropic_arn},
            {"name": "OPENAI_API_KEY", "valueFrom": openai_arn},
            {"name": "GITHUB_TOKEN", "valueFrom": github_arn},
        ],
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
                "awslogs-group": log_group_name,
                "awslogs-region": _region.name,
                "awslogs-stream-prefix": "server",
            },
        },
    }])


container_definitions = pulumi.Output.all(
    log_group.name,
    secrets.database_url_secret.arn,
    secrets.better_auth_secret.arn,
    secrets.anthropic_api_key_secret.arn,
    secrets.openai_api_key_secret.arn,
    secrets.github_token_secret.arn,
).apply(_render_container_definitions)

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
)
