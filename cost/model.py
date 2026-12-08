"""Cost model for the Helix replacement. Every line = unit price x quantity.
Prices: AWS Price List API, ca-central-1 (CAN1) / ca-west-1 (CAN2), pulled 2026-12-07, USD.
Lines tagged EST are estimates (not pulled from the Price List API) and must be verified.
Run: python cost/model.py  -> prints markdown tables used in deliverables 7 and 8."""
H = 730  # hours per month

P = dict(  # unit prices, USD
    fg_vcpu=0.03565, fg_gb=0.00389, fg_vcpu_sp=0.02807, fg_gb_sp=0.00306,      # Fargate Linux/ARM, Compute SP 1yr NU
    eks_cp=0.10,                                                               # EKS standard support, per cluster-hour
    m7g_xl=0.1819, m7g_xl_sp=0.133, m7g_l=0.091, m7g_l_sp=0.0665,              # EC2 Linux, Compute SP 1yr NU
    ebs_gp3=0.088,
    r6g_xl_maz=0.972, r6g_xl_maz_ri=0.5615, r6g_2xl_maz=1.944, r6g_2xl_maz_ri=1.1229,
    r6g_xl=0.486, r6g_xl_ri=0.2807, r6g_l=0.243, r6g_l_ri=0.1404,
    t4g_m=0.07, t4g_m_ri=0.0493, t4g_l=0.141, t4g_l_ri=0.0986,
    r6g_xl_caw1=0.486, r6g_xl_caw1_ri=0.374,                                   # ca-west-1
    rds_gp3=0.127, rds_gp3_maz=0.254, rds_backup=0.105,
    redis_m7g_l=0.172, redis_m7g_l_ri=0.117, redis_t4g_m=0.07, redis_t4g_m_ri=0.048,
    alb_h=0.02475, lcu=0.0088, nat_h=0.05, nat_gb=0.05, ipv4_h=0.005,
    vpn_h=0.05, tgw_att_h=0.06, tgw_gb=0.02, dx_1g_h=0.30, dx_out_gb=0.02,      # dx_out_gb EST
    inter_region_gb=0.02, dto_gb=0.09,                                          # dto_gb EST (first 10 TB tier)
    s3_std=0.025, s3_ia=0.0138, s3_gir=0.005, s3_put_k=0.0055,
    cw_log_gb=0.55, cw_log_store=0.033, cw_metric=0.30, cw_alarm=0.10, cw_dash=3.0,  # cw_dash EST
    waf_acl=5.0, waf_rule=1.0, waf_mreq=0.60,                                   # waf_acl/rule EST (global list price)
    ses_k=0.10, eb_m=1.00,                                                     # ses_k, eb_m EST
    secret=0.40, kms_key=1.0, r53_zone=0.50, r53_mq=0.40, r53_hc=0.50, ecr_gb=0.10,  # r53_zone EST
)


def line(name, unit, qty, ecs, eks=None, ecs_c=None, eks_c=None):
    ecs_c = ecs if ecs_c is None else ecs_c
    if eks is None:
        eks, eks_c = ecs, (ecs_c if eks_c is None else eks_c)
    return dict(name=name, unit=unit, qty=qty, ecs=ecs, eks=eks, ecs_c=ecs_c, eks_c=eks if eks_c is None else eks_c)


def fargate_hours(vcpu_h, gb_h):
    return (vcpu_h * P['fg_vcpu'] + gb_h * P['fg_gb'], vcpu_h * P['fg_vcpu_sp'] + gb_h * P['fg_gb_sp'])


def fargate(vcpu, gb):
    return fargate_hours(vcpu * H, gb * H)


def nodes(node_hours, price, sp, ebs_gb=50):
    ebs = node_hours / H * ebs_gb * P['ebs_gp3']
    return node_hours * price + ebs, node_hours * sp + ebs


def alb(lcu):
    return H * P['alb_h'] + lcu * H * P['lcu']


