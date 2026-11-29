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

`DATABASE_URL` and `BETTER_AUTH_SECRET` are generated automatically and stored in AWS Secrets Manager. These are the only secrets injected at container startup.

Company secrets use Paperclip-encrypted storage in the database. The encryption
key persists on EFS at `/paperclip/instances/default/secrets/master.key`; back it
up together with the database. A database backup alone cannot restore secrets.
AWS Secrets Manager remains responsible only for the two startup secrets.

## Configuration

All deployment settings use `pulumi config`; there are no deployment settings to edit in source.

| Key | Required | Default | Description |
| --- | --- | --- | --- |
| `aws:region` | Yes | None | AWS region for the stack. |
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

`pulumi up` recreates the certificate, DNS validation, ALB, and `paperclip.tritsch.org` alias automatically (a few minutes for ACM validation and ECS health checks). ECS pulls the configured image from GHCR. The database and EFS start empty; database and authentication secrets are generated automatically. `disable_sign_up` is already `true`, so no post-deploy hardening step is needed for a throwaway instance — for a real one, follow [Deploying an update](#deploying-an-update) to select a published `image_tag`.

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

## Dedicated AoC execution environment

Set `aoc_runtime_enabled=true` and `aoc_runtime_ssh_public_key` to create the
company runtime image repository. Publish the image using the adjacent
`pcc-aoc-solver-scala/runtime/publish.py` script, then set `aoc_runtime_image` to
its immutable `repository@sha256:...` reference and deploy again.

The runtime is a separate Fargate service (2 vCPU, 8 GiB), reached through
Paperclip's SSH environment driver at `aocRuntimeHost`. Only the controller's
security group can reach port 22. Dedicated encrypted EFS stores workspace data,
caches, and host keys; it does not share the controller's filesystem. Runtime
IAM grants ECS Exec management only. The service has outbound internet access
for GitHub, Maven, OpenRouter, and Advent of Code.

Configure the live company using the runtime repository's instructions. The
client SSH private key belongs in Paperclip-encrypted storage, not Pulumi config.
Keep the runtime enabled and retain its EFS until all outstanding workspace work
has been restored or published. Roll back by deploying the previous image digest.
## AoC refactor operations

The adjacent `pcc-aoc-solver-scala/operators/aoc.py` command owns company
imports, runtime bindings, tools-image rollouts, and recovery plans. Company
code is imported separately from the tools image. See that repository's
`DESIGN.md` and `operators/OPERATIONS.md` for the complete workflow.

The stack exports the actual tools image/task definition, runtime service,
database identifier, controller image, and load-balancer target group so
operators can verify the final running deployment.

Both EFS volumes and RDS are protected by default. Empty
`controller_data_generation`, `aoc_runtime_data_generation`, and
`database_generation` values preserve their original identities. Changing a
generation requests physical replacement; use only a reviewed recovery plan.
`allow_data_replacement` temporarily removes Pulumi protection during that
operation. `aoc_runtime_desired_count=0` supports draining the runtime first.
These controls do not constitute a backup or restore the encrypted vault key.

