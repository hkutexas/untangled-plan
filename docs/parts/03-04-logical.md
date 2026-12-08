## 3. Logical design diagram: MVP

Editable draw.io: `diagrams/logical-mvp.drawio` (in diagrams.net: File → Import from → Device, or open the file directly). AWS dependencies use AWS icons: RDS, S3, SES, EventBridge.

```mermaid
---
title: Helix replacement - logical design (MVP)
---
flowchart LR
  subgraph SRC["Actors and sources"]
    AG["Analysts / agents<br/>(browser)"]
    MON["On-prem monitoring<br/>-> event collector (disk spool)"]
    SAAS["SaaS webhooks"]
    EB["Amazon EventBridge<br/>(CloudWatch alarms)"]
    IDP["Corporate IdP<br/>(SAML/OIDC)"]
    HX["BMC Helix exports"]
  end
  subgraph EDGE["Edge: ALB + AWS WAF"]
    UI["Web UI (SPA)<br/>SSO, SSE live updates"]
    ING["ingest-api<br/>validate <=64 KB, normalise, dedup_key<br/>admission control 429/503"]
  end
  subgraph APP["Application services (ECS on Fargate)"]
    WEB["web-api<br/>Incident | Knowledge (basic) | CMDB browse<br/>Admin | Auth/SSO | SSE fan-out"]
    PROC["event-processor<br/>SKIP LOCKED batch -> coalesce -> alert upsert<br/>-> correlate (advisory lock) -> incident<br/>ONE transaction"]
    DISP["dispatcher<br/>outbox -> email, webhooks, batched NOTIFY<br/>SLA timers, partition upkeep"]
    CMDB["cmdb-sync<br/>Helix CMDB/CSV import, AWS Config + APIs<br/>vCenter/SCCM APIs"]
  end
  subgraph IF["Platform interfaces (MVP impl)"]
    I1["SessionStore: PG table + in-process cache<br/>Cache: in-process + NOTIFY invalidation<br/>PubSub: LISTEN/NOTIFY<br/>Presence: UNLOGGED table<br/>RateLimiter: in-process + WAF<br/>ALWAYS PG: outbox, dedup, locks, timers"]
  end
  subgraph DATA["Data plane"]
    PG[("Amazon RDS for PostgreSQL 17<br/>Multi-AZ<br/>core | evt | itsm | kb | cmdb")]
    S3[("Amazon S3<br/>attachments")]
    SES["Amazon SES"]
    CHAT["Chat / paging webhooks"]
  end
  AG --> UI --> WEB
  IDP -. SSO .-> UI
  MON -- VPN --> ING
  SAAS --> ING
  EB --> ING
  HX --> CMDB
  ING -- "INSERT event + outbox (1 tx)" --> PG
  PROC <--> PG
  WEB --> I1 --> PG
  DISP <--> PG
  CMDB --> PG
  WEB --> S3
  DISP --> SES
  DISP --> CHAT
```

**Legend:** solid arrow = request/data flow; dashed = redirect or async. Boxes = application modules. Cylinders = AWS data services (named).
**What it proves:** the MVP needs only Postgres, S3, SES and EventBridge. Ingest, dedup, correlation and incident creation commit in one database transaction. Sessions, cache, pub/sub, presence and rate limits are Postgres or in-process, behind interfaces that can be swapped later. There is no broker, no search cluster and no Redis.

## 4. Logical design diagram: Final product

Editable draw.io: `diagrams/logical-final.drawio`. **Final-only components are red and dashed, with a FINAL badge (draw.io) or the `FINAL` class (Mermaid).** Every MVP component keeps its name.

```mermaid
---
title: Helix replacement - logical design (FINAL; red dashed = final-only)
---
flowchart LR
  classDef final stroke:#C00000,stroke-width:2px,stroke-dasharray:5 3,color:#C00000,fill:#FFF2CC
  subgraph SRC["Actors and sources"]
    AG["Analysts / agents<br/>(browser)"]
    PORTAL["Requesters: self-service portal<br/>(10,000 named) FINAL"]:::final
    MON["On-prem monitoring<br/>-> event collector (disk spool)"]
    SAAS["SaaS webhooks"]
    EB["Amazon EventBridge<br/>(CloudWatch alarms)"]
    IDP["Corporate IdP<br/>(SAML/OIDC)"]
    SCAN["On-prem discovery scanners FINAL"]:::final
    HX["BMC Helix exports + history"]
  end
  subgraph EDGE["Edge: ALB + AWS WAF"]
    UI["Web UI (SPA)<br/>SSO, SSE live updates"]
    ING["ingest-api<br/>validate, normalise, admission control"]
  end
  subgraph APP["Application services (ECS on Fargate)"]
    WEB["web-api<br/>Incident | Knowledge | CMDB | Admin | SSO | SSE"]
    WEBF["web-api modules FINAL<br/>Problem | Change+CAB | Request+catalog | KB lifecycle<br/>SLM admin | Asset | Service models"]:::final
    PROC["event-processor<br/>(+ service-model impact correlation)"]
    DISP["dispatcher"]
    CMDB["cmdb-sync"]
    WF["workflow-engine FINAL<br/>forms, workflows, approvals, SLM timers"]:::final
    RECON["discovery-recon FINAL<br/>scan ingest, identification, precedence"]:::final
    RPT["reporting-svc FINAL"]:::final
    ARCH["archiver FINAL<br/>partition >13 mo -> Parquet -> drop"]:::final
    MIG["migration-runner FINAL<br/>(time-boxed)"]:::final
  end
  subgraph IF["Platform interfaces (same as MVP)"]
    I1["SessionStore / Cache L2 / PubSub / Presence / RateLimiter<br/>-> Redis impl (PG impl kept as fallback)<br/>ALWAYS PG: outbox, dedup, locks, timers"]
  end
  subgraph DATA["Data plane"]
    PG[("Amazon RDS for PostgreSQL 17 Multi-AZ<br/>core | evt | itsm | kb | cmdb<br/>+ wf | slm | asset | catalog | disc | rpt | hist")]
    RR[("RDS read replica<br/>(reporting) FINAL")]:::final
    REDIS[("Amazon ElastiCache for Redis OSS FINAL")]:::final
    S3[("Amazon S3<br/>attachments + event archive")]
    ATH["Amazon Athena + Glue FINAL"]:::final
    SES["Amazon SES"]
    CHAT["Chat / paging webhooks"]
  end
  AG --> UI --> WEB
  PORTAL --> UI
  IDP -. SSO .-> UI
  MON -- "VPN / DX" --> ING
  SAAS --> ING
  EB --> ING
  SCAN -- "DX / VPN, mTLS" --> RECON
  HX --> CMDB
  HX --> MIG
  ING -- "INSERT event + outbox (1 tx)" --> PG
  PROC <--> PG
  WEB --> I1 --> PG
  I1 --> REDIS
  WEBF --> WF --> PG
  RECON --> PG
  RPT --> RR
  PG -. async .-> RR
  DISP --> SES
  DISP --> CHAT
  ARCH --> S3 --> ATH
  MIG --> PG
  MIG --> S3
```

**What it proves:** every final module lands as a service or schema next to the MVP ones, with no renaming. Redis arrives only behind the existing interfaces. Queueing, dedup, locks and timers stay transactional in Postgres. No broker or search cluster is introduced.
