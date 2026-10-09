# Developer Guide

This guide describes repository structure and verification. See [README.md][]
for deployment and operator usage.

## Project structure

```text
pulumi-paperclip/
├── Pulumi.yaml          # Pulumi Python and uv project metadata
├── pyproject.toml       # Python dependencies
├── paperclip.py         # Entry point and stack outputs
├── Makefile             # Operator and verification commands
├── tests/                # Config validation tests
└── src/
    ├── config.py         # Pulumi configuration
    ├── validation.py      # Pure configuration validation helpers
    ├── network.py         # Default VPC and public subnet lookup
    ├── security.py         # ALB / ECS / RDS / EFS security groups
    ├── storage.py           # EFS filesystem and mount targets
    ├── database.py           # RDS Postgres instance
    ├── secrets.py             # Secrets Manager entries
    ├── company_secrets.py     # Company-vault backing secrets (Pulumi-owned values, instance links external refs)
    ├── compute.py              # ECR, log group, IAM roles, ECS cluster + task definition
    ├── loadbalancer.py          # ALB, ACM certificate (DNS-validated), listeners
    ├── dns.py                    # Route53 record for the public hostname
    └── service.py                 # ECS service wiring task def + ALB + network
```

The resource dependency graph is:

```text
validation → config
                ↓
           network → security
                ↓         ↓
           storage    (secrets depends on database)
                ↓         ↓
           database → secrets
                     ↓
                  compute → loadbalancer → dns
                     ↓
                  service
                     ↓
                paperclip.py
```

Keep implementation files under 400 lines (per the user's global file-size
convention).

## Making changes

Edit the layer that owns the behavior:

- Networking (VPC/subnets): `src/network.py`
- Security group rules: `src/security.py`
- Persistent instance storage (EFS): `src/storage.py`
- Database: `src/database.py`
- Secrets Manager entries: `src/secrets.py`
- ECR, IAM roles, ECS cluster, task definition (container env/secrets/health
  check): `src/compute.py`
- ALB, ACM certificate, listeners: `src/loadbalancer.py`
- DNS: `src/dns.py`
- ECS service (desired count, load balancer attachment): `src/service.py`

Deployment settings belong in Pulumi config (`src/config.py` + `pulumi config
set`). Do not add environment-variable or source-edit configuration for
deployed infrastructure — `PAPERCLIP_AUTH_DISABLE_SIGN_UP` is driven by the
`disable_sign_up` config flag (see README's post-deploy hardening section),
not a hardcoded edit.

The container's environment/secrets list in `src/compute.py`
(`_render_container_definitions`) started from `docker/ecs-task-definition.json`
in the `paperclip` repo but has since diverged deliberately: this stack uses
`CLAUDE_CODE_OAUTH_TOKEN` (Claude subscription quota, via `claude
setup-token`) instead of a metered `ANTHROPIC_API_KEY`, and `GITHUB_TOKEN` is
optional (`src/config.py` uses `cfg.get_secret`, not `cfg.require_secret`) —
`src/secrets.py` and `src/compute.py` only create the Secrets Manager entry /
container secret / IAM resource grant when it is actually configured.
Codex agents are not supported on this instance (no `OPENAI_API_KEY`
wiring): agents run on Claude subscription quota or provider keys supplied
via the company vault. Claude's `CLAUDE_CODE_OAUTH_TOKEN`
is a portable bearer token generated once locally, so it works cleanly as a
plain secret. Codex's subscription-login equivalent (`~/.codex/auth.json`) is
not portable the same way — paperclip's adapter docs describe it as
host-owns-auth, tied to whichever machine ran `codex login`, which doesn't
map onto an ephemeral ECS task — see `paperclip/docs/adapters/codex-local.md`.

## Verifying changes

### Syntax and unit tests

```bash
make test
uv run python -m compileall -q paperclip.py src tests
```

### Pulumi preview (no AWS changes)

```bash
pulumi stack select rolandtritsch/paperclip/paperclip
pulumi config set aws:region eu-west-1   # only needed once per checkout; Pulumi.<stack>.yaml is gitignored; must match pulumi-aws's region (default VPC lookup)
pulumi preview
```

Expected resources: 4 security groups, EFS filesystem + 2 mount targets, RDS
instance + subnet group, ECR repository, log group, 2 IAM roles + 2
policies, ECS cluster + task definition, ALB + target group + 2 listeners,
ACM certificate + validation record, ECS service, Route 53 record, plus 3
Secrets Manager secrets (`database-url`, `better-auth-secret`,
`claude-code-oauth-token`) always and one more for `github-token` only if
that config value is set.

`pulumi preview` fails fast if `claude_code_oauth_token` isn't set —
`cfg.require_secret` in `src/config.py` enforces this before any AWS calls
happen. `github_token` uses `cfg.get_secret` and is genuinely optional.

### Gotcha: the `[build-system]` table in `pyproject.toml` is required

Pulumi's Python runtime (with `toolchain: uv`) invokes the venv's interpreter
directly rather than through `uv run`, so it does **not** add the project
root to `sys.path`. Without a `[build-system]` table, `uv sync` treats this
as a non-buildable project and never installs `src` into the venv, so `from
src import compute` fails with `ModuleNotFoundError` only when run through
`pulumi preview`/`pulumi up` — plain `uv run python paperclip.py` will not
reproduce it, since `uv run` does add the project root. Keep `[build-system]`
in place so `uv sync` installs this project (and `src`) as an editable
package.

### DNS lookup, not a StackReference

`src/loadbalancer.py` and `src/dns.py` each call
`aws.route53.get_zone(name=config.zone_name)` as a read-only data source
against the zone `pulumi-aws` already owns (`tritsch.org`), rather than a
`pulumi.StackReference`. This keeps the two stacks decoupled: `pulumi-aws`
never needs to export anything, and this stack only ever adds its own
record into a zone it doesn't manage the lifecycle of.

## Dependencies

Managed via [uv][]:

```bash
uv add <package>
```

[README.md]: README.md
[uv]: https://docs.astral.sh/uv/
