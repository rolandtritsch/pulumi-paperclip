"""Company-vault backing secrets in AWS Secrets Manager.

Single place for agent secret values: Pulumi owns the values (set via
`pulumi config set --secret ...`), AWS Secrets Manager stores them, and the
paperclip instance links them as `external_reference` vault secrets
(`remote-import` by ARN). Paperclip never stores these values itself and
reads `AWSCURRENT` live, so rotation is `pulumi up` with no instance-side
action.

Names must stay outside Paperclip's managed `<prefix>/<deployment-id>/`
namespace, otherwise the instance refuses to link them as external
references — hence the fixed `companies/<slug>/` segment, which never
equals `config.secrets_aws_deployment_id`.
"""

import pulumi_aws as aws

from . import config
from . import secrets

_PREFIX = "paperclip"
_COMPANY_SLUG = "aoc-solver-2025"

# Default AWS-managed key backing these secrets, for
# PAPERCLIP_SECRETS_AWS_KMS_KEY_ID. Resolves synchronously (data source with
# no upstream Output dependencies).
aws_default_kms_key_id = aws.kms.get_alias(name="alias/aws/secretsmanager").target_key_id

openrouter_api_key_secret = None
openrouter_api_key_secret_version = None
if config.openrouter_api_key is not None:
    openrouter_api_key_secret = aws.secretsmanager.Secret(
        "paperclip-company-openrouter-secret",
        name=f"{_PREFIX}/companies/{_COMPANY_SLUG}/openrouter-api-key",
    )
    openrouter_api_key_secret_version = aws.secretsmanager.SecretVersion(
        "paperclip-company-openrouter-secret-version",
        secret_id=openrouter_api_key_secret.id,
        secret_string=config.openrouter_api_key,
    )

aoc_session_secret = None
aoc_session_secret_version = None
if config.aoc_session is not None:
    aoc_session_secret = aws.secretsmanager.Secret(
        "paperclip-company-aoc-session-secret",
        name=f"{_PREFIX}/companies/{_COMPANY_SLUG}/aoc-session",
    )
    aoc_session_secret_version = aws.secretsmanager.SecretVersion(
        "paperclip-company-aoc-session-secret-version",
        secret_id=aoc_session_secret.id,
        secret_string=config.aoc_session,
    )

# ARNs the server task role must be able to read at runtime (the instance
# resolves linked external references via the AWS SDK with task-role
# credentials — not via the launch-time container `secrets` block, which is
# why these are separate from the execution-role grants in compute.py).
# `paperclip/github-token` is shared: infra container env AND company
# GH_TOKEN link point at the same ARN (one place per the operator decision).
runtime_secret_arns = []
if secrets.github_token_secret is not None:
    runtime_secret_arns.append(secrets.github_token_secret.arn)
if openrouter_api_key_secret is not None:
    runtime_secret_arns.append(openrouter_api_key_secret.arn)
if aoc_session_secret is not None:
    runtime_secret_arns.append(aoc_session_secret.arn)
