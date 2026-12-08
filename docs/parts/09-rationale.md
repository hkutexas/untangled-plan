## 9. Decision rationale

Each entry gives the chosen option, the rejected options, why, the measured condition that would reverse it, and where the decision shows up in the other artifacts.

### R1. Postgres as system of record, typed columns + jsonb for polymorphic events

* **Chosen:** RDS PostgreSQL as the single system of record. `evt.event` holds the common fields as typed, indexed columns and the source body as verbatim `jsonb`, with a `payload_schema` tag (2.1.1). The same pattern is reused for `disc.scan_result`, `cmdb.ci_source_record` and `hist.helix_record`.
* **Rejected:** (a) *a table per source*: N integrations → N schemas and migrations, UNION views for every cross-source query, and correlation code per table; (b) *a document store* (DocumentDB/MongoDB, DynamoDB): loses the transactional join to alert → incident → CI, adds a second data store to run and back up, and DynamoDB has no ad-hoc query; (c) *a pure EAV/key-value model*: unindexable, and the planner can't help.
* **Why:** correlation, dedup and every UI list filter only on common fields, which are typed and B-tree indexed. Source bodies are rarely queried and must be kept verbatim for audit and re-normalisation, which is what jsonb is good at. At 0.6–1.1M rows/month (≈ 1.6 GB per partition), Postgres works well within its range.
* **Reverse trigger:** one source exceeds 50 % of volume with a stable schema and needs field-level filtering → add a typed side table `evt.event_<source>` keyed by the event PK. Median payload > 16 KB (TOAST dominates I/O) → store bodies in S3 with a pointer. A requirement for multi-region active-active writes → a distributed store (an architecture change, not a tweak).
* **Appears in:** 2.1.1, 2.3 limits, logical diagram captions.

### R2. Postgres queueing (outbox + SKIP LOCKED) vs RabbitMQ vs SQS vs Kafka/MSK

* **Chosen:** `core.outbox` with `FOR UPDATE SKIP LOCKED` claims for in-DB work and leases for external side effects (2.1.3).
* **Rejected:** RabbitMQ (self-managed or Amazon MQ), Amazon SQS, Kafka/MSK as the MVP or Final default.
* **Why (the transactional argument):** ingest writes the event and its work item in **one** commit. The processor claims a batch and, in **one** transaction, upserts the alert, takes the correlation lock, creates or attaches the incident, enqueues the notification and deletes the claimed rows. A crash anywhere rolls everything back, so DB state changes exactly once without idempotency bookkeeping. Any broker splits this into "commit DB" and "publish/ack message", which can diverge. The standard fix for that is a transactional outbox, which we would need anyway. The broker would then be a second copy of a queue we already have. Capacity is not the constraint: the 10× design is 133 events/s ≈ 270 queue row-ops/s, which SKIP LOCKED queues handle with large headroom (to be proven in LT-1). Ops: no extra cluster to patch, secure, monitor or fail over.
* **Costs we accept:** queue churn needs vacuum tuning; there's no consumer-group fan-out (one row per consumer topic instead); consumed rows can't be replayed (replay comes from the immutable `evt.event` by re-enqueueing a time range); polling latency is ≤ 1 s with NOTIFY wake-ups.
* **Reverse trigger to SQS** (see R5): sustained > 1,000 events/s, *or* outbox dead tuples > 20 % for > 15 min despite tuning, *or* a consumer outside our trust boundary needs the stream, *or* ingest must accept events while Postgres is down for longer than collector spools cover. **To Kafka/MSK:** > 50k events/s, or several independent teams needing offset-based replay or stream processing.
* **Appears in:** 2.1.3–2.1.4, 2.3, logical diagrams ("ONE transaction"), absent from cost tables, Q&A.

### R3. No Elasticsearch/OpenSearch: Postgres FTS + pg_trgm + jsonb GIN

