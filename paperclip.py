from pathlib import Path
import sys

import pulumi

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import company_secrets
from src import compute
from src import database
from src import dns
from src import loadbalancer
from src import secrets
from src import service
from src import storage

pulumi.export("ecrRepositoryUrl", compute.repository.repository_url)
pulumi.export("clusterName", compute.cluster.name)
pulumi.export("serviceName", service.service.name)
pulumi.export("albDnsName", loadbalancer.load_balancer.dns_name)
pulumi.export("efsId", storage.filesystem.id)
pulumi.export("rdsEndpoint", database.instance.endpoint)
pulumi.export("dnsRecord", dns.record.fqdn)

# Company-vault backing secret ARNs (for `remote-import` linking by ARN —
# only exported while the corresponding Pulumi config secret is set).
if secrets.github_token_secret is not None:
    pulumi.export("companyGithubTokenSecretArn", secrets.github_token_secret.arn)
if company_secrets.openrouter_api_key_secret is not None:
    pulumi.export("companyOpenrouterSecretArn", company_secrets.openrouter_api_key_secret.arn)
if company_secrets.aoc_session_secret is not None:
    pulumi.export("companyAocSessionSecretArn", company_secrets.aoc_session_secret.arn)