def cw(logs_gb, stored_gb, metrics, alarms, dashboards, insights):
    return (logs_gb * P['cw_log_gb'] + stored_gb * P['cw_log_store'] + metrics * P['cw_metric']
            + alarms * P['cw_alarm'] + dashboards * P['cw_dash'] + insights)


def mvp_prod():
    f, fc = fargate(10, 20)
    k, kc = nodes(4.5 * H, P['m7g_xl'], P['m7g_xl_sp'])
    cw_ecs = cw(40, 120, 100, 50, 3, 30)
    return [
        line("Compute: ECS Fargate ARM 10 vCPU / 20 GB avg; EKS 4.5 x m7g.xlarge avg (+50 GB gp3 each)", "Fargate ARM $0.03565/vCPU-h, $0.00389/GB-h; m7g.xlarge $0.1819/h", "11 tasks min", f, k, fc, kc),
        line("EKS control plane (prod)", "$0.10/h", 1, 0, H * P['eks_cp']),
        line("RDS PostgreSQL db.r6g.xlarge Multi-AZ", "$0.972/h (RI 1y NU $0.5615/h)", 1, P['r6g_xl_maz'] * H, None, P['r6g_xl_maz_ri'] * H),
        line("RDS gp3 storage, Multi-AZ (>=400 GB gives 12k IOPS baseline)", "$0.254/GB-mo", "400 GB", 400 * P['rds_gp3_maz']),
        line("RDS backup storage above free allocation", "$0.105/GB-mo", "100 GB", 100 * P['rds_backup']),
        line("ALB public (UI, API, SaaS webhooks), 3 LCU avg", "$0.02475/h + $0.0088/LCU-h", 1, alb(3)),
        line("ALB internal (on-prem ingest), 0.5 LCU avg", "same", 1, alb(0.5)),
        line("NAT Gateway x2 + 100 GB processed", "$0.05/h + $0.05/GB", 2, 2 * H * P['nat_h'] + 100 * P['nat_gb']),
        line("Public IPv4 (2 NAT EIP + 2 ALB)", "$0.005/h", 4, 4 * H * P['ipv4_h']),
        line("Data transfer out (1,000 GB internet + 20 GB VPN)", "$0.09/GB (EST)", "1,020 GB", 1020 * P['dto_gb']),
        line("Site-to-Site VPN (2 tunnels, VGW)", "$0.05/h", 1, H * P['vpn_h']),
        line("SES email notifications (200k/mo)", "$0.10/1k (EST)", "200k", 200 * P['ses_k']),
        line("EventBridge rules + API destination (AWS alarms -> ingest, ~0.5M/mo)", "$1.00/M (EST)", "0.5M", 0.5 * P['eb_m'] + 0.5),
        line("AWS Config org aggregator (existing, read by cmdb-sync)", "existing, $0 incremental (A9)", 1, 0),
        line("S3 (60 GB Standard + 1M PUT)", "$0.025/GB-mo, $0.0055/1k PUT", "60 GB", 60 * P['s3_std'] + 1000 * P['s3_put_k']),
        line("CloudWatch (40 GB logs in, 120 GB stored, 100 metrics, 50 alarms, 3 dashboards, Container Insights EST)", "$0.55/GB in, $0.033/GB-mo, $0.30/metric, $0.10/alarm", 1,
             cw_ecs, cw_ecs + 15 * P['cw_log_gb'] + 15),
        line("AWS WAF (1 web ACL, 6 rules, 158M req)", "$5/ACL + $1/rule + $0.60/M (EST)", 1, P['waf_acl'] + 6 * P['waf_rule'] + 158 * P['waf_mreq']),
        line("Secrets Manager (10) + KMS (3 CMKs, ~1M req)", "$0.40/secret, $1/key, $0.03/10k req", 1, 10 * P['secret'] + 0.5 + 3 * P['kms_key'] + 3),
        line("Route 53 (1 public zone, 5M queries)", "$0.50/zone + $0.40/M", 1, P['r53_zone'] + 5 * P['r53_mq']),
        line("ECR (20 GB)", "$0.10/GB-mo", "20 GB", 20 * P['ecr_gb']),
        line("GuardDuty (incl. runtime + RDS protection)", "EST", 1, 40, 45),
        line("CloudTrail (org trail), ACM, Internet Gateway", "no charge", 1, 0),
    ]


