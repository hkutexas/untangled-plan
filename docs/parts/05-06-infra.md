## 5. AWS infrastructure diagram: MVP

Editable draw.io with official AWS Architecture Icons: `diagrams/infra-mvp.drawio`. Mermaid can't render AWS icons, so the Mermaid version names the service and size on every node. The draw.io file is the presentation copy.

```mermaid
---
title: Helix replacement - AWS infrastructure (MVP, ca-central-1)
---
flowchart LR
  USERS["Users: 2,000 concurrent / 10,000 named"]
  IDP["Corporate IdP (SAML/OIDC)"]
  SAAS["SaaS webhook sources"]
  subgraph DC["Corporate data center"]
    MON["On-prem monitoring"] --> COL["Event collectors (disk spool)"] --> CGW["Customer gateway"]
    HX["BMC Helix exports / Discovery feed"]
    VC["vCenter / SCCM APIs"]
  end
  subgraph AWS["AWS Cloud"]
    R53["Route 53 public hosted zone"]
    ACM["ACM certificates"]
    subgraph REG["Region ca-central-1 - prod account"]
      WAF["AWS WAF web ACL (6 rules)"]
      VPN["Site-to-Site VPN (2 tunnels)"]
      subgraph VPC["Prod VPC 10.40.0.0/16"]
        IGW["Internet gateway"]
        S3GW["S3 gateway endpoint"]
        VGW["Virtual private gateway"]
        subgraph AZA["AZ ca-central-1a"]
          PUBA["Public subnet: ALB public, ALB internal, NAT gateway"]
          APPA["Private app subnet: Fargate tasks web-api x2, ingest-api, event-processor, dispatcher, cmdb-sync"]
          DATAA[("RDS PostgreSQL 17 db.r6g.xlarge Multi-AZ primary, gp3 400 GB")]
        end
        subgraph AZB["AZ ca-central-1b"]
          PUBB["Public subnet: NAT gateway"]
          APPB["Private app subnet: Fargate tasks web-api x2, ingest-api, event-processor, dispatcher"]
          DATAB[("RDS Multi-AZ standby (sync)")]
        end
      end
      REGSVC["ECS (Fargate ARM64) | EKS (variant only) | ECR | S3 | Secrets Manager | KMS | CloudWatch | CloudTrail | GuardDuty | SES | EventBridge | AWS Config aggregator (existing)"]
    end
    subgraph NP["Non-prod account (dev + staging)"]
      NPS["2 AZ, NAT x1, ALB public + internal, ECS Fargate, RDS db.r6g.large (staging) + db.t4g.medium (dev), VPN, WAF, Secrets/KMS, CloudWatch/GuardDuty, Route 53 zone, S3/SES/EventBridge, EKS (variant only)"]
    end
  end
  USERS -- DNS --> R53
  USERS -- HTTPS --> WAF --> PUBA
  USERS -. SSO .-> IDP
  SAAS --> WAF
  PUBA --> APPA
  PUBA --> APPB
  CGW -- IPsec --> VPN --> VGW --> PUBA
  APPA -- "SQL (pooled)" --> DATAA
  APPB --> DATAA
  DATAA -. sync .-> DATAB
  PUBA --> IGW
  APPA --> S3GW
```

**Caption: what this proves.** The MVP runs on one Multi-AZ RDS PostgreSQL instance and stateless Fargate services spread over 2 AZs. There is no broker, search cluster or Redis. On-prem events arrive over Site-to-Site VPN at an internal ALB, and the composite infrastructure availability (~99.9 %, see rationale 7) leaves headroom against the 99.5 % target. Every icon maps one-to-one to a line in deliverable 7, and the reverse.

### 5.1 Rebuild recipe (if you'd rather draw it by hand in diagrams.net)

1. More Shapes → enable **AWS 2025/AWS19 (aws4)** and **AWS Architecture Groups**.
2. Groups, outer to inner, all under one container per level so they move together: **AWS Cloud** (`group_aws_cloud_alt`) → **Region** (`group_region`, "Region ca-central-1 (prod account)") → **VPC** (`group_vpc2`, 10.40.0.0/16) → **Availability Zone** (dashed blue rectangle) ×2 → **Public subnet** (`group_public_subnet`) / **Private subnet** (`group_private_subnet`) ×2 per AZ (app /20, data /24). Then **Corporate data center** (`group_corporate_data_center`), and an **AWS Account** group (`group_account`) for non-prod.
3. Icons (draw.io shape name → label):
   * Networking: `route_53` (Route 53 public zone), `internet_gateway`, `nat_gateway` ×2, `application_load_balancer` ×2 (ALB public, ALB internal), `vpn_gateway` (VGW), `site_to_site_vpn`, `customer_gateway`, `endpoints` (S3 gateway endpoint).
   * Compute: `fargate` (one per task: web-api, ingest-api, event-processor, dispatcher, cmdb-sync), `ecs`, `eks` (variant), `ecr`.
   * Database / storage: `rds` (primary db.r6g.xlarge, standby), `s3`.
   * Security: `waf`, `certificate_manager_3`, `secrets_manager`, `key_management_service`, `guardduty`.
   * Management / integration: `cloudwatch_2`, `cloudtrail`, `config`, `eventbridge`, `simple_email_service`.
