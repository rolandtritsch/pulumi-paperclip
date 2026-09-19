import pulumi_aws as aws

from . import network
from . import security

filesystem = aws.efs.FileSystem(
    "paperclip-efs",
    encrypted=True,
    tags={"Name": "paperclip-efs"},
)

mount_targets = [
    aws.efs.MountTarget(
        f"paperclip-efs-mount-{i}",
        file_system_id=filesystem.id,
        subnet_id=subnet_id,
        security_groups=[security.efs_security_group.id],
    )
    for i, subnet_id in enumerate(network.subnet_ids)
]