def mvp_nonprod():
    f, fc = fargate_hours(4 * H + 2 * 264, 8 * H + 4 * 264)
    k, kc = nodes(2 * H + 264, P['m7g_xl'], P['m7g_xl_sp'])
    return [
        line("Compute: staging 4 vCPU/8 GB 24x7 + dev 2 vCPU/4 GB 264 h; EKS 2 x m7g.xlarge 24x7 + 1 x 264 h", "as prod", "-", f, k, fc, kc),
        line("EKS control plane (shared non-prod)", "$0.10/h", 1, 0, H * P['eks_cp']),
        line("RDS staging db.r6g.large Single-AZ", "$0.243/h (RI $0.1404/h)", 1, P['r6g_l'] * H, None, P['r6g_l_ri'] * H),
        line("RDS dev db.t4g.medium Single-AZ", "$0.07/h (RI $0.0493/h)", 1, P['t4g_m'] * H, None, P['t4g_m_ri'] * H),
        line("RDS gp3 storage (200 + 50 GB)", "$0.127/GB-mo", "250 GB", 250 * P['rds_gp3']),
        line("ALB public + ALB internal", "as prod", 2, alb(1) + alb(0.2)),
        line("NAT Gateway x1 + 30 GB", "$0.05/h + $0.05/GB", 1, H * P['nat_h'] + 30 * P['nat_gb']),
        line("Public IPv4 (1 NAT + 2 ALB)", "$0.005/h", 3, 3 * H * P['ipv4_h']),
        line("Data transfer out 50 GB", "$0.09/GB (EST)", "50 GB", 50 * P['dto_gb']),
        line("Site-to-Site VPN (non-prod)", "$0.05/h", 1, H * P['vpn_h']),
        line("S3 + SES sandbox + EventBridge", "EST", 1, 3),
        line("CloudWatch", "EST", 1, 30, 40),
        line("AWS WAF (1 ACL, 6 rules, 5M req)", "as prod", 1, P['waf_acl'] + 6 * P['waf_rule'] + 5 * P['waf_mreq']),
        line("Secrets Manager (10) + KMS (3 CMKs)", "as prod", 1, 10 * P['secret'] + 0.5 + 3 * P['kms_key'] + 1),
        line("Route 53 (1 zone)", "as prod", 1, P['r53_zone'] + 0.5),
        line("GuardDuty", "EST", 1, 15, 17),
    ]


