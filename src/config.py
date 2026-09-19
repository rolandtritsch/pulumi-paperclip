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

image_tag = cfg.get("image_tag") or "latest"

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

# Secrets: set via `pulumi config set --secret <key> <value>`. Never hardcode
# these or commit Pulumi.<stack>.yaml (it's gitignored).
anthropic_api_key = cfg.require_secret("anthropic_api_key")
openai_api_key = cfg.require_secret("openai_api_key")
github_token = cfg.require_secret("github_token")
