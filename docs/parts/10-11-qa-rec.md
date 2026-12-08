## 10. Anticipated cross-questions

Format: **A** = direct answer · **E** = evidence or sizing · **R** = residual risk. Hostile questions are marked ⚠.

**Q1 ⚠. Why rebuild Helix instead of buying another suite (ServiceNow, Jira Service Management, etc.)?**
A: The mandate settles whether to replace it. This pack is about how. Within that mandate we reduce rebuild risk by building the commodity core (events, incidents, CMDB) first and the hardest parts (scanners, workflow engine) last, so each phase can be stopped and re-evaluated.
E: AWS run cost is $22k–28k/yr (MVP) and $60k–76k/yr (Final), plus 0.3–0.37 platform FTE. Suite licences for 10,000 named users are typically far above that, but **the real cost is development headcount, which this pack doesn't estimate**.
R: High. The TCO comparison with a SaaS suite needs the development budget (not in scope here). If Final scope exceeds about 2× the MVP effort, revisit buy-vs-build for Change/Request specifically.

**Q2. What happens at 10× the peak (8,000 events/min)?**
A: It's absorbed. Ingest commits 133 events/s in batches, processors coalesce duplicates, and admission control sheds low-severity events first when queue age > 60 s.
E: 133/s ≈ 425 DB row-ops/s and 0.53 MB/s WAL on a 4-vCPU instance with 12k IOPS (7.1). A 10-minute processor outage creates an 80k backlog, drained in ~40 s at the target 1,000 events/s/task. Load test LT-1 (go/no-go before MVP launch): replay 8,000/min for 60 min, with a 95 % duplicate mix and a 5 % unique mix, while 400 rps of UI load runs. Pass criteria: p95 ingest < 250 ms, queue age < 30 s, DB CPU < 70 %.
R: Medium. Untested hot-row behaviour if a single `dedup_key` dominates; mitigated by coalescing, to be proven in LT-1.

**Q3 ⚠. How do we avoid building a second Helix-shaped product?**
A: Hard guardrails on configurability. The form/workflow engine is declarative (states, transitions, guards and field definitions as data) with **no embedded scripting**. Extensions go through versioned webhooks or code plugins in the repo. There's a cap of 100 custom fields per form, and a field used in reports gets promoted to a typed column. Every customisation request needs a named owner and goes through a design review board. We don't rebuild AR System's generic "anything is a form" metamodel.
E: Remedy's cost came from unbounded customisation. The jsonb `attributes` + `form_def` versioning gives flexibility with an exit (promotion to typed columns).
R: High, organisational. Pressure to replicate every existing Helix customisation. Mitigation: a migration-time customisation audit that retires anything unused for 12 months.

**Q4 ⚠. How do we migrate history without dual-running forever?**
A: Per-module cutover with a hard end date. MVP: open incidents (and the CMDB) migrate at cutover, and Helix becomes read-only for incidents. Final: `migration-runner` loads 7 years (~3M records, A6) into `hist.helix_record` (every original field kept in jsonb), plus 2 TB of attachments to S3. Records ≤ 24 months old are also mapped into live tables. Helix is decommissioned 90 days after the last module cutover.
E: ~90 GB of history rows; the runner is costed at $761 for 6 months. Rehearsals run on a staging DB sized for full history (db.r6g.xlarge, 800 GB). Reconciliation reports compare counts and checksums per form.
R: Medium-high. Remedy field mapping is laborious, and the business may insist on "live" history. Mitigation: the read-only `hist` view in-app with full-text search, so nobody needs Helix to look up old tickets.

**Q5 ⚠. What do we lose without Kafka, RabbitMQ and Elasticsearch?**
A: Kafka: offset-based multi-consumer replay and very high throughput, neither of which we need at 133/s; replay comes from the immutable event table. RabbitMQ: rich routing, which topic rows replace. Elasticsearch: BM25 relevance, analyzers and synonyms, fast facets over huge corpora, and log-style search. That last gap is real for KB relevance.
E: Corpus size and query patterns in R3. No MSK (≥ 2–3 brokers) or OpenSearch (≥ 3 nodes for HA) clusters to run or pay for.
R: Medium. KB search relevance may disappoint. Trigger and mitigation in R3: pgvector semantic search first, then OpenSearch fed from the outbox.