def final_prod():
    f, fc = fargate(23, 50)
    k, kc = nodes(9.5 * H, P['m7g_xl'], P['m7g_xl_sp'])
    cw_ecs = cw(120, 360, 300, 150, 5, 60)
    return [
        line("Compute: ECS Fargate ARM 23 vCPU / 50 GB avg; EKS 9.5 x m7g.xlarge avg (+50 GB gp3 each)", "as MVP", "22 tasks min", f, k, fc, kc),
        line("EKS control plane (prod)", "$0.10/h", 1, 0, H * P['eks_cp']),
        line("RDS PostgreSQL db.r6g.2xlarge Multi-AZ (primary)", "$1.944/h (RI $1.1229/h)", 1, P['r6g_2xl_maz'] * H, None, P['r6g_2xl_maz_ri'] * H),
        line("RDS gp3 storage, Multi-AZ", "$0.254/GB-mo", "800 GB", 800 * P['rds_gp3_maz']),
        line("RDS read replica db.r6g.xlarge Single-AZ (reporting) [Final]", "$0.486/h (RI $0.2807/h)", 1, P['r6g_xl'] * H, None, P['r6g_xl_ri'] * H),
        line("RDS read replica gp3 storage [Final]", "$0.127/GB-mo", "800 GB", 800 * P['rds_gp3']),
        line("RDS backup storage above free allocation", "$0.105/GB-mo", "300 GB", 300 * P['rds_backup']),
        line("ElastiCache for Redis OSS cache.m7g.large x2 (primary + replica, Multi-AZ) [Final]", "$0.172/h (RI $0.117/h)", 2, 2 * H * P['redis_m7g_l'], None, 2 * H * P['redis_m7g_l_ri']),
        line("ALB public (5 LCU) + ALB internal (1.5 LCU)", "$0.02475/h + $0.0088/LCU-h", 2, alb(5) + alb(1.5)),
        line("NAT Gateway x3 + 200 GB", "$0.05/h + $0.05/GB", 3, 3 * H * P['nat_h'] + 200 * P['nat_gb']),
        line("Public IPv4 (3 NAT EIP + 3 ALB)", "$0.005/h", 6, 6 * H * P['ipv4_h']),
        line("Data transfer out (1,500 GB internet)", "$0.09/GB (EST)", "1,500 GB", 1500 * P['dto_gb']),
        line("Direct Connect 1 Gbps dedicated port + 100 GB out [Final]", "$0.30/h + $0.02/GB (EST)", 1, H * P['dx_1g_h'] + 100 * P['dx_out_gb']),
        line("Direct Connect gateway (associates prod, non-prod and DR VGWs) [Final]", "no charge", 1, 0),
        line("Site-to-Site VPN on VGW (MVP link, now backup path to DX)", "$0.05/h", 1, H * P['vpn_h']),
        line("SES email notifications (400k/mo)", "$0.10/1k (EST)", "400k", 400 * P['ses_k']),
        line("EventBridge rules + API destination (~1M/mo)", "$1.00/M (EST)", "1M", 1 * P['eb_m'] + 0.5),
        line("AWS Config org aggregator (existing)", "existing, $0 incremental (A9)", 1, 0),
        line("S3 (2 TB IA migrated attachments, 350 GB Standard, 30 GB Glacier IR archive, 2M PUT)", "$0.0138 / $0.025 / $0.005 per GB-mo", 1,
             2000 * P['s3_ia'] + 350 * P['s3_std'] + 30 * P['s3_gir'] + 2000 * P['s3_put_k']),
        line("Athena + Glue Data Catalog (archived events) [Final]", "$5/TB scanned (EST)", "~1 TB", 5),
        line("CloudWatch (120 GB logs in, 360 GB stored, 300 metrics, 150 alarms, 5 dashboards, Container Insights EST)", "as MVP", 1,
             cw_ecs, cw_ecs + 30 * P['cw_log_gb'] + 25),
        line("AWS WAF (1 ACL, 8 rules, 237M req)", "as MVP", 1, P['waf_acl'] + 8 * P['waf_rule'] + 237 * P['waf_mreq']),
        line("Secrets Manager (25) + KMS (6 CMKs)", "as MVP", 1, 25 * P['secret'] + 1 + 6 * P['kms_key'] + 5),
        line("Route 53 (public + private zone, 10M queries, 2 health checks)", "$0.50/zone, $0.40/M, $0.50/check", 1, 2 * P['r53_zone'] + 10 * P['r53_mq'] + 2 * P['r53_hc']),
        line("ECR (40 GB)", "$0.10/GB-mo", "40 GB", 40 * P['ecr_gb']),
        line("GuardDuty", "EST", 1, 80, 90),
        line("CloudTrail, ACM, Internet Gateway", "no charge", 1, 0),
    ]


