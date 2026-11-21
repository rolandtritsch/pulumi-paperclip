import pulumi_aws as aws
import pulumi_random as random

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
