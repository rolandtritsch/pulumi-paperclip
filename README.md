# pulumi-paperclip

A [Pulumi][] stack that deploys [paperclip][] to AWS: [ECS Fargate][] (compute), [RDS][] Postgres 17 (database), [EFS][] (persistent instance storage), and an [ALB][] with an [ACM][] certificate for HTTPS. Reachable at `paperclip.tritsch.org`.

This translates the manual walkthrough in `paperclip/docs/deploy/aws-ecs.md` into reproducible infrastructure-as-code. See [CLAUDE.md][] for the repo structure and how to make changes.

## Prerequisites

- [Pulumi][] installed and configured
- [uv][] installed (Python toolchain)
- AWS credentials configured (e.g. via [aws-cli][]), with access to the same account as `pulumi-aws`
- A published public image in `ghcr.io/rolandtritsch/paperclip`

## Setup

Install Python dependencies into the local virtual environment:

```bash
uv pip install -e .
```

Create or select a Pulumi stack:

```bash
pulumi stack init paperclip
# or, for an existing stack:
pulumi stack select rolandtritsch/paperclip/paperclip
```

Set the region (not committed — `Pulumi.<stack>.yaml` is gitignored). Use the same region as `pulumi-aws` (`eu-west-1`) — that's where the default VPC this stack looks up actually lives:

```bash
pulumi config set aws:region eu-west-1
```

Set the required secret. It's never committed; it lives encrypted in Pulumi state. Generate it locally where you're logged into your Claude subscription — this uses subscription quota, not metered Anthropic API billing:

```bash
claude setup-token
pulumi config set --secret claude_code_oauth_token "<token printed above>"
```

Optionally, set this too if paperclip will clone/push to private GitHub repos — leave it unset otherwise:

```bash
pulumi config set --secret github_token "ghp_..."
```

`DATABASE_URL` and `BETTER_AUTH_SECRET` are generated automatically and stored in AWS Secrets Manager — no need to set them.

Company-vault backing values (`openrouter_api_key`, `aoc_session`) are set the same way once their company is imported — the instance links them as external references, so Pulumi stays the single place for secret values:

```bash
pulumi config set --secret openrouter_api_key "sk-or-..."
pulumi config set --secret aoc_session "<adventofcode session cookie>"
```

## Configuration

All deployment settings use `pulumi config`; there are no deployment settings to edit in source.

| Key | Required | Default | Description |
| --- | --- | --- | --- |
| `aws:region` | Yes | None | AWS region for the stack. |
| `claude_code_oauth_token` | Yes | None | From `claude setup-token`. Injected as `CLAUDE_CODE_OAUTH_TOKEN`; uses Claude subscription quota instead of a metered `ANTHROPIC_API_KEY`. |
| `github_token` | No | None | Injected as `GITHUB_TOKEN` only if set. Needed for cloning/pushing to private GitHub repos. The same secret doubles as the company vault `GH_TOKEN` (one ARN, two consumers). |
| `openrouter_api_key` | No | None | Company-vault backing value for `OPENROUTER_API_KEY`, stored as `paperclip/companies/aoc-solver-2025/openrouter-api-key`. Set it once its company is imported. |
| `aoc_session` | No | None | Company-vault backing value for `AOC_SESSION`, stored as `paperclip/companies/aoc-solver-2025/aoc-session`. Set it once its company is imported. |
| `secrets_aws_deployment_id` | No | `paperclip-prod` | Deployment id for the instance's AWS Secrets Manager vault provider (`PAPERCLIP_SECRETS_AWS_DEPLOYMENT_ID`). Must not collide with the `companies` path segment. |
| `hostname` | No | `paperclip.tritsch.org` | Public hostname. Must be a subdomain of a zone `pulumi-aws` hosts in Route 53. |
| `image_repository` | No | `ghcr.io/rolandtritsch/paperclip` | Container repository ECS pulls directly from. |
| `image_tag` | Yes | None | Published image tag, for example `sha-03cdb6a`. |
| `task_cpu` / `task_memory` | No | `1024` / `2048` | Fargate task size (1 vCPU / 2 GB). Must be a [valid Fargate pairing][fargate-sizing]. |
| `db_instance_class` | No | `db.t4g.micro` | RDS instance class. |
| `db_allocated_storage` | No | `20` | RDS storage in GiB. |
| `log_retention_days` | No | `30` | CloudWatch Logs retention. |
| `desired_count` | No | `1` | ECS service desired task count. |
| `disable_sign_up` | No | `false` | Injected as `PAPERCLIP_AUTH_DISABLE_SIGN_UP`. Set to `true` once the first admin has bootstrapped, to block further public self-registration. |

## Usage

Run tests, then preview and deploy:

```bash
pulumi config set image_repository ghcr.io/rolandtritsch/paperclip
pulumi config set image_tag sha-03cdb6a
make test
AWS_PROFILE=roland pulumi preview
AWS_PROFILE=roland make up
curl -sf https://paperclip.tritsch.org/api/health
```

### Deploying an update

```bash
pulumi config set image_tag <published-tag>
AWS_PROFILE=roland pulumi preview
AWS_PROFILE=roland make up
```

