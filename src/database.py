import pulumi
import pulumi_aws as aws
import pulumi_random as random

from . import config
from . import network
from . import security

master_password = random.RandomPassword(
    "paperclip-db-password",
    length=32,
    special=False,
)

subnet_group = aws.rds.SubnetGroup(
    "paperclip-db-subnet-group",
    subnet_ids=network.subnet_ids,
    tags={"Name": "paperclip-db-subnet-group"},
)

instance = aws.rds.Instance(
    "paperclip-db",
    identifier="paperclip-db" + ("-" + config.database_generation if config.database_generation else ""),
    engine="postgres",
    engine_version="17",
    instance_class=config.db_instance_class,
    allocated_storage=config.db_allocated_storage,
    storage_type="gp3",
    db_name="paperclip",
    username="paperclip",
    password=master_password.result,
    db_subnet_group_name=subnet_group.name,
    vpc_security_group_ids=[security.rds_security_group.id],
    publicly_accessible=False,
    backup_retention_period=7,
    multi_az=False,
    skip_final_snapshot=False,
    final_snapshot_identifier="paperclip-db-final" + ("-" + config.database_generation if config.database_generation else ""),
    tags={"Name": "paperclip-db"},
    opts=pulumi.ResourceOptions(protect=not config.allow_data_replacement),
)

# instance.endpoint already includes the port ("host:port"). RDS's default
# postgres17 parameter group enforces rds.force_ssl=1, so the URL must
# request SSL or postgres.js gets a "no pg_hba.conf entry ... no encryption"
# auth failure.
database_url = pulumi.Output.all(instance.endpoint, master_password.result).apply(
    lambda args: f"postgresql://paperclip:{args[1]}@{args[0]}/paperclip?sslmode=require"
)