* **Chosen:** generated `tsvector` columns with GIN (incidents, work notes, KB, later change/problem/request/history). `pg_trgm` GIN for typeahead and fuzzy matching (summaries, titles, CI names). `jsonb_path_ops` GIN on `evt.alert.last_payload` and `cmdb.ci.attributes`. Rollup tables for counts.
* **Rejected:** Amazon OpenSearch Service or self-managed Elasticsearch. That would mean a second copy of the data (CDC pipeline, consistency lag, reindexing), a cluster to size and patch (3 nodes minimum for HA), and permission filtering duplicated outside the DB.
* **Why:** the corpus is modest: live ITSM grows ~15–40k records a month, ~3M history records, 2k KB articles. Searches are mostly *filtered* (group, status, time) and then ranked, which GIN with a selective predicate handles in milliseconds. Load is ~35 searches/s at peak (2,000 users × 1/min).
* **What forces a revisit (measured):** (1) **relevance**: KB search click-through or deflection below target for 2 consecutive months, where BM25/IDF, synonyms or analyzers are the measured cause (`ts_rank` has no corpus statistics); (2) **common-term queries**: p95 > 500 ms at 35 searches/s for unfiltered queries over ≥ 5M documents (e.g. "server error" across the history); (3) **faceted analytics**: interactive facet counts over > 50M rows that rollups can't serve. First step before OpenSearch: `pgvector` semantic search for KB (on RDS) and the RUM index if available on RDS (verify). If OpenSearch comes in, it is fed from the outbox and Postgres stays the system of record.
* **Appears in:** 2.1.6, 2.3, absent from the diagrams and cost tables, Q&A.

### R4. Redis deferred to Final vs Redis in MVP

* **Chosen:** no Redis in the MVP. Every candidate use sits behind an interface (`SessionStore`, `Cache`, `PubSub`, `PresenceStore`, `RateLimiter`) with a Postgres or in-process implementation. Final adds **ElastiCache for Redis OSS cache.m7g.large × 2 (Multi-AZ)** as its own cost line ($251/mo on-demand, $171 RI; non-prod t4g.medium $51). It runs the Redis implementations and keeps the Postgres ones as automatic fallback.
* **Rejected:** (a) Redis in the MVP: no MVP use needs it at 2,000 users and 4–8 instances, and it adds a dependency on the data path; (b) Redis as queue/dedup/locks: it would break transactional coupling (R2).
* **Honest note:** even at Final scale, Postgres could carry every use below. Redis is justified in Final by **presence**, **distributed rate limiting** and **shared L2 cache invalidation for the form/workflow engine**, where TTL-native, high-churn, cross-instance state is a better fit than MVCC rows. Sessions and pub/sub move because Redis is then already there. This is a judgment call with a measurable reverse trigger.

**Redis use-case inventory**