**Q6. Why is Postgres queueing enough, and when would SQS replace it?**
A: It's enough because the work item commits atomically with the data it refers to, and volume is ~133/s at 10×. SQS replaces it when any R2 trigger fires: sustained > 1,000 events/s, outbox dead tuples > 20 % for > 15 min, an external consumer, or ingest needing to survive DB outages longer than the collector spool.
E: Transactional chain in 2.1.3. The queue is monitored through `core.queue_metrics` (depth, oldest age), `pg_stat_user_tables.n_dead_tup` and autovacuum frequency.
R: Low-medium. Vacuum misconfiguration is the main failure mode, covered by alarms on dead tuples and oldest transaction age.

**Q7. Why is Redis absent in the MVP but present in Final? Which uses move and which stay?**
A: In the MVP nothing needs it: sessions, cache, pub/sub, presence and rate limiting run on Postgres or in-process behind interfaces. In Final, presence, distributed rate limiting and L2 cache invalidation for the form/workflow engine justify it, and sessions and UI pub/sub move with them. **Dedup, advisory locks, SKIP LOCKED/outbox queues, timers and idempotency stay in Postgres.**
E: Full inventory in R4. Redis is sized at < 1 GB and ~4,500 ops/s; $251/mo on-demand.
R: Low. The judgment risk is that Redis wasn't needed. Reverse trigger: LT-3 shows < 5 % primary CPU for those uses → drop the line.

**Q8. How does the CMDB stay trustworthy?**
A: Through single-source authority per class in the MVP. In Final, identification rules, attribute-level precedence and provenance, and staleness lifecycle. Trust is measured weekly, not assumed.
E: KPIs in R9 (event→CI ≥ 90 %, seen in 7 days ≥ 95 %, duplicates → 0). Every attribute has provenance (`ci_attr_provenance`). CI owners get a monthly attestation for business services.
R: Medium-high. Final reconciliation is ★★★. Correlation and change-collision quality are directly tied to it.

**Q9. Who owns the on-prem discovery agents (scanners)?**
A: Infrastructure Operations owns the scanner VMs (hosting, patching, network reach, firewall rules). The platform team owns the scanner image, its release pipeline (from ECR), the mTLS certificates and the `disc.scanner` registry. Security owns the discovery credentials, which are stored in Secrets Manager, fetched per scan over DX/VPN, and never written to disk.
E: Scanners heartbeat to `disc.scanner`. A scanner silent > 1 h pages Infra Ops, and a scanner on a stale version (> 2 releases behind) opens a ticket.
R: Medium. A RACI gap is the usual failure here. It must be signed before Final discovery starts.

**Q10 ⚠. What is the blast radius of Postgres being the only data plane?**
A: Total for the duration of an outage. All modules share one primary. Multi-AZ failover is 60–120 s with no event loss (spools/retries). A region loss is total until DR (Final RTO 4 h).
E: Containment list in R10: role limits, timeouts, replica for reporting, PITR, expand/contract migrations, Redis degrading to PG.
R: Medium. A logical error (a bad migration or bulk update) propagates to the standby and replicas instantly. PITR is the only undo, with an RTO of hours. Mitigation: migration review, `lock_timeout`, restore drills each quarter.

**Q11. How do we prove the cost model?**
A: (1) Every line is unit price × quantity in `cost/model.py`, with prices from the AWS Price List API (dated) and EST lines marked. (2) Calculator inputs are listed in 7.0. (3) After launch, cost allocation tags (`app`, `env`, `component`) plus Cost Explorer / CUR are compared monthly against the model, with a variance threshold of ±15 % per line. (4) The sizing assumptions (A2–A6, A16) are validated by LT-1/LT-3 and the first 60 days of telemetry, and the model is re-run.
E: The biggest lines are RDS (≈ 45–50 % of the bill), compute and WAF. RDS sizing is the most consequential assumption.
R: Low on prices, medium on quantities (request rate A4, storm frequency A3).

