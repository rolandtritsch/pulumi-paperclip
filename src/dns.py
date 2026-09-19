import pulumi_aws as aws

from . import config
from . import loadbalancer

_zone = aws.route53.get_zone(name=config.zone_name)

record = aws.route53.Record(
    "paperclip-dns-record",
    zone_id=_zone.zone_id,
    name=config.hostname,
    type="A",
    aliases=[{
        "name": loadbalancer.load_balancer.dns_name,
        "zone_id": loadbalancer.load_balancer.zone_id,
        "evaluate_target_health": True,
    }],
)
