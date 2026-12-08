# BMC Helix replacement: architecture and cost review pack

Status: draft for architecture review. Prices pulled 2026-12-07 (USD) from the AWS Price List API for ca-central-1 and ca-west-1.

**How to keep this consistent.** Every AWS cost number comes from `cost/model.py` (unit price × quantity). Regenerate with `python cost/model.py`, then rebuild this file with `python docs/build.py`. All four draw.io diagrams come from `diagrams/generate.py`. Final diagrams are the MVP diagrams plus components flagged `final=True`, with the same ids and names. The generator also checks for overlapping labels.

## 0. Assumptions register

Bracketed assumptions from the brief (G) are used as given. New assumptions I needed (A) are listed so they can be changed. The **Used in** column shows which numbers move if an assumption changes.

| ID | Assumption | Value | Used in |
|---|---|---|---|
| G1 | Region | **[ca-central-1]** | all prices |
| G2 | "2,000 active" = peak concurrent users | 2,000 concurrent, 10,000 named | web-api sizing, SSE connections, WAF requests |
| G3 | 600k/month is raw inbound, pre-dedup; design for 10× stated peak with backpressure | 8,000/min = 133/s | ingest, processor, DB sizing |
| G4 | Events only, no time-series metrics | - | scope, storage |
| G5 | Event size avg **[2 KB]**, max **[64 KB]**; **[13 months]** online then S3 | - | storage, archive, partitioning |
| G6 | CMDB **[50,000]** CIs, **[mixed on-prem and AWS]** | - | CMDB, discovery sizing |
| G7 | MVP **[99.5%]** single region Multi-AZ DB; Final **[99.9%]**, cross-region DR, RPO **[15 min]**, RTO **[4 h]** | - | rationale 7, DR cost |
| G8 | SSO through **[existing SAML/OIDC IdP]** | - | auth design |
| G9 | **[Existing EKS experience]** | - | rationale 6, FTE |
| A1 | DR region | ca-west-1 (Calgary), for Canadian residency | DR cost, diagram 6 |
| A2 | Dedup ratio raw → alerts | 3:1 normal, ≥ 20:1 during storms | alert table growth, processor coalescing |
| A3 | Storm profile | 8,000/min for ≤ 60 min, ≤ 2 storm-hours/month | storage allowance, drain math |
| A4 | Interactive request rate per concurrent user | MVP 1 req / 15 s, Final 1 req / 10 s; busy-hour peak ×3 | 133→400 rps MVP; 200→600 rps Final |
| A5 | Ticket volumes | 15k incidents/month; Final adds 3k changes, 20k requests, 500 problems/month, 2k KB articles | ITSM storage |
| A6 | Helix history | 7 years, ~3M records (1M INC, 0.2M CHG, 1.5M REQ, 0.3M other), 30 KB each with work logs and audit; 2 TB attachments | migration, DB + S3 sizing |
| A7 | Archive retention in S3 after online period | 7 years (legal to confirm) | S3 lifecycle |
| A8 | Users reach the app over the internet (SSO + WAF); on-prem link carries events, CMDB feeds, discovery | - | ALB/WAF topology, DTO |
| A9 | AWS Config already enabled org-wide with an aggregator | $0 incremental | cmdb-sync, cost |
| A10 | Loaded cost of one platform FTE | **$15,000/month ($180k/yr) placeholder** | TCO tables |
| A11 | Notifications | SES email 200k/month MVP, 400k Final; chat/paging via outbound webhooks | SES cost |
| A12 | Non-prod | dev + staging; dev runs 264 h/month (12 h × 22 days) | non-prod cost |
| A13 | Helix Discovery stays as a CMDB feed during MVP (license retained until final discovery is GA) | - | rationale 9, delivery risk |
| A14 | One app stack, containerised, stateless services, arm64 builds | - | Graviton/Fargate ARM pricing |
| A15 | Event sources either retry on HTTP 429/503, or go through an on-prem collector with a disk spool | - | backpressure (rationale 10) |
| A16 | On-prem share of CIs scanned in Final | 30,000 of 50,000 | discovery sizing |
| A17 | Ticket text is mostly English | - | FTS config. If French matters, add a `lang regconfig` column (see 2.1.6) |