| Use | MVP mechanism | Final mechanism | Why | Reverse trigger (measured) |
|---|---|---|---|---|
| **User sessions** | `core.session` logged table (token hash, TTL columns); in-process cache 60 s; `last_seen` written ≤ 1/5 min (~7 writes/s); revocation via `NOTIFY session_revoked`; survives Multi-AZ failover | `SessionStore.Redis`: key per session with idle-timeout TTL; PG implementation kept as fallback | TTL-native ephemeral data; once Redis exists for the uses below, this moves ~7 writes/s and session lookups off the primary | Move earlier if session lookups > 2,000/s or session writes > 100/s on PG. Keep in PG in Final if Redis is dropped (below) |
| **Shared cache + invalidation** | in-process LRU per instance, TTL ≤ 5 min, invalidated by `NOTIFY cache_inval`; flush all on LISTEN reconnect | L1 in-process + **Redis L2** for form/workflow definitions, permission sets, CI-class schemas; invalidation via Redis pub/sub + version keys | Final's configurable form/workflow engine reads versioned definitions on every request across ~22–40 tasks; L2 avoids N cold misses after deploys | Skip L2 if the L1 hit ratio is ≥ 99 % and definition queries are < 5 % of primary CPU after Final load test LT-3 |
| **Cross-instance live UI updates** | outbox `ui.fanout` → dispatcher → **batched** `NOTIFY ui_events` every 100 ms (ids only) → one LISTEN connection per web-api task → SSE | Redis pub/sub channels; dispatcher publishes, web-api subscribes | **LISTEN/NOTIFY limits:** payload ≤ 8,000 bytes; a single server-wide notification queue (8 GB) that stalls if one listener stops reading; a global lock at commit for notifying transactions, which serialises them; each listener needs a dedicated, unpoolable connection; nothing is delivered across failover. Fine at < 50 msg/s and ≤ 8 listeners; Redis pub/sub has none of these coupling effects | Move when NOTIFY transactions > 200/s, listeners > 30, or p99 commit latency rises > 20 % with NOTIFY enabled |
| **Presence** (who is viewing a ticket) | `UNLOGGED core.presence`, 30 s heartbeat (~67 upserts/s worst case), sweeper; lost on failover (acceptable) | Redis keys with 45 s TTL / per-ticket sorted sets | high-churn ephemeral state creates MVCC bloat in PG; TTL is native in Redis | If fewer than 5 % of ticket views use presence, drop the feature rather than move it |
| **Framework job / WebSocket needs** | none: jobs run on PG outbox/SKIP LOCKED (pick a PG-native job library for the chosen language); live updates use SSE, not WebSocket | unchanged for jobs (stay in PG); if WebSocket is added, fan-out uses Redis pub/sub | avoids frameworks that impose Redis (e.g. Sidekiq, Celery-with-Redis, Socket.IO Redis adapter, ActionCable) | If the selected framework *requires* Redis for a must-have MVP feature, add Redis in MVP for that use only |
| **Rate limiting** | WAF rate-based rule per IP + in-process token bucket per source (limit ÷ task count, approximate) + global queue-depth admission (2.1.4) | Redis token buckets (Lua / INCR + EXPIRE) per source, per API client, per portal user, exact across instances | MVP error ±(N−1)/N is fine with 2 ingest tasks; Final has per-client API quotas for 10,000 named users and more instances | Move earlier if contractual or exact API quotas are required before Final |
| **Event deduplication** | PG: partial unique index + `INSERT … ON CONFLICT` in the same transaction as incident creation | **Stays in PG** | must be atomic with alert/incident writes; a Redis SETNX gate would reintroduce dual writes | Only if pre-DB shedding is needed at > 5,000 events/s: Redis as a *pre-filter*, with PG still authoritative |
| **Advisory locks** (correlation per CI/host, singleton schedulers) | `pg_advisory_xact_lock`, `pg_try_advisory_lock` | **Stays in PG** | lock lifetime is tied to the DB transaction; Redlock-style locks add failure modes | none |
| **Queues / outbox (SKIP LOCKED), timers, idempotency, audit** | PG | **Stays in PG** (SQS only per R5) | transactional enqueue with the business change | R2 / R5 triggers |

* **Interface rule:** each interface has both implementations and is chosen by config per interface. A circuit breaker drops to the PG implementation (degraded, not down) if Redis is unavailable. The DR region runs the PG implementations, so Redis isn't replicated cross-region.
* **Reverse trigger for the whole Final Redis line:** if Final load test LT-3 shows that presence + rate limiting + cache-definition traffic costs < 5 % primary CPU and NOTIFY stays under the thresholds above, drop Redis and save $251/mo.
* **Appears in:** 2.1.7, 2.2 offload table, both logical diagrams (interfaces box), final infra diagram only, final cost table only, Q&A.

### R5. No Kafka and no self-managed RabbitMQ by default; if a broker is added, SQS is preferred

* **Chosen:** no broker in either phase by default (R2). If a trigger fires, **Amazon SQS** (+ SNS for fan-out) is fed by an outbox relay, so the transactional guarantees inside Postgres remain.
* **Rejected:** *self-managed RabbitMQ on EC2/EKS:* quorum queues, cluster partitions, Erlang/RabbitMQ upgrades, disk alarms, TLS, monitoring, i.e. a stateful cluster with its own on-call. *Amazon MQ for RabbitMQ:* managed, but instance-priced, with broker upgrades and maintenance windows still ours. *Kafka/MSK:* 2–3 brokers minimum, partition planning and consumer-group operations; oversized for 133 events/s.
* **Why SQS over RabbitMQ on AWS:** no servers or brokers, IAM-native auth, built-in DLQ and redrive, scaling without capacity planning, multi-AZ by default, pay per request (~$0.40/M). **Tradeoffs:** no replay once a message is consumed (retention ≤ 14 days, delete on ack) and no routing keys or exchanges (SNS filter policies instead). Standard queues are at-least-once and unordered; FIFO queues order per group with throughput limits. Messages are ≤ 256 KB, which fits our 64 KB max events. RabbitMQ gives richer routing and streams-based replay at the cost of running it. **Our replay story doesn't depend on the broker:** the immutable 13-month `evt.event` is the replay log.
* **Reverse triggers:** as R2. Kafka/MSK only if > 50k events/s or multiple independent consumers need offset replay or stream processing.
* **Appears in:** R2, cost tables (no broker line), diagrams (no broker), Q&A.

