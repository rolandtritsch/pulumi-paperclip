"""Dedicated AoC execution service, accessed through Paperclip's SSH driver."""
import json

import pulumi
import pulumi_aws as aws

from . import compute, config, network, security


def create_runtime():
    if not config.aoc_runtime_enabled:
        return

    repository = aws.ecr.Repository(
        "aoc-runtime-image", name="paperclip-aoc-runtime",
        image_tag_mutability="IMMUTABLE",
        image_scanning_configuration={"scan_on_push": True},
    )
    pulumi.export("aocRuntimeRepository", repository.repository_url)
    if not config.aoc_runtime_image:
        return  # Publish the image first, then set its immutable digest.
    if "@sha256:" not in config.aoc_runtime_image:
        raise ValueError("aoc_runtime_image must be pinned by sha256 digest")

    runtime_sg = aws.ec2.SecurityGroup(
        "aoc-runtime-sg", vpc_id=network.vpc.id,
        ingress=[{"protocol": "tcp", "from_port": 22, "to_port": 22,
                  "security_groups": [security.ecs_security_group.id]}],
        egress=[{"protocol": "-1", "from_port": 0, "to_port": 0,
                 "cidr_blocks": ["0.0.0.0/0"]}],
    )
    filesystem_sg = aws.ec2.SecurityGroup(
        "aoc-runtime-efs-sg", vpc_id=network.vpc.id,
        ingress=[{"protocol": "tcp", "from_port": 2049, "to_port": 2049,
                  "security_groups": [runtime_sg.id]}],
    )
    filesystem = aws.efs.FileSystem("aoc-runtime-data", encrypted=True,
        **({"creation_token": "paperclip-aoc-" + config.aoc_runtime_data_generation}
           if config.aoc_runtime_data_generation else {}),
        opts=pulumi.ResourceOptions(protect=not config.allow_data_replacement))
    mounts = [aws.efs.MountTarget(
        f"aoc-runtime-mount-{index}", file_system_id=filesystem.id,
        subnet_id=subnet, security_groups=[filesystem_sg.id],
    ) for index, subnet in enumerate(network.subnet_ids)]
    namespace = aws.servicediscovery.PrivateDnsNamespace(
        "aoc-runtime-namespace", name="aoc.paperclip.internal", vpc=network.vpc.id,
    )
    discovery = aws.servicediscovery.Service(
        "aoc-runtime-discovery", name="runtime",
        dns_config={"namespace_id": namespace.id, "routing_policy": "MULTIVALUE",
                    "dns_records": [{"type": "A", "ttl": 10}]},
        health_check_custom_config={"failure_threshold": 1},
    )
    trust = json.dumps({"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": "ecs-tasks.amazonaws.com"},
        "Action": "sts:AssumeRole",
    }]})
    execution_role = aws.iam.Role("aoc-runtime-execution", assume_role_policy=trust)
    execution_policy = aws.iam.RolePolicyAttachment(
        "aoc-runtime-execution-policy", role=execution_role.name,
        policy_arn="arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
    )
    task_role = aws.iam.Role("aoc-runtime-task", assume_role_policy=trust)
    exec_policy = aws.iam.RolePolicy(
        "aoc-runtime-exec-policy", role=task_role.id,
        policy=json.dumps({"Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Resource": "*", "Action": [
                "ssmmessages:CreateControlChannel", "ssmmessages:CreateDataChannel",
                "ssmmessages:OpenControlChannel", "ssmmessages:OpenDataChannel",
            ],
        }]}),
    )
    logs = aws.cloudwatch.LogGroup("aoc-runtime-logs", name="/ecs/paperclip-aoc-runtime", retention_in_days=14)
    region = aws.get_region().name
    containers = pulumi.Output.all(logs.name).apply(lambda values: json.dumps([{
        "name": "aoc-runtime", "image": config.aoc_runtime_image, "essential": True,
        "portMappings": [{"containerPort": 22, "protocol": "tcp"}],
        "environment": [{"name": "AOC_SSH_PUBLIC_KEY", "value": config.aoc_runtime_ssh_public_key}],
        "mountPoints": [{"sourceVolume": "aoc-data", "containerPath": "/workspaces", "readOnly": False}],
        "healthCheck": {"command": ["CMD-SHELL", "nc -z 127.0.0.1 22"],
                        "interval": 15, "timeout": 5, "retries": 3, "startPeriod": 30},
        "logConfiguration": {"logDriver": "awslogs", "options": {
            "awslogs-group": values[0], "awslogs-region": region, "awslogs-stream-prefix": "runtime",
        }},
    }]))
    definition = aws.ecs.TaskDefinition(
        "aoc-runtime-task-definition", family="paperclip-aoc-runtime",
        network_mode="awsvpc", requires_compatibilities=["FARGATE"],
        cpu=config.aoc_runtime_cpu, memory=config.aoc_runtime_memory, execution_role_arn=execution_role.arn,
        task_role_arn=task_role.arn, container_definitions=containers,
        runtime_platform={"cpu_architecture": "X86_64", "operating_system_family": "LINUX"},
        volumes=[{"name": "aoc-data", "efs_volume_configuration": {
            "file_system_id": filesystem.id, "transit_encryption": "ENABLED",
        }}],
        opts=pulumi.ResourceOptions(depends_on=[execution_policy, exec_policy]),
    )
    service = aws.ecs.Service(
        "aoc-runtime-service", name="paperclip-aoc-runtime", cluster=compute.cluster.id,
        task_definition=definition.arn, desired_count=config.aoc_runtime_desired_count, launch_type="FARGATE",
        enable_execute_command=True, platform_version="1.4.0",
        deployment_circuit_breaker={"enable": True, "rollback": True},
        network_configuration={"subnets": network.subnet_ids,
                               "security_groups": [runtime_sg.id], "assign_public_ip": True},
        service_registries={"registry_arn": discovery.arn},
        opts=pulumi.ResourceOptions(depends_on=mounts),
    )
    pulumi.export("aocRuntimeHost", "runtime.aoc.paperclip.internal")
    pulumi.export("aocRuntimeFilesystem", filesystem.id)
    pulumi.export("aocRuntimeService", service.name)
    pulumi.export("aocRuntimeImage", config.aoc_runtime_image)
    pulumi.export("aocRuntimeTaskDefinition", definition.arn)
    pulumi.export("aocRuntimeDataGeneration", config.aoc_runtime_data_generation)