ECS pulls the public GHCR image directly; no local build, ECR repository, or registry credentials are needed. Updating the tag creates a new task definition and rolls out the service. The deployment circuit breaker rolls back automatically if the new task fails its health check.

### Logs

```bash
aws logs tail /ecs/paperclip --follow --region eu-west-1 --profile roland
```

### Tear down

```bash
AWS_PROFILE=roland pulumi destroy
```

RDS is created with `skip_final_snapshot=False`, so `pulumi destroy` leaves a final snapshot (`paperclip-db-final`) behind — delete it manually in the RDS console once you're sure it's not needed.

If a stale `paperclip-db-final` snapshot from an earlier teardown blocks RDS deletion (`DBSnapshotAlreadyExists`), delete it (`aws rds delete-db-snapshot --db-snapshot-identifier paperclip-db-final`) and re-run. If the CLI is interrupted mid-destroy (e.g. a timeout during RDS deletion), reconcile with `pulumi refresh` before retrying.

### Shutdown record: October 16, 2026

The stack `rolandtritsch/paperclip/paperclip` was destroyed to stop all recurring cost. The data was disposable, so no backup was kept.

Deleted: ECS service/task definition (4 vCPU / 16 GB Fargate), RDS instance `paperclip-db`, ALB + listeners + target group, EFS filesystem + mount targets, ECR repository `paperclip-server` (3 images deleted first), ACM certificate + validation records, the `paperclip.tritsch.org` Route 53 alias (the parent zone `tritsch.org` is owned by `pulumi-aws` and untouched), all Secrets Manager secrets, IAM roles/policies, CloudWatch log group, RDS subnet group. `https://paperclip.tritsch.org` no longer resolves.

The run hit all three gotchas above: the first destroy timed out during RDS deletion (fixed with `pulumi refresh`, which dropped the already-deleted instance from state), a stale `paperclip-db-final` snapshot from September 19 blocked RDS re-deletion (deleted via CLI), and the non-empty ECR repo blocked the final pass (emptied via CLI). Final destroy completed with 0 resources in state.

Left over: 9 automated RDS snapshots `rds:paperclip-db-2026-10-07` … `-10-15`. Automated snapshots cannot be deleted manually; they expire on their own by ~October 22 (7-day retention) at negligible cost.

Stack history and `Pulumi.paperclip.yaml` (region, hostname, encrypted secrets) were kept — do not run `pulumi stack rm` unless you want to re-enter every secret from scratch.

### Recreating after a teardown

```bash
make up
curl -sf https://paperclip.tritsch.org/api/health
```

`pulumi up` recreates the certificate, DNS validation, ALB, and `paperclip.tritsch.org` alias automatically (a few minutes for ACM validation and ECS health checks). ECS pulls the configured image from GHCR. The database and EFS start empty; secrets (`claude_code_oauth_token`, `github_token`, …) are still in stack config. `disable_sign_up` is already `true`, so no post-deploy hardening step is needed for a throwaway instance — for a real one, follow [Deploying an update](#deploying-an-update) to select a published `image_tag`.

## Post-deploy hardening

After the first admin has bootstrapped (see `paperclip/docs/deploy/aws-ecs.md`'s "Post-Deploy Security Hardening" section), disable public sign-up:

```bash
pulumi config set disable_sign_up true
AWS_PROFILE=roland make up
```

[Pulumi]: https://www.pulumi.com
[paperclip]: ../paperclip
[ECS Fargate]: https://aws.amazon.com/fargate/
[RDS]: https://aws.amazon.com/rds/
[EFS]: https://aws.amazon.com/efs/
[ALB]: https://aws.amazon.com/elasticloadbalancing/application-load-balancer/
[ACM]: https://aws.amazon.com/certificate-manager/
[uv]: https://docs.astral.sh/uv/
[aws-cli]: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html
[fargate-sizing]: https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html
[CLAUDE.md]: CLAUDE.md

## DevOps operations runtime

Set `pulumi_access_token` with `pulumi config set --secret` (use hidden input
or stdin, never a literal in source). The stack stores it in
`paperclip/pulumi-access-token` in AWS Secrets Manager and injects its ARN into
the ECS secret binding `PULUMI_ACCESS_TOKEN`. It is not baked into the image.
The execution role can read only the declared secret ARNs, and the task waits
for the configured secret version before deployment.

`enable_devops_demo=true` creates an assumable `devops-demo-operations` role
scoped to the demo's existing resources and registers `PCCD_AWS_ROLE_ARN` in
the container. The Company helper assumes that role before AWS/Pulumi work.
It does not grant general IAM, networking, cluster creation, or image publication
rights. Digest/count checks live in the helper, not in IAM; a shared container
role is not strong per-agent isolation.

The derived DevOps image was withdrawn; Paperclip pulls the configured GHCR
image directly. The DevOps execution environment and tool provisioning remain
to be selected. Before activating the Company, verify its tools, scoped
credentials, Pulumi backend authentication, and read-only stack access in that
environment. Do not print environment values or credentials.
