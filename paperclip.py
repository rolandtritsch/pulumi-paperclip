from pathlib import Path
import sys

import pulumi

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import compute
from src import database
from src import dns
from src import loadbalancer
from src import service
from src import storage

pulumi.export("ecrRepositoryUrl", compute.repository.repository_url)
pulumi.export("clusterName", compute.cluster.name)
pulumi.export("serviceName", service.service.name)
pulumi.export("albDnsName", loadbalancer.load_balancer.dns_name)
pulumi.export("efsId", storage.filesystem.id)
pulumi.export("rdsEndpoint", database.instance.endpoint)
pulumi.export("dnsRecord", dns.record.fqdn)