**Q12 ⚠. Why pay EKS maintenance when ECS is cheaper on the bill?**
A: We don't: the recommendation is ECS on Fargate. The question is really why not EKS when the team knows it. EKS costs +$515–661/mo on the bill and +$2,550–3,300/mo in platform FTE in the MVP, and +$930–1,224 and +$6,300/mo in Final. Existing skills remove the ramp, not the recurring upgrades and add-on work.
E: 7.3/7.4 and 8.3/8.4. Sensitivity: even at half the FTE delta, EKS is ~$4,100/mo more in Final.
R: Low. Reverse trigger: an internal EKS platform offering tenancy, or a Kubernetes-only requirement (R6).

**Q13 ⚠. Isn't one db.r6g.xlarge a single point of failure for a 99.5 % (later 99.9 %) service?**
A: It's Multi-AZ, with a synchronous standby in another AZ and automatic failover. The infrastructure composite ≈ 99.93 % (R7). Final adds a cross-region replica.
R: Failover still drops connections. Apps must retry with backoff and be idempotent, which the outbox design gives us.

**Q14. Why not Aurora PostgreSQL?**
A: RDS PostgreSQL is cheaper at our steady I/O, and our RPO/RTO don't need Aurora Global Database. Aurora becomes the choice at RTO < 1 h or RPO < 1 min (R7), or if we need > 5 read replicas, fast clones for migration rehearsals, or storage > 64 TiB.
R: Low. The move is a managed migration path (an Aurora read replica of RDS) if triggered.

**Q15 ⚠. Does correlation quality match BHOM's AIOps?**
A: Not at MVP launch. MVP correlation is rule-based (same CI/host within a time window, maintenance suppression). Final adds service-model impact correlation. We measure noise reduction (raw events → incidents) against Helix on the same event stream during a 4-week parallel run before cutover.
R: High. If the noise ratio is worse than Helix by > 20 %, cutover is blocked. This is the single biggest technical risk (section 11).

**Q16. How are 10,000 named users and SSO handled?**
A: OIDC (or SAML) against the corporate IdP. Users are provisioned just-in-time on first login, and groups sync nightly from IdP claims (SCIM if the IdP supports it). Sessions use a server-side store, so revocation is immediate.
R: Low. IdP outage = no new logins (existing sessions continue until idle timeout).

**Q17. What happens to on-prem event delivery if the VPN or DX fails?**
A: The MVP has a 2-tunnel VPN. Final has DX primary and VPN backup (BGP failover). If both fail, collectors spool (sized for 4 h at 10×) and replay in order. Dedup and idempotency (`source_event_id`) make replays safe.
R: Medium for outages > 4 h. Spool size is configurable on the collectors.

**Q18 ⚠. Aren't 64 KB jsonb payloads going to bloat the DB?**
A: The average is 2 KB (G5). Large payloads are TOASTed and lz4-compressed, and there is no payload GIN on raw events. Partitions drop at 13 months. 57 GB at month 13 is modest.
R: Low. Trigger in R1 if the median grows above 16 KB.

**Q19. What about security and data residency?**
A: Both regions are in Canada (ca-central-1, ca-west-1). KMS CMKs encrypt RDS, S3, Secrets Manager and ECR. WAF fronts the public ALB, internal ingest is only reachable over VPN/DX, GuardDuty and CloudTrail are on, and secrets are never in images. The attachments bucket blocks public access, and scanners use mTLS.
R: Low-medium. The internet-facing UI (A8) depends on IdP MFA policy; option: restrict the ALB to corporate egress IPs plus a VPN.

**Q20. How do we know the 13-month archive is restorable?**
A: The archiver verifies counts and checksums before dropping a partition. A quarterly drill runs an Athena query over a random archived month, and one month is re-imported into staging.
R: Low.

## 11. Recommendation