### R6. ECS vs EKS per phase; Fargate vs EC2

* **Chosen:** **ECS on Fargate (ARM64) in both phases.**
* **Rejected:** EKS on EC2 managed node groups (the costed alternative), EKS on Fargate (no ARM, no DaemonSets), ECS on EC2 (bin-packing savings below the node-management cost at 8.5–23 vCPU).
* **Bill delta (EKS − ECS):** MVP +$661/mo on-demand (+$515 committed): two control planes $146, nodes vs Fargate +$474, extra CloudWatch/GuardDuty. Final +$1,224/mo (+$930): three control planes $219 including warm DR, nodes vs Fargate +$791 (prod $562, non-prod $229), DR system nodes $138, extra CloudWatch/GuardDuty $74.
* **FTE delta:** MVP +0.17 FTE in year 1 (+0.22 steady) = **+$2,550–3,300/mo**. Final +0.42 FTE = **+$6,300/mo** (7.3, 8.3).
* **Weighting existing EKS experience:** it is credited (no EKS ramp, a 0.05 FTE ramp charged to ECS instead). It still doesn't offset recurring EKS toil, about three upgrades a year per cluster across three clusters in Final. The ECS learning curve is weeks because the concepts map one-to-one.
* **Reverse trigger:** (a) a central platform team already operates production EKS and offers tenancy, so marginal FTE is ≈ 0.05–0.1; (b) ≥ 2 concrete requirements need the Kubernetes ecosystem (operators, service mesh, custom schedulers, Argo Workflows) that ECS can't meet; (c) compute bill > ~$10k/mo, where EC2 bin-packing savings exceed the FTE delta; (d) a portability mandate (on-prem or multi-cloud runtime). The services are plain containers with 12-factor config, so moving ECS → EKS later costs a deployment-manifest rewrite, not an application change.
* **Appears in:** 7–8 tables, diagrams (EKS dashed "variant only"), section 11.

### R7. Multi-AZ single-region MVP vs multi-region from day one; Final DR shape

* **Chosen (MVP):** one region, 2 AZs, RDS Multi-AZ, stateless Fargate across both AZs, PITR 14 days.
* **Why:** 99.5 % allows 3.65 h/month of downtime. Infrastructure SLAs compose to ≈ 99.93 % (RDS Multi-AZ 99.95 % × ALB 99.99 % × ECS/Fargate 99.99 %), so most of the budget is left for deploys and application faults. An RDS Multi-AZ failover takes 60–120 s while collectors spool. Multi-region from day one would add ≈ $729/mo pilot light, DR runbooks and drills, and cross-region testing before the product has proven itself, against a requirement that only exists in Final.
* **Rejected:** multi-region active-active (Postgres has a single writer; it would need a distributed DB or conflict handling); a warm standby with pre-scaled compute (doubles compute for an RTO of 4 h).
* **Chosen (Final DR):** **pilot light in ca-west-1.** A cross-region RDS read replica (db.r6g.xlarge; asynchronous, lag normally seconds) plus cross-region automated backup replication (PITR fallback). S3 CRR, ECR replication, Secrets/KMS multi-Region replicas, pre-created ALBs/NAT/WAF and a DR VPN. ECS services are defined at desired count 0. Route 53 failover records.
* **RPO 15 min:** alarm on `ReplicaLag` > 300 s, which leaves a 3× margin. If the replica is unusable, replicated backups give PITR, typically within minutes (verify replicated-backup lag in the DR drill).
* **RTO 4 h budget:** detect and decide 30 min → promote replica 10–20 min → scale ECS from IaC 15 min → DNS failover 1–5 min → smoke tests 30 min ≈ **1.5–2 h**. The resize to 2xlarge and conversion to Multi-AZ happen afterwards, without blocking.
* **Redis in DR:** none. The PG implementations take over (R4).
* **Reverse trigger:** RTO < 1 h or RPO < 1 min → Aurora PostgreSQL Global Database (managed cross-region failover, ~1 s replication lag) plus warm compute. Two failed DR drills against the 4 h RTO → move to warm standby.
* **Appears in:** diagram 6, DR cost table, Q&A.

### R8. Online retention and S3 archival