4. Flow left → right: Users / IdP / SaaS → WAF → ALB public → Fargate tasks → RDS. Data center → CGW → VPN → VGW → ALB internal → ingest-api.
5. Put labels under icons (or to the right when an edge leaves downward) and route connectors orthogonally around labels.

## 6. AWS infrastructure diagram: Final product, including DR

Editable draw.io: `diagrams/infra-final.drawio`. It is the MVP drawing plus red, dashed, FINAL-badged additions: AZ ca-central-1d, Redis, the reporting replica, Direct Connect, the new Fargate services, Athena/Glue, and the DR region.

```mermaid
---
title: Helix replacement - AWS infrastructure (FINAL; red dashed = final-only)
---
flowchart LR
  classDef final stroke:#C00000,stroke-width:2px,stroke-dasharray:5 3,color:#C00000,fill:#FFF2CC
  USERS["Users: 2,000 concurrent / 10,000 named"]
  IDP["Corporate IdP (SAML/OIDC)"]
  SAAS["SaaS webhook sources"]
  subgraph DC["Corporate data center"]
    MON["On-prem monitoring"] --> COL["Event collectors (disk spool)"] --> CGW["Customer gateway"]
    HX["BMC Helix exports / history"]
    VC["vCenter / SCCM APIs"]
    SCAN["Discovery scanners (Infra Ops) FINAL"]:::final
    DXR["DX router @ Equinix TR2 FINAL"]:::final
  end
  subgraph AWS["AWS Cloud"]
    R53["Route 53 public + private zone, failover health checks"]
    ACM["ACM certificates"]
    subgraph REG["Region ca-central-1 - prod account"]
      WAF["AWS WAF web ACL (8 rules)"]
      VPN["Site-to-Site VPN (backup to DX)"]
      DX["Direct Connect 1 Gbps + DX gateway FINAL"]:::final
      subgraph VPC["Prod VPC 10.40.0.0/16"]
        IGW["Internet gateway"]
        S3GW["S3 gateway endpoint"]
        VGW["Virtual private gateway"]
        subgraph AZA["AZ ca-central-1a"]
          PUBA["Public: ALB public, ALB internal, NAT gateway"]
          APPA["App: web-api, ingest-api, event-processor, dispatcher, cmdb-sync<br/>+ discovery-recon, workflow-engine, reporting-svc, archiver, migration-runner (FINAL)"]
          DATAA[("RDS PostgreSQL 17 db.r6g.2xlarge Multi-AZ primary, gp3 800 GB")]
          REDA[("ElastiCache Redis OSS cache.m7g.large primary FINAL")]:::final
        end
        subgraph AZB["AZ ca-central-1b"]
          PUBB["Public: NAT gateway"]
          APPB["App: same services (no singletons)"]
          DATAB[("RDS Multi-AZ standby (sync)")]
          REDB[("ElastiCache Redis replica FINAL")]:::final
        end
        subgraph AZD["AZ ca-central-1d FINAL"]
          PUBD["Public: NAT gateway"]:::final
          APPD["App: same services"]:::final
          RR[("RDS read replica db.r6g.xlarge (reporting)")]:::final
        end
      end
      REGSVC["ECS | EKS (variant) | ECR | S3 (attachments, event archive) | Secrets Manager | KMS | CloudWatch | CloudTrail | GuardDuty | SES | EventBridge | AWS Config (existing)"]
      ANA["Athena + Glue Data Catalog FINAL"]:::final
    end
    subgraph DR["DR region ca-west-1 - pilot light FINAL"]
      DRVPC["DR VPC 10.41.0.0/16: ALB public + internal (idle), NAT x1, VGW (DX GW association)<br/>ECS services desired=0 | EKS warm cluster (variant)"]:::final
      DRRDS[("RDS cross-region read replica db.r6g.xlarge + replicated automated backups")]:::final
      DRSVC["S3 replica (CRR), ECR replica, Secrets replicas, KMS multi-Region keys, WAF (idle), CloudWatch + GuardDuty, Site-to-Site VPN (DR)"]:::final
    end
    subgraph NP["Non-prod account (dev + staging)"]
      NPS["same as MVP + ElastiCache Redis cache.t4g.medium (FINAL); staging RDS db.r6g.xlarge; dev db.t4g.large; VGW also on DX gateway"]
    end
  end
  USERS -- DNS --> R53
  USERS -- HTTPS --> WAF --> PUBA
  USERS -. SSO .-> IDP
  SAAS --> WAF
  PUBA --> APPA
  CGW -- IPsec --> VPN --> VGW
  DXR -- BGP --> DX -- "private VIF" --> VGW
  SCAN --> CGW
  VGW --> PUBA
  APPA -- SQL --> DATAA
  APPA --> REDA
  DATAA -. sync .-> DATAB
  DATAA -. async .-> RR
  REDA -. replication .-> REDB
  DATAA -. "cross-region async (RPO <= 15 min)" .-> DRRDS
  R53 -. failover .-> DRVPC
  DX -. "DX GW association" .-> DRVPC
```

