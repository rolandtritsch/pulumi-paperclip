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

Set the region (not committed — `Pulumi.<stack>.yaml` is gitignored):

```bash
pulumi config set aws:region us-east-1
```

Set the required secrets. These are never committed; they live encrypted in Pulumi state:

```bash
pulumi config set --secret anthropic_api_key "sk-ant-..."
pulumi config set --secret openai_api_key "sk-..."
pulumi config set --secret github_token "ghp_..."
```

`DATABASE_URL` and `BETTER_AUTH_SECRET` are generated automatically and stored in AWS Secrets Manager — no need to set them.

## Configuration

All deployment settings use `pulumi config`; there are no deployment settings to edit in source.

| Key | Required | Default | Description |
| --- | --- | --- | --- |
| `aws:region` | Yes | None | AWS region for the stack. |
| `anthropic_api_key` | Yes | None | Injected into the task as `ANTHROPIC_API_KEY`. |
| `openai_api_key` | Yes | None | Injected into the task as `OPENAI_API_KEY`. |
| `github_token` | Yes | None | Injected into the task as `GITHUB_TOKEN`. |
| `hostname` | No | `paperclip.tritsch.org` | Public hostname. Must be a subdomain of a zone `pulumi-aws` hosts in Route 53. |
| `image_tag` | No | `latest` | ECR image tag the ECS task pulls. |
| `task_cpu` / `task_memory` | No | `1024` / `2048` | Fargate task size (1 vCPU / 2 GB). Must be a [valid Fargate pairing][fargate-sizing]. |
| `db_instance_class` | No | `db.t4g.micro` | RDS instance class. |
| `db_allocated_storage` | No | `20` | RDS storage in GiB. |
| `log_retention_days` | No | `30` | CloudWatch Logs retention. |
| `desired_count` | No | `1` | ECS service desired task count. |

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

## Post-deploy hardening

After the first user signs up (which grants admin role), disable public sign-up. This stack doesn't expose that as a config toggle yet — add `PAPERCLIP_AUTH_DISABLE_SIGN_UP=true` to the environment list in `src/compute.py` and `make up`, or follow the manual task-definition override in the "Post-Deploy Security Hardening" section of `paperclip/docs/deploy/aws-ecs.md`.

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
