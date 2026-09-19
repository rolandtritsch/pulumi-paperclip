import pulumi_aws as aws
import pulumi_random as random

from . import config
from . import database

_PREFIX = "paperclip"

auth_secret = random.RandomPassword(
    "paperclip-auth-secret",
    length=32,
    special=False,
)

database_url_secret = aws.secretsmanager.Secret(
    "paperclip-database-url-secret", name=f"{_PREFIX}/database-url"
)
database_url_secret_version = aws.secretsmanager.SecretVersion(
    "paperclip-database-url-secret-version",
    secret_id=database_url_secret.id,
    secret_string=database.database_url,
)

better_auth_secret = aws.secretsmanager.Secret(
    "paperclip-better-auth-secret", name=f"{_PREFIX}/better-auth-secret"
)
better_auth_secret_version = aws.secretsmanager.SecretVersion(
    "paperclip-better-auth-secret-version",
    secret_id=better_auth_secret.id,
    secret_string=auth_secret.result,
)

claude_code_oauth_token_secret = aws.secretsmanager.Secret(
    "paperclip-claude-code-oauth-token-secret", name=f"{_PREFIX}/claude-code-oauth-token"
)
claude_code_oauth_token_secret_version = aws.secretsmanager.SecretVersion(
    "paperclip-claude-code-oauth-token-secret-version",
    secret_id=claude_code_oauth_token_secret.id,
    secret_string=config.claude_code_oauth_token,
)

# Optional: only created when configured, so paperclip isn't forced to carry
# credentials for providers/integrations it isn't using yet.
openai_api_key_secret = None
openai_api_key_secret_version = None
if config.openai_api_key is not None:
    openai_api_key_secret = aws.secretsmanager.Secret(
        "paperclip-openai-api-key-secret", name=f"{_PREFIX}/openai-api-key"
    )
    openai_api_key_secret_version = aws.secretsmanager.SecretVersion(
        "paperclip-openai-api-key-secret-version",
        secret_id=openai_api_key_secret.id,
        secret_string=config.openai_api_key,
    )

github_token_secret = None
github_token_secret_version = None
if config.github_token is not None:
    github_token_secret = aws.secretsmanager.Secret(
        "paperclip-github-token-secret", name=f"{_PREFIX}/github-token"
    )
    github_token_secret_version = aws.secretsmanager.SecretVersion(
        "paperclip-github-token-secret-version",
        secret_id=github_token_secret.id,
        secret_string=config.github_token,
    )