**Caption: what this proves.** The final product is the MVP topology plus a third AZ, Redis, a reporting replica, Direct Connect and a pilot-light DR region in ca-west-1. The cross-region RDS replica, backed by replicated automated backups, meets RPO 15 min. Promoting the replica and scaling ECS from IaC meets RTO 4 h. The MVP VPN stays as the backup path, and one DX gateway serves the prod, non-prod and DR VGWs, so no Transit Gateway is needed. Every icon maps one-to-one to a line in deliverable 8, and the reverse.

### 6.1 Rebuild recipe additions over 5.1

* Duplicate the MVP page. Add a third **Availability Zone** group (ca-central-1d) with the same three subnets. Give every new element a red dashed border plus a small red "FINAL" label.
* New icons: `elasticache` ×2 (data subnets a/b), `rds` (read replica, AZ d), `fargate` ×5 per AZ (discovery-recon, workflow-engine, reporting-svc; archiver and migration-runner in AZ a only), `direct_connect`, `athena`, `glue`, plus `customer_gateway` (DX router) and a `traditional_server` (discovery scanners) on-prem.
* New **Region** group "DR region ca-west-1 (pilot light)": VPC → public subnets (`application_load_balancer`, `nat_gateway`, `vpn_gateway`), private app subnets (`fargate` "desired 0", `eks` variant), private data subnets (`rds` cross-region replica, `rds` replicated backups). Regional icons: `s3`, `ecr`, `secrets_manager`, `key_management_service`, `waf`, `cloudwatch_2`, `site_to_site_vpn`.
* Dashed connectors: RDS primary → DR replica ("cross-region async, RPO ≤ 15 min"), Route 53 → DR ALB ("failover record"), DX → DR VGW ("DX GW association").

### 6.2 Component ↔ cost-line cross-check

| Diagram component | MVP cost line (7) | Final cost line (8) |
|---|---|---|
| Fargate tasks / ECS / EKS variant | Compute; EKS control plane | Compute; EKS control plane (prod, DR, non-prod) |
| RDS primary + standby; read replica; DR replica + backups | RDS instance, gp3, backups | + read replica, DR replica, DR backup replication |
| ElastiCache Redis | - (not in MVP) | ElastiCache cache.m7g.large ×2; non-prod t4g.medium |
| ALB public / internal | ALB public, ALB internal | same + DR ALBs |
| NAT gateways, public IPv4, IGW | NAT ×2, IPv4 ×4, IGW (free) | NAT ×3 + DR ×1, IPv4 |
| VGW, Site-to-Site VPN, DX + DX gateway | VPN | VPN (backup), DX port, DX gateway (free), DR VPN |
| Route 53, ACM, WAF | Route 53, ACM (free), WAF | + private zone, health checks, DR WAF |
| S3 + gateway endpoint, ECR | S3, ECR (endpoint free) | S3 (+ archive), DR S3 replica, ECR + replica |
| CloudWatch, CloudTrail, GuardDuty | CloudWatch, CloudTrail (free), GuardDuty | same + DR |
| Secrets Manager, KMS | Secrets + KMS | + replicas / multi-Region keys |
| SES, EventBridge, AWS Config | SES, EventBridge, Config ($0, existing) | same |
| Athena + Glue | - | Athena + Glue |
| Non-prod account box | Non-production table | Non-production table |
