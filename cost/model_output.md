
### MVP

#### Production

| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |
|---|---|---|---:|---:|---:|---:|
| Compute: ECS Fargate ARM 10 vCPU / 20 GB avg; EKS 4.5 x m7g.xlarge avg (+50 GB gp3 each) | Fargate ARM $0.03565/vCPU-h, $0.00389/GB-h; m7g.xlarge $0.1819/h | 11 tasks min | 317 | 617 | 250 | 457 |
| EKS control plane (prod) | $0.10/h | 1 | 0 | 73 | 0 | 73 |
| RDS PostgreSQL db.r6g.xlarge Multi-AZ | $0.972/h (RI 1y NU $0.5615/h) | 1 | 710 | 710 | 410 | 410 |
| RDS gp3 storage, Multi-AZ (>=400 GB gives 12k IOPS baseline) | $0.254/GB-mo | 400 GB | 102 | 102 | 102 | 102 |
| RDS backup storage above free allocation | $0.105/GB-mo | 100 GB | 10 | 10 | 10 | 10 |
| ALB public (UI, API, SaaS webhooks), 3 LCU avg | $0.02475/h + $0.0088/LCU-h | 1 | 37 | 37 | 37 | 37 |
| ALB internal (on-prem ingest), 0.5 LCU avg | same | 1 | 21 | 21 | 21 | 21 |
| NAT Gateway x2 + 100 GB processed | $0.05/h + $0.05/GB | 2 | 78 | 78 | 78 | 78 |
| Public IPv4 (2 NAT EIP + 2 ALB) | $0.005/h | 4 | 15 | 15 | 15 | 15 |
| Data transfer out (1,000 GB internet + 20 GB VPN) | $0.09/GB (EST) | 1,020 GB | 92 | 92 | 92 | 92 |
| Site-to-Site VPN (2 tunnels, VGW) | $0.05/h | 1 | 36 | 36 | 36 | 36 |
| SES email notifications (200k/mo) | $0.10/1k (EST) | 200k | 20 | 20 | 20 | 20 |
| EventBridge rules + API destination (AWS alarms -> ingest, ~0.5M/mo) | $1.00/M (EST) | 0.5M | 1 | 1 | 1 | 1 |
| AWS Config org aggregator (existing, read by cmdb-sync) | existing, $0 incremental (A9) | 1 | 0 | 0 | 0 | 0 |
| S3 (60 GB Standard + 1M PUT) | $0.025/GB-mo, $0.0055/1k PUT | 60 GB | 7 | 7 | 7 | 7 |
| CloudWatch (40 GB logs in, 120 GB stored, 100 metrics, 50 alarms, 3 dashboards, Container Insights EST) | $0.55/GB in, $0.033/GB-mo, $0.30/metric, $0.10/alarm | 1 | 100 | 123 | 100 | 123 |
| AWS WAF (1 web ACL, 6 rules, 158M req) | $5/ACL + $1/rule + $0.60/M (EST) | 1 | 106 | 106 | 106 | 106 |
| Secrets Manager (10) + KMS (3 CMKs, ~1M req) | $0.40/secret, $1/key, $0.03/10k req | 1 | 10 | 10 | 10 | 10 |
| Route 53 (1 public zone, 5M queries) | $0.50/zone + $0.40/M | 1 | 2 | 2 | 2 | 2 |
| ECR (20 GB) | $0.10/GB-mo | 20 GB | 2 | 2 | 2 | 2 |
| GuardDuty (incl. runtime + RDS protection) | EST | 1 | 40 | 45 | 40 | 45 |
| CloudTrail (org trail), ACM, Internet Gateway | no charge | 1 | 0 | 0 | 0 | 0 |
| **Subtotal / month** | | | **1,707** | **2,109** | **1,340** | **1,648** |
SUBTOTAL Production {'ecs': 1707, 'eks': 2109, 'ecs_c': 1340, 'eks_c': 1648}

#### Non-production

| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |
|---|---|---|---:|---:|---:|---:|
| Compute: staging 4 vCPU/8 GB 24x7 + dev 2 vCPU/4 GB 264 h; EKS 2 x m7g.xlarge 24x7 + 1 x 264 h | as prod | - | 150 | 324 | 118 | 240 |
| EKS control plane (shared non-prod) | $0.10/h | 1 | 0 | 73 | 0 | 73 |
| RDS staging db.r6g.large Single-AZ | $0.243/h (RI $0.1404/h) | 1 | 177 | 177 | 102 | 102 |
| RDS dev db.t4g.medium Single-AZ | $0.07/h (RI $0.0493/h) | 1 | 51 | 51 | 36 | 36 |
| RDS gp3 storage (200 + 50 GB) | $0.127/GB-mo | 250 GB | 32 | 32 | 32 | 32 |
| ALB public + ALB internal | as prod | 2 | 44 | 44 | 44 | 44 |
| NAT Gateway x1 + 30 GB | $0.05/h + $0.05/GB | 1 | 38 | 38 | 38 | 38 |
| Public IPv4 (1 NAT + 2 ALB) | $0.005/h | 3 | 11 | 11 | 11 | 11 |
| Data transfer out 50 GB | $0.09/GB (EST) | 50 GB | 4 | 4 | 4 | 4 |
| Site-to-Site VPN (non-prod) | $0.05/h | 1 | 36 | 36 | 36 | 36 |
| S3 + SES sandbox + EventBridge | EST | 1 | 3 | 3 | 3 | 3 |
| CloudWatch | EST | 1 | 30 | 40 | 30 | 40 |
| AWS WAF (1 ACL, 6 rules, 5M req) | as prod | 1 | 14 | 14 | 14 | 14 |
| Secrets Manager (10) + KMS (3 CMKs) | as prod | 1 | 8 | 8 | 8 | 8 |
| Route 53 (1 zone) | as prod | 1 | 1 | 1 | 1 | 1 |
| GuardDuty | EST | 1 | 15 | 17 | 15 | 17 |
| **Subtotal / month** | | | **615** | **875** | **493** | **700** |
SUBTOTAL Non-production {'ecs': 615, 'eks': 875, 'ecs_c': 493, 'eks_c': 700}
MVP TOTAL monthly: {'ecs': 2322, 'eks': 2983, 'ecs_c': 1833, 'eks_c': 2348}
MVP TOTAL annual: {'ecs': 27867, 'eks': 35797, 'ecs_c': 21999, 'eks_c': 28181}
MVP FTE monthly (yr1): ecs=4,500 eks=7,050  | TCO monthly 1-yr commit: ecs=6,333 eks=9,398 | TCO annual 1-yr commit: ecs=75,999 eks=112,781 | TCO annual on-demand: ecs=81,867 eks=120,397

### FINAL

#### Production

| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |
|---|---|---|---:|---:|---:|---:|
| Compute: ECS Fargate ARM 23 vCPU / 50 GB avg; EKS 9.5 x m7g.xlarge avg (+50 GB gp3 each) | as MVP | 22 tasks min | 741 | 1,303 | 583 | 964 |
| EKS control plane (prod) | $0.10/h | 1 | 0 | 73 | 0 | 73 |
| RDS PostgreSQL db.r6g.2xlarge Multi-AZ (primary) | $1.944/h (RI $1.1229/h) | 1 | 1,419 | 1,419 | 820 | 820 |
| RDS gp3 storage, Multi-AZ | $0.254/GB-mo | 800 GB | 203 | 203 | 203 | 203 |
| RDS read replica db.r6g.xlarge Single-AZ (reporting) [Final] | $0.486/h (RI $0.2807/h) | 1 | 355 | 355 | 205 | 205 |
| RDS read replica gp3 storage [Final] | $0.127/GB-mo | 800 GB | 102 | 102 | 102 | 102 |
| RDS backup storage above free allocation | $0.105/GB-mo | 300 GB | 32 | 32 | 32 | 32 |
| ElastiCache for Redis OSS cache.m7g.large x2 (primary + replica, Multi-AZ) [Final] | $0.172/h (RI $0.117/h) | 2 | 251 | 251 | 171 | 171 |
| ALB public (5 LCU) + ALB internal (1.5 LCU) | $0.02475/h + $0.0088/LCU-h | 2 | 78 | 78 | 78 | 78 |
| NAT Gateway x3 + 200 GB | $0.05/h + $0.05/GB | 3 | 120 | 120 | 120 | 120 |
| Public IPv4 (3 NAT EIP + 3 ALB) | $0.005/h | 6 | 22 | 22 | 22 | 22 |
| Data transfer out (1,500 GB internet) | $0.09/GB (EST) | 1,500 GB | 135 | 135 | 135 | 135 |
| Direct Connect 1 Gbps dedicated port + 100 GB out [Final] | $0.30/h + $0.02/GB (EST) | 1 | 221 | 221 | 221 | 221 |
| Direct Connect gateway (associates prod, non-prod and DR VGWs) [Final] | no charge | 1 | 0 | 0 | 0 | 0 |
| Site-to-Site VPN on VGW (MVP link, now backup path to DX) | $0.05/h | 1 | 36 | 36 | 36 | 36 |
| SES email notifications (400k/mo) | $0.10/1k (EST) | 400k | 40 | 40 | 40 | 40 |
| EventBridge rules + API destination (~1M/mo) | $1.00/M (EST) | 1M | 2 | 2 | 2 | 2 |
| AWS Config org aggregator (existing) | existing, $0 incremental (A9) | 1 | 0 | 0 | 0 | 0 |
| S3 (2 TB IA migrated attachments, 350 GB Standard, 30 GB Glacier IR archive, 2M PUT) | $0.0138 / $0.025 / $0.005 per GB-mo | 1 | 47 | 47 | 47 | 47 |
| Athena + Glue Data Catalog (archived events) [Final] | $5/TB scanned (EST) | ~1 TB | 5 | 5 | 5 | 5 |
| CloudWatch (120 GB logs in, 360 GB stored, 300 metrics, 150 alarms, 5 dashboards, Container Insights EST) | as MVP | 1 | 258 | 299 | 258 | 299 |
| AWS WAF (1 ACL, 8 rules, 237M req) | as MVP | 1 | 155 | 155 | 155 | 155 |
| Secrets Manager (25) + KMS (6 CMKs) | as MVP | 1 | 22 | 22 | 22 | 22 |
| Route 53 (public + private zone, 10M queries, 2 health checks) | $0.50/zone, $0.40/M, $0.50/check | 1 | 6 | 6 | 6 | 6 |
| ECR (40 GB) | $0.10/GB-mo | 40 GB | 4 | 4 | 4 | 4 |
| GuardDuty | EST | 1 | 80 | 90 | 80 | 90 |
| CloudTrail, ACM, Internet Gateway | no charge | 1 | 0 | 0 | 0 | 0 |
| **Subtotal / month** | | | **4,333** | **5,020** | **3,346** | **3,851** |
SUBTOTAL Production {'ecs': 4333, 'eks': 5020, 'ecs_c': 3346, 'eks_c': 3851}

#### DR pilot light (ca-west-1)

| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |
|---|---|---|---:|---:|---:|---:|
| DR compute: ECS services at desired=0; EKS warm cluster 2 x m7g.large system nodes | $0.091/h | 0 / 2 | 0 | 138 | 0 | 102 |
| DR EKS control plane (warm) | $0.10/h | 1 | 0 | 73 | 0 | 73 |
| DR RDS cross-region read replica db.r6g.xlarge Single-AZ | $0.486/h (RI $0.374/h) | 1 | 355 | 355 | 273 | 273 |
| DR RDS replica gp3 storage (assumed = ca-central-1, verify) | $0.127/GB-mo | 800 GB | 102 | 102 | 102 | 102 |
| DR cross-region automated backup replication (PITR in ca-west-1) | $0.105/GB-mo (verify) | 600 GB | 63 | 63 | 63 | 63 |
| Inter-region transfer (WAL, backups, S3 CRR) | $0.02/GB | 300 GB | 6 | 6 | 6 | 6 |
| DR ALB public + internal (pre-created, idle) | $0.02475/h | 2 | 36 | 36 | 36 | 36 |
| DR NAT Gateway x1 + Public IPv4 x3 | $0.05/h + $0.005/h | 1 | 47 | 47 | 47 | 47 |
| DR Site-to-Site VPN (on-prem to ca-west-1) | $0.05/h | 1 | 36 | 36 | 36 | 36 |
| DR S3 replica (2.1 TB IA via CRR) | $0.0138/GB-mo (verify) | 2,100 GB | 29 | 29 | 29 | 29 |
| DR WAF ACL (idle), Secrets replicas (25), KMS multi-Region replicas (3), ECR replica (40 GB) | as prod | 1 | 30 | 30 | 30 | 30 |
| DR CloudWatch + GuardDuty | EST | 1 | 25 | 30 | 25 | 30 |
| **Subtotal / month** | | | **729** | **946** | **648** | **828** |
SUBTOTAL DR pilot light (ca-west-1) {'ecs': 729, 'eks': 946, 'ecs_c': 648, 'eks_c': 828}