def final_dr():
    k, kc = nodes(2 * H, P['m7g_l'], P['m7g_l_sp'], 30)
    return [
        line("DR compute: ECS services at desired=0; EKS warm cluster 2 x m7g.large system nodes", "$0.091/h", "0 / 2", 0, k, 0, kc),
        line("DR EKS control plane (warm)", "$0.10/h", 1, 0, H * P['eks_cp']),
        line("DR RDS cross-region read replica db.r6g.xlarge Single-AZ", "$0.486/h (RI $0.374/h)", 1, P['r6g_xl_caw1'] * H, None, P['r6g_xl_caw1_ri'] * H),
        line("DR RDS replica gp3 storage (assumed = ca-central-1, verify)", "$0.127/GB-mo", "800 GB", 800 * P['rds_gp3']),
        line("DR cross-region automated backup replication (PITR in ca-west-1)", "$0.105/GB-mo (verify)", "600 GB", 600 * P['rds_backup']),
        line("Inter-region transfer (WAL, backups, S3 CRR)", "$0.02/GB", "300 GB", 300 * P['inter_region_gb']),
        line("DR ALB public + internal (pre-created, idle)", "$0.02475/h", 2, 2 * H * P['alb_h']),
        line("DR NAT Gateway x1 + Public IPv4 x3", "$0.05/h + $0.005/h", 1, H * P['nat_h'] + 3 * H * P['ipv4_h']),
        line("DR Site-to-Site VPN (on-prem to ca-west-1)", "$0.05/h", 1, H * P['vpn_h']),
        line("DR S3 replica (2.1 TB IA via CRR)", "$0.0138/GB-mo (verify)", "2,100 GB", 2100 * P['s3_ia']),
        line("DR WAF ACL (idle), Secrets replicas (25), KMS multi-Region replicas (3), ECR replica (40 GB)", "as prod", 1, P['waf_acl'] + 8 * P['waf_rule'] + 25 * P['secret'] + 3 * P['kms_key'] + 4),
        line("DR CloudWatch + GuardDuty", "EST", 1, 25, 30),
    ]


def final_nonprod():
    f, fc = fargate_hours(10 * H + 4 * 264, 22 * H + 8 * 264)
    k, kc = nodes(4 * H + 264, P['m7g_xl'], P['m7g_xl_sp'])
    return [
        line("Compute: staging 10 vCPU/22 GB 24x7 + dev 4 vCPU/8 GB 264 h; EKS 4 x m7g.xlarge 24x7 + 1 x 264 h", "as prod", "-", f, k, fc, kc),
        line("EKS control plane (shared non-prod)", "$0.10/h", 1, 0, H * P['eks_cp']),
        line("RDS staging db.r6g.xlarge Single-AZ (full-history migration rehearsal)", "$0.486/h (RI $0.2807/h)", 1, P['r6g_xl'] * H, None, P['r6g_xl_ri'] * H),
        line("RDS dev db.t4g.large Single-AZ", "$0.141/h (RI $0.0986/h)", 1, P['t4g_l'] * H, None, P['t4g_l_ri'] * H),
        line("RDS gp3 storage (800 + 100 GB)", "$0.127/GB-mo", "900 GB", 900 * P['rds_gp3']),
        line("ElastiCache for Redis OSS cache.t4g.medium x1 (shared non-prod) [Final]", "$0.07/h (RI $0.048/h)", 1, H * P['redis_t4g_m'], None, H * P['redis_t4g_m_ri']),
        line("ALB public + ALB internal", "as prod", 2, alb(1) + alb(0.2)),
        line("NAT Gateway x1 + 30 GB", "$0.05/h + $0.05/GB", 1, H * P['nat_h'] + 30 * P['nat_gb']),
        line("Public IPv4 (1 NAT + 2 ALB)", "$0.005/h", 3, 3 * H * P['ipv4_h']),
        line("Site-to-Site VPN (non-prod; VGW also associated to DX gateway)", "$0.05/h", 1, H * P['vpn_h']),
        line("Data transfer out 80 GB", "$0.09/GB (EST)", "80 GB", 80 * P['dto_gb']),
        line("S3 (200 GB attachment sample) + SES + EventBridge", "$0.025/GB-mo", "200 GB", 200 * P['s3_std'] + 2),
        line("CloudWatch", "EST", 1, 50, 65),
        line("AWS WAF (1 ACL, 8 rules, 8M req)", "as prod", 1, P['waf_acl'] + 8 * P['waf_rule'] + 8 * P['waf_mreq']),
        line("Secrets Manager (25) + KMS (4 CMKs)", "as prod", 1, 25 * P['secret'] + 0.5 + 4 * P['kms_key'] + 1),
        line("Route 53 (1 zone)", "as prod", 1, P['r53_zone'] + 0.5),
        line("GuardDuty", "EST", 1, 25, 28),
    ]


