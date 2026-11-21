import pulumi

from .validation import derive_zone_name
from .validation import positive_int
from .validation import validate_db_instance_class
from .validation import validate_hostname
from .validation import validate_log_retention
from .validation import validate_task_size

cfg = pulumi.Config()

hostname = validate_hostname(cfg.get("hostname") or "paperclip.tritsch.org")
zone_name = derive_zone_name(hostname)

image_repository = cfg.get("image_repository") or "ghcr.io/rolandtritsch/paperclip"
image_tag = cfg.require("image_tag")

task_cpu, task_memory = validate_task_size(
    cfg.get("task_cpu") or "1024",
    cfg.get("task_memory") or "2048",
)

db_instance_class = validate_db_instance_class(cfg.get("db_instance_class") or "db.t4g.micro")
db_allocated_storage = positive_int(
    "db_allocated_storage", cfg.get_int("db_allocated_storage") or 20, 20
)

log_retention_days = validate_log_retention(cfg.get_int("log_retention_days") or 30)

desired_count = positive_int("desired_count", cfg.get_int("desired_count") or 1, 0)

# Defaults to False so a fresh deployment isn't locked out of sign-up before
# its first admin has bootstrapped. Flip to True once that's done — see the
# README's post-deploy hardening section.
disable_sign_up = cfg.get_bool("disable_sign_up") or False

enable_devops_demo = cfg.get_bool("enable_devops_demo") or False
_configured_grace = cfg.get_int("health_check_grace_seconds")
health_check_grace_seconds = positive_int(
    "health_check_grace_seconds", 300 if _configured_grace is None else _configured_grace, 0
)

# Deployment id for the instance's AWS Secrets Manager vault provider.
secrets_aws_deployment_id = cfg.get("secrets_aws_deployment_id") or "paperclip-prod"
