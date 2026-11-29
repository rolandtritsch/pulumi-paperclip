import pulumi
import pulumi_aws as aws

from . import network
from . import security
from . import config

filesystem = aws.efs.FileSystem(
    "paperclip-efs",
    encrypted=True,
    **({"creation_token": "paperclip-controller-" + config.controller_data_generation}
       if config.controller_data_generation else {}),
    tags={"Name": "paperclip-efs"},
    opts=pulumi.ResourceOptions(protect=not config.allow_data_replacement),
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
