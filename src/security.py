import pulumi_aws as aws

from . import network

_egress_all = [{"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_blocks": ["0.0.0.0/0"]}]

alb_security_group = aws.ec2.SecurityGroup(
    "paperclip-alb-sg",
    vpc_id=network.vpc.id,
    ingress=[
        {"protocol": "tcp", "from_port": 80, "to_port": 80, "cidr_blocks": ["0.0.0.0/0"]},
        {"protocol": "tcp", "from_port": 443, "to_port": 443, "cidr_blocks": ["0.0.0.0/0"]},
    ],
    egress=_egress_all,
    tags={"Name": "paperclip-alb-sg"},
)

ecs_security_group = aws.ec2.SecurityGroup(
    "paperclip-ecs-sg",
    vpc_id=network.vpc.id,
    ingress=[
        {"protocol": "tcp", "from_port": 3100, "to_port": 3100, "security_groups": [alb_security_group.id]},
    ],
    egress=_egress_all,
    tags={"Name": "paperclip-ecs-sg"},
)

rds_security_group = aws.ec2.SecurityGroup(
    "paperclip-rds-sg",
    vpc_id=network.vpc.id,
    ingress=[
        {"protocol": "tcp", "from_port": 5432, "to_port": 5432, "security_groups": [ecs_security_group.id]},
    ],
    egress=_egress_all,
    tags={"Name": "paperclip-rds-sg"},
)

efs_security_group = aws.ec2.SecurityGroup(
    "paperclip-efs-sg",
    vpc_id=network.vpc.id,
    ingress=[
        {"protocol": "tcp", "from_port": 2049, "to_port": 2049, "security_groups": [ecs_security_group.id]},
    ],
    egress=_egress_all,
    tags={"Name": "paperclip-efs-sg"},
)