| Phase | Platform | Why (consistent with R6 and tables 7.4 / 8.4) |
|---|---|---|
| **MVP** | **Amazon ECS on AWS Fargate (Linux/ARM64)**, RDS PostgreSQL db.r6g.xlarge Multi-AZ, no Redis / broker / search cluster | Lowest bill ($1,833/mo committed vs $2,348 EKS) **and** lowest platform effort (0.30 vs 0.47 FTE yr 1). TCO $76.0k/yr vs $112.8k/yr |
| **Final** | **ECS on Fargate**, RDS db.r6g.2xlarge Multi-AZ + reporting replica, ElastiCache Redis (R4 uses only), pilot-light DR in ca-west-1 | Bill $4,962/mo committed vs $5,892 EKS; FTE 0.37 vs 0.79. TCO $126.2k/yr vs $212.9k/yr. Revisit EKS only on an R6 trigger, e.g. an internal EKS platform offering tenancy |

* **Single biggest technical risk:** **event correlation quality versus BHOM** (noise reduction and correct incident grouping). This one decides whether operators accept the cutover, and it depends on CMDB/CI resolution quality. Mitigation: a 4-week parallel run on the live event stream, with cutover blocked if noise is > 20 % worse than Helix (Q15). Event→CI match ≥ 90 % (R9).
* **Single biggest delivery risk:** **scope creep into a configurable Remedy clone during Final** (workflow/form engine + replicating every Helix customisation + Helix Discovery pattern parity), which turns a phased replacement into indefinite dual-running. Mitigation: declarative-only engine guardrails, a customisation audit with retirement, a hard Helix decommission date 90 days after the last cutover, and scanner scope limited to the inventory classes that feed correlation and change collision (Q3, Q4).

### Self-check against the mandatory rationales

| # | Rationale | In section 9 | Diagrams / cost / limits / Q&A consistent? |
|---|---|---|---|
| 1 | Postgres SoR, typed + jsonb | R1 | 2.1.1, 2.3; diagrams show one RDS data plane; no document store anywhere ✔ |
| 2 | Postgres queueing vs RabbitMQ/SQS/Kafka, transactional dedup → incident | R2 | 2.1.3; logical diagrams say "ONE transaction"; no broker in diagrams or cost; Q6 ✔ |
| 3 | No Elasticsearch/OpenSearch, revisit triggers | R3 | 2.1.6, 2.3; no OpenSearch icon or cost line; Q5 ✔ |
| 4 | Redis deferred; **full use-case inventory table** (sessions, cache + invalidation, LISTEN/NOTIFY vs pub/sub, presence, framework job/WebSocket, rate limiting, what stays in PG) | R4 (9 rows) | Redis absent from MVP diagrams and cost; present in Final diagrams + its own Final cost lines; interfaces box on both logical diagrams; Q7 ✔ |
| 5 | No Kafka / self-managed RabbitMQ; SQS preferred, ops + replay tradeoffs | R5 | no broker drawn or costed; Q5/Q6 ✔ |
| 6 | ECS vs EKS per phase, Fargate vs EC2, EKS skills, bill + FTE deltas | R6 | 7.1/7.3/7.4, 8.3/8.4; EKS drawn only as a dashed "variant" with its cost lines; Q12; section 11 ✔ |
| 7 | Multi-AZ MVP vs multi-region; Final DR vs RPO/RTO | R7 | diagram 6 DR region; DR cost table; Q13/Q14 ✔ |
| 8 | Retention + S3 archival | R8 | 2.2 retention; S3 Glacier IR + Athena lines; Q20 ✔ |
| 9 | MVP discovery via import/cloud APIs; scanners in Final; CMDB trust | R9 | scanners only on Final diagrams; Q8/Q9 ✔ |
| 10 | Postgres blast radius; backpressure at 10× without a broker | R10 | 2.1.4, 2.3; Q2/Q10/Q17 ✔ |

Diagram ↔ cost parity is listed in 6.2. Kafka, RabbitMQ, OpenSearch and MVP Redis appear in no diagram and no cost table.
