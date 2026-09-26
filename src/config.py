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

# Defaults to False so a fresh deployment isn't locked out of sign-up before
# its first admin has bootstrapped. Flip to True once that's done — see the
# README's post-deploy hardening section.
disable_sign_up = cfg.get_bool("disable_sign_up") or False

# Secrets: set via `pulumi config set --secret <key> <value>`. Never hardcode
# these or commit Pulumi.<stack>.yaml (it's gitignored).
#
# claude_code_oauth_token uses Claude subscription quota (via `claude
# setup-token`) instead of metered Anthropic API billing. openai_api_key and
# github_token are optional: only set them if paperclip will actually run
# Codex or clone/push to private GitHub repos.
claude_code_oauth_token = cfg.require_secret("claude_code_oauth_token")
openai_api_key = cfg.get_secret("openai_api_key")
github_token = cfg.get_secret("github_token")
