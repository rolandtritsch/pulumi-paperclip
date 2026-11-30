import pulumi

from .validation import derive_zone_name
from .validation import positive_int
from .validation import validate_db_instance_class
from .validation import validate_hostname
from .validation import validate_log_retention
from .validation import validate_task_size
from .validation import validate_generation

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

_configured_grace = cfg.get_int("health_check_grace_seconds")
health_check_grace_seconds = positive_int(
    "health_check_grace_seconds", 300 if _configured_grace is None else _configured_grace, 0
)

# The company runtime has its own image, storage, and execution identity.
aoc_runtime_enabled = cfg.get_bool("aoc_runtime_enabled") or False
aoc_runtime_image = cfg.get("aoc_runtime_image")
aoc_runtime_ssh_public_key = cfg.get("aoc_runtime_ssh_public_key")
if aoc_runtime_enabled and not aoc_runtime_ssh_public_key:
    raise ValueError("aoc_runtime_enabled requires aoc_runtime_ssh_public_key")

# Empty generations preserve the original physical resource identities.
# Nonempty values are explicit, operator-approved reset requests.
def data_generation(key):
    return validate_generation(cfg.get(key))


controller_data_generation = data_generation("controller_data_generation")
aoc_runtime_data_generation = data_generation("aoc_runtime_data_generation")
database_generation = data_generation("database_generation")
allow_data_replacement = cfg.get_bool("allow_data_replacement") or False
aoc_runtime_desired_count = positive_int("aoc_runtime_desired_count", cfg.get_int("aoc_runtime_desired_count")
    if cfg.get_int("aoc_runtime_desired_count") is not None else 1, 0)

# Runtime capacity and controller metrics remain declarative stack settings.
aoc_runtime_cpu, aoc_runtime_memory = validate_task_size(
    cfg.get("aoc_runtime_cpu") or "2048", cfg.get("aoc_runtime_memory") or "8192")
server_metrics = cfg.get_bool("server_metrics") or False
