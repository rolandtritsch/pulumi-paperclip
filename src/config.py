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

# Secrets: set via `pulumi config set --secret <key> <value>`. Never hardcode
# these or commit Pulumi.<stack>.yaml (it's gitignored).
#
# claude_code_oauth_token uses Claude subscription quota (via `claude
# setup-token`) instead of metered Anthropic API billing. github_token is
# optional: only set it if paperclip will clone/push to private GitHub repos.
claude_code_oauth_token = cfg.require_secret("claude_code_oauth_token")
github_token = cfg.get_secret("github_token")
pulumi_access_token = cfg.get_secret("pulumi_access_token")
enable_devops_demo = cfg.get_bool("enable_devops_demo") or False
_configured_grace = cfg.get_int("health_check_grace_seconds")
health_check_grace_seconds = positive_int(
    "health_check_grace_seconds", 300 if _configured_grace is None else _configured_grace, 0
)

# Company-vault backing store (single place for agent secrets): values live
# in AWS Secrets Manager under `paperclip/companies/<slug>/...` and the
# paperclip instance links them as external references (see
# src/company_secrets.py). Each is optional until its company is imported.
openrouter_api_key = cfg.get_secret("openrouter_api_key")
aoc_session = cfg.get_secret("aoc_session")

# Deployment id for the instance's AWS Secrets Manager vault provider. Must
# match PAPERCLIP_SECRETS_AWS_DEPLOYMENT_ID and must NOT equal the `companies`
# path segment used below — Paperclip refuses to link secrets inside its own
# managed `<prefix>/<deployment-id>/` namespace as external references.
secrets_aws_deployment_id = cfg.get("secrets_aws_deployment_id") or "paperclip-prod"