#### Non-production

| Line item | Unit price (source: AWS Price List API unless EST) | Qty | ECS on-demand | EKS on-demand | ECS 1-yr | EKS 1-yr |
|---|---|---|---:|---:|---:|---:|
| Compute: staging 10 vCPU/22 GB 24x7 + dev 4 vCPU/8 GB 264 h; EKS 4 x m7g.xlarge 24x7 + 1 x 264 h | as prod | - | 369 | 598 | 290 | 443 |
| EKS control plane (shared non-prod) | $0.10/h | 1 | 0 | 73 | 0 | 73 |
| RDS staging db.r6g.xlarge Single-AZ (full-history migration rehearsal) | $0.486/h (RI $0.2807/h) | 1 | 355 | 355 | 205 | 205 |
| RDS dev db.t4g.large Single-AZ | $0.141/h (RI $0.0986/h) | 1 | 103 | 103 | 72 | 72 |
| RDS gp3 storage (800 + 100 GB) | $0.127/GB-mo | 900 GB | 114 | 114 | 114 | 114 |
| ElastiCache for Redis OSS cache.t4g.medium x1 (shared non-prod) [Final] | $0.07/h (RI $0.048/h) | 1 | 51 | 51 | 35 | 35 |
| ALB public + ALB internal | as prod | 2 | 44 | 44 | 44 | 44 |
| NAT Gateway x1 + 30 GB | $0.05/h + $0.05/GB | 1 | 38 | 38 | 38 | 38 |
| Public IPv4 (1 NAT + 2 ALB) | $0.005/h | 3 | 11 | 11 | 11 | 11 |
| Site-to-Site VPN (non-prod; VGW also associated to DX gateway) | $0.05/h | 1 | 36 | 36 | 36 | 36 |
| Data transfer out 80 GB | $0.09/GB (EST) | 80 GB | 7 | 7 | 7 | 7 |
| S3 (200 GB attachment sample) + SES + EventBridge | $0.025/GB-mo | 200 GB | 7 | 7 | 7 | 7 |
| CloudWatch | EST | 1 | 50 | 65 | 50 | 65 |
| AWS WAF (1 ACL, 8 rules, 8M req) | as prod | 1 | 18 | 18 | 18 | 18 |
| Secrets Manager (25) + KMS (4 CMKs) | as prod | 1 | 16 | 16 | 16 | 16 |
| Route 53 (1 zone) | as prod | 1 | 1 | 1 | 1 | 1 |
| GuardDuty | EST | 1 | 25 | 28 | 25 | 28 |
| **Subtotal / month** | | | **1,244** | **1,565** | **969** | **1,213** |
SUBTOTAL Non-production {'ecs': 1244, 'eks': 1565, 'ecs_c': 969, 'eks_c': 1213}
FINAL TOTAL monthly: {'ecs': 6307, 'eks': 7531, 'ecs_c': 4962, 'eks_c': 5892}
FINAL TOTAL annual: {'ecs': 75680, 'eks': 90370, 'ecs_c': 59550, 'eks_c': 70704}
FINAL FTE monthly (yr1): ecs=5,550 eks=11,850  | TCO monthly 1-yr commit: ecs=10,512 eks=17,742 | TCO annual 1-yr commit: ecs=126,150 eks=212,904 | TCO annual on-demand: ecs=142,280 eks=232,570
Migration runner monthly: {'ecs': 127, 'eks': 137, 'ecs_c': 100, 'eks_c': 101} 6-month total: {'ecs': 761, 'eks': 823, 'ecs_c': 599, 'eks_c': 609}
