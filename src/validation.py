import re


def validate_generation(value):
    """Reset generations fit both EFS creation tokens and RDS identifiers."""
    if value and not re.fullmatch(r"[a-z0-9-]{1,40}", value):
        raise ValueError("Data generation must contain 1-40 lowercase letters, digits or hyphens")
    return value or ""

_HOSTNAME_PATTERN = re.compile(
    r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$"
)
_DB_INSTANCE_CLASS_PATTERN = re.compile(r"^db\.[a-z0-9]+\.[a-z0-9]+$")

_LOG_RETENTION_VALUES = {
    1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731,
    1096, 1827, 2192, 2557, 2922, 3288, 3653,
}

# Valid Fargate CPU/memory pairings. See:
# https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html
_FARGATE_CPU_MEMORY = {
    "256": {"512", "1024", "2048"},
    "512": {str(m) for m in range(1024, 4096 + 1, 1024)},
    "1024": {str(m) for m in range(2048, 8192 + 1, 1024)},
    "2048": {str(m) for m in range(4096, 16384 + 1, 1024)},
    "4096": {str(m) for m in range(8192, 30720 + 1, 1024)},
    "8192": {str(m) for m in range(16384, 61440 + 1, 4096)},
}


def validate_hostname(value: str) -> str:
    if not _HOSTNAME_PATTERN.match(value):
        raise ValueError(f"hostname {value!r} is not a valid DNS hostname")
    return value


def derive_zone_name(hostname: str) -> str:
    labels = hostname.split(".")
    if len(labels) < 3:
        raise ValueError(f"hostname {hostname!r} must be a subdomain of a registered domain")
    return ".".join(labels[-2:])


def validate_task_size(cpu: str, memory: str) -> tuple[str, str]:
    if cpu not in _FARGATE_CPU_MEMORY:
        raise ValueError(f"task_cpu {cpu!r} is not a supported Fargate CPU value")
    if memory not in _FARGATE_CPU_MEMORY[cpu]:
        raise ValueError(f"task_memory {memory!r} is not valid for task_cpu {cpu!r}")
    return cpu, memory


def validate_db_instance_class(value: str) -> str:
    if not _DB_INSTANCE_CLASS_PATTERN.match(value):
        raise ValueError(f"db_instance_class {value!r} is not a valid RDS instance class")
    return value


def validate_log_retention(value: int) -> int:
    if value not in _LOG_RETENTION_VALUES:
        raise ValueError("log_retention_days must be a CloudWatch Logs retention value")
    return value


def positive_int(name: str, value: int, minimum: int = 1) -> int:
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value