* **Chosen:** monthly range partitions on `received_at`, 13 months online (G5). The archiver exports each expired partition to Parquet (zstd) on S3 with a manifest and verified counts, then detaches and drops it. S3 Glacier Instant Retrieval from upload, Athena + Glue for queries, expiry at 7 years (A7). Audit, alerts and discovery results go through the same pipeline. ITSM records stay online for 7 years (≈ 0.8 GB/month makes partitioning unnecessary).
* **Rejected:** *DELETE-based purge:* bloat, WAL and vacuum cost, versus an O(1) partition drop. *Keep everything online:* 7 years of events ≈ 370 GB adds to backups, failover time and index size for data that is almost never read. *RDS snapshot export to S3* ($0.011/GB; can target one partition table): a workable fallback, but it needs a full snapshot per run and gives us less control over file layout. *Glacier Deep Archive:* hours to restore, too slow for audit queries.
* **Why:** partitioning at the same granularity as retention makes expiry a metadata operation. Archive cost is negligible (≈ 1 GB/month compressed × $0.005/GB-month).
* **Reverse trigger:** archive > 10 TB with < 1 access/year → Deep Archive. A legal requirement to query > 13 months interactively within the app → extend online retention (storage +4.4 GB/month) instead of Athena.
* **Appears in:** 2.2 retention, S3/Athena cost lines, diagram 6.

### R9. MVP discovery via import and cloud APIs; full on-prem scanners only in Final

* **Chosen (MVP):** `cmdb-sync` pulls the AWS Config aggregator and service APIs (AWS CIs), vCenter/SCCM APIs (virtual and managed endpoints), and **Helix Discovery output** (nightly) while Helix remains (A13). **One authoritative source per CI class**, so there are no conflicting writers and no reconciliation engine yet.
* **Chosen (Final):** on-prem scanner appliances (SSH/WMI/SNMP) → `discovery-recon` with identification rules, attribute-level precedence, provenance, and staleness lifecycle (unconfirmed after 14 days, retired after 60).
* **Rejected:** *building scanners in the MVP:* the hardest rebuild (pattern library, credential handling, network reach); it would delay incident and event management, which carry most of the value. *No discovery (manual CMDB):* rots within months, and correlation quality depends on CI resolution.
* **CMDB trust implications:** during MVP, on-prem CI accuracy is only as good as Helix Discovery and vCenter. We publish trust KPIs weekly: % of events resolved to a CI (target ≥ 90 %), % of CIs seen in the last 7 days (≥ 95 %), duplicate-candidate count (trending to 0), % of incidents with a CI (≥ 80 %).
* **Reverse trigger:** Helix Discovery licensing can't be retained to Final GA, or event→CI match < 80 % for 4 weeks → pull a minimal scanner (SSH/WMI host inventory + vCenter) into the MVP+1 release.
* **Appears in:** scope table, diagrams (scanners Final-only), Q&A (CMDB trust, scanner ownership).

### R10. Blast radius of Postgres as the only data plane; backpressure at 10× without a broker

* **Blast radius:** a primary failure stops ingest acceptance, UI and notifications for the duration of the failover (60–120 s Multi-AZ). Nothing is lost: collectors spool, SaaS sources retry on 503, and timers fire late rather than never. A runaway query or lock can degrade everything. A bad migration can corrupt shared state. A region loss is total until DR (Final).
* **Containment:** Multi-AZ. Per-role connection limits and `statement_timeout`. `lock_timeout` on migrations, and migrations follow expand/contract. Reporting on a replica (Final). `idle_in_transaction_session_timeout`. PITR 14 days. Separate schemas and roles per module (a module can't write another's tables). Collector spools sized for 4 h at 10×. The Final DR region. Redis interfaces degrade to PG, never the other way round.
* **Backpressure at 10×:** see 2.1.4. Batching (≤ 500 events/request) and in-memory coalescing by `dedup_key` collapse a storm into a few hot-row upserts per batch. Admission control returns 429 for low severities when queue age > 60 s and 503 + Retry-After when depth > 500k or DB CPU > 85 %, while critical events keep flowing. Processor autoscaling acts on queue age.
* **Rejected:** a broker as the shock absorber (R2/R5). It buffers ingest during DB outages, but a DB outage stops processing anyway, and collector spools already provide that buffer at the edge.
* **Reverse trigger:** collector spool exhaustion observed in any drill or incident, or SaaS sources that can't retry → add SQS as an ingest buffer (API → SQS → processor) for those sources only.
* **Appears in:** 2.1.4, 2.3, diagram captions, Q&A.