def migration_runner():
    f, fc = fargate(4, 8)
    k, kc = nodes(H, P['m7g_xl'], P['m7g_xl_sp'])
    return line("Time-boxed Helix history migration runner, 6 months", "4 vCPU/8 GB Fargate; +1 m7g.xlarge", "6 mo", f, k, fc, kc)


KEYS = ('ecs', 'eks', 'ecs_c', 'eks_c')

FTE_MONTHLY = 15000  # A10: loaded cost of one platform FTE, USD/month (placeholder: replace with your figure)
FTE = {  # platform-maintenance FTE fractions (activity breakdown in deliverables 7/8)
    'MVP': dict(ecs=0.25, eks=0.47, ecs_ramp=0.05),
    'FINAL': dict(ecs=0.37, eks=0.79, ecs_ramp=0.0),
}


def table(title, rows):
    out = [f"\n#### {title}\n",
           "| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |",
           "|---|---|---|---:|---:|---:|---:|"]
    t = dict.fromkeys(KEYS, 0.0)
    for r in rows:
        out.append(f"| {r['name']} | {r['unit']} | {r['qty']} | " + " | ".join(f"{r[k]:,.0f}" for k in KEYS) + " |")
        for k in KEYS:
            t[k] += r[k]
    out.append("| **Subtotal / month** | | | " + " | ".join(f"**{t[k]:,.0f}**" for k in KEYS) + " |")
    return "\n".join(out), t


if __name__ == "__main__":
    phases = (("MVP", [("Production", mvp_prod()), ("Non-production", mvp_nonprod())]),
              ("FINAL", [("Production", final_prod()), ("DR pilot light (ca-west-1)", final_dr()), ("Non-production", final_nonprod())]))
    for phase, groups in phases:
        print(f"\n### {phase}")
        tot = dict.fromkeys(KEYS, 0.0)
        for title, rows in groups:
            s, t = table(title, rows)
            print(s)
            print("SUBTOTAL", title, {k: round(v) for k, v in t.items()})
            for k in KEYS:
                tot[k] += t[k]
        print(f"{phase} TOTAL monthly:", {k: round(v) for k, v in tot.items()})
        print(f"{phase} TOTAL annual:", {k: round(v * 12) for k, v in tot.items()})
        f = FTE[phase]
        fe, fk = (f['ecs'] + f['ecs_ramp']) * FTE_MONTHLY, f['eks'] * FTE_MONTHLY
        print(f"{phase} FTE monthly (yr1): ecs={fe:,.0f} eks={fk:,.0f}  | TCO monthly 1-yr commit: ecs={tot['ecs_c'] + fe:,.0f} eks={tot['eks_c'] + fk:,.0f}"
              f" | TCO annual 1-yr commit: ecs={(tot['ecs_c'] + fe) * 12:,.0f} eks={(tot['eks_c'] + fk) * 12:,.0f}"
              f" | TCO annual on-demand: ecs={(tot['ecs'] + fe) * 12:,.0f} eks={(tot['eks'] + fk) * 12:,.0f}")
    m = migration_runner()
    print("Migration runner monthly:", {k: round(m[k]) for k in KEYS}, "6-month total:", {k: round(m[k] * 6) for k in KEYS})
