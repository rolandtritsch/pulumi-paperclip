# pulumi-paperclip

A [Pulumi][] stack that deploys [paperclip][] to AWS: [ECS Fargate][] (compute), [RDS][] Postgres 17 (database), [EFS][] (persistent instance storage), and an [ALB][] with an [ACM][] certificate for HTTPS. Reachable at `paperclip.tritsch.org`.

This translates the manual walkthrough in `paperclip/docs/deploy/aws-ecs.md` into reproducible infrastructure-as-code. See [CLAUDE.md][] for the repo structure and how to make changes.

## Prerequisites

- [Pulumi][] installed and configured
- [uv][] installed (Python toolchain)
- AWS credentials configured (e.g. via [aws-cli][]), with access to the same account as `pulumi-aws`
- [Docker][] installed locally (for building and pushing the image)
- The `paperclip` repo cloned as a sibling directory (`../paperclip` by default)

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
| `image_tag` | No | `latest` | ECR image tag the ECS task pulls. |
| `task_cpu` / `task_memory` | No | `1024` / `2048` | Fargate task size (1 vCPU / 2 GB). Must be a [valid Fargate pairing][fargate-sizing]. |
| `db_instance_class` | No | `db.t4g.micro` | RDS instance class. |
| `db_allocated_storage` | No | `20` | RDS storage in GiB. |
| `log_retention_days` | No | `30` | CloudWatch Logs retention. |
| `desired_count` | No | `1` | ECS service desired task count. |
| `disable_sign_up` | No | `false` | Injected as `PAPERCLIP_AUTH_DISABLE_SIGN_UP`. Set to `true` once the first admin has bootstrapped, to block further public self-registration. |

## Usage

Run tests, then preview and deploy:

```bash
make test
make preview
make up
```

Build and push the paperclip server image, then verify:

```bash
make image-push
curl -sf https://paperclip.tritsch.org/api/health
```

### Deploying an update

```bash
make image-push IMAGE_TAG=2026.420.0
make force-deploy
```

`force-deploy` triggers a rolling ECS deployment of the current `image_tag`; the deployment circuit breaker rolls back automatically if the new task fails its health check.

### Logs

```bash
make logs
```

### Tear down

```bash
make destroy
```

RDS is created with `skip_final_snapshot=False`, so `pulumi destroy` leaves a final snapshot (`paperclip-db-final`) behind — delete it manually in the RDS console once you're sure it's not needed.

ECR blocks the destroy while it still holds images — empty it first, then re-run:

```bash
REGION="$(pulumi config get aws:region)"
aws ecr list-images --repository-name paperclip-server --region "$REGION" \
  --query 'imageIds[].imageDigest' --output text \
  | xargs -n1 -I{} aws ecr batch-delete-image --repository-name paperclip-server \
      --region "$REGION" --image-ids imageDigest={}
make destroy
```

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
make image-push
curl -sf https://paperclip.tritsch.org/api/health
```

`pulumi up` recreates the certificate, DNS validation, ALB, and `paperclip.tritsch.org` alias automatically (a few minutes for ACM validation and ECS health checks). ECR is empty after a teardown, so push the image before expecting a healthy service. The database and EFS start empty; secrets (`claude_code_oauth_token`, `github_token`, …) are still in stack config. `disable_sign_up` is already `true`, so no post-deploy hardening step is needed for a throwaway instance — for a real one, follow [Deploying an update](#deploying-an-update) to roll a pinned `IMAGE_TAG` instead of `latest`.

## Post-deploy hardening

After the first admin has bootstrapped (see `paperclip/docs/deploy/aws-ecs.md`'s "Post-Deploy Security Hardening" section), disable public sign-up:

```bash
pulumi config set disable_sign_up true
make up
make force-deploy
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
[Docker]: https://docs.docker.com/get-docker/
[fargate-sizing]: https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html
[CLAUDE.md]: CLAUDE.md
