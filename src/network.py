import pulumi_aws as aws

# Default VPC, matching docs/deploy/aws-ecs.md in the paperclip repo: ECS
# tasks and RDS get public IPs but stay locked down by security groups
# (ALB-only ingress), avoiding a NAT Gateway.
vpc = aws.ec2.get_vpc(default=True)

_subnets = aws.ec2.get_subnets(
    filters=[
        aws.ec2.GetSubnetsFilterArgs(name="vpc-id", values=[vpc.id]),
        aws.ec2.GetSubnetsFilterArgs(name="map-public-ip-on-launch", values=["true"]),
    ],
)

subnet_ids = list(_subnets.ids)[:2]
if len(subnet_ids) < 2:
    raise ValueError("default VPC needs at least 2 public subnets across AZs")
