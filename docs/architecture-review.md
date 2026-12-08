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

## 1. Scope table

Difficulty: ★ = routine, ★★ = substantial, ★★★ = **hardest to rebuild**. Flagged items are tracked as delivery risks in section 11.

| Helix product / capability | Replacing module (service · schema) | Phase | Difficulty | Notes |
|---|---|---|---|---|
| **BHOM**: event ingestion (REST, agents via collector, SNMP/syslog via collector, AWS alarms) | `ingest-api` · `evt.event` | MVP | ★★ | Normalisation per source type is where the effort goes |
| BHOM: deduplication | `event-processor` · `evt.alert` | MVP | ★ | Transactional upsert on `dedup_key` |
| BHOM: correlation (CI/host/time-window rules), maintenance windows, suppression | `event-processor` · `evt.*` | MVP (rules) / Final (service-model impact) | **★★★** | BHOM situations/AIOps noise reduction set the bar. Rule-based first, then measure noise reduction |
| BHOM: service health / impact | `discovery-recon` + `web-api` · `cmdb.service*` | Final | ★★ | Needs service models |
| ITSM **Incident** | `web-api` · `itsm.incident`, `itsm.work_note` | MVP | ★★ | Fixed per-priority SLA timers in MVP |
| ITSM **Problem** / known error | `web-api` · `itsm.problem` | Final | ★ | |
| ITSM **Change** (CAB, approvals, risk, schedules, collision) | `web-api` + `workflow-engine` · `itsm.change`, `wf.*` | Final | **★★★** | Collision detection needs a trustworthy CMDB |
| ITSM **Service Request** (catalog, portal, fulfilment) | `web-api` + `workflow-engine` · `itsm.request`, `catalog.*` | Final | **★★★** | Breadth of existing DWP catalog items and custom flows |
| **Knowledge** | `web-api` · `kb.article` | MVP basic (import + search + link) / Final lifecycle | ★ | MVP needs FTS over articles |
| **SLM** (calendars, pause rules, OLAs/UCs, breach escalation) | `workflow-engine` · `slm.*` | Final | ★★ | Business-calendar edge cases |
| **Asset** (ITAM: contracts, financials, software licences) | `web-api` · `asset.*` | Final | ★★ | Licence compliance is ★★★ if in scope (see Q&A) |
| **Discovery**: cloud | `cmdb-sync` (AWS Config aggregator, APIs) | MVP | ★ | |
| Discovery: on-prem (vCenter/SCCM APIs, Helix Discovery feed) | `cmdb-sync` | MVP | ★ | Helix Discovery kept as a feed (A13) |
| Discovery: on-prem scanners (SSH/WMI/SNMP, fingerprinting) | on-prem scanner appliances → `discovery-recon` · `disc.*` | Final | **★★★** | Helix Discovery's pattern library is the single hardest rebuild |
| **CMDB**: classes, CIs, relationships, import | `cmdb-sync` + `web-api` · `cmdb.ci*` | MVP | ★ | Single authoritative source per CI class |
| CMDB reconciliation (identification, precedence, normalisation) | `discovery-recon` · `cmdb.ci_source_record`, rules | Final | **★★★** | Trust depends on this |
| CMDB service models | `discovery-recon` · `cmdb.service*` | Final | ★★ | |
| Configurable **workflow and form engine** (AR System / Innovation Studio equivalent) | `workflow-engine` · `wf.*` | Final | **★★★** | Highest risk of building "a second Helix" (guardrails in Q&A) |
| **Reporting** (Smart Reporting) | `reporting-svc` on read replica · `rpt.*` | MVP canned dashboards / Final | ★★ | |
| Notifications (email, chat, paging) | `dispatcher` + SES | MVP | ★ | |
| SSO | `web-api` (OIDC/SAML) | MVP | ★ | JIT provisioning + nightly group sync |
| **Helix history migration** | `migration-runner` · `hist.*` + S3 | MVP: open records only / Final: full history | **★★★** | Remedy customisations make the field mapping work heavy |
| Event archive (> 13 months) | `archiver` → S3 + Athena | Final (must be live by MVP month 13) | ★ | |

## 2. PostgreSQL design

Engine: Amazon RDS for PostgreSQL 17, Multi-AZ instance deployment (MVP db.r6g.xlarge; Final db.r6g.2xlarge with a reporting replica and a cross-region replica). Extensions (all on the RDS supported list; verify the minor version): `pg_trgm`, `btree_gist`, `pg_partman`, `pg_cron`, `pg_stat_statements`. Optional in Final: `pgvector`.

Schemas: `core` (identity, sessions, outbox, audit), `evt` (events), `itsm`, `kb`, `cmdb`. Final adds `wf`, `slm`, `asset`, `catalog`, `disc`, `rpt`, `hist`.

### 2.1 MVP layer

#### 2.1.1 Shared event-record design (the same in MVP and Final)

Common fields are typed columns. The source-specific body is `jsonb`. The table is **insert-only**: nothing ever updates an event row, so partitions stay free of dead tuples and can be exported and dropped whole.

```sql
CREATE TABLE evt.event (
  received_at      timestamptz NOT NULL DEFAULT now(),      -- partition key
  event_id         uuid        NOT NULL,                    -- UUIDv7 generated by ingest-api (time-ordered)
  occurred_at      timestamptz NOT NULL,                    -- source timestamp
  source_type      text        NOT NULL,                    -- 'patrol','snmp','cloudwatch','webhook:<name>',...
  source_id        text        NOT NULL,                    -- integration instance / collector id
  source_event_id  text,                                    -- source's own id, used for idempotent ingest
  severity         smallint    NOT NULL CHECK (severity BETWEEN 0 AND 5),
  source_state     text        NOT NULL DEFAULT 'open',     -- open | clear, as reported by the source
  event_class      text        NOT NULL,                    -- normalised class, e.g. 'host.cpu.high'
  host             text,
  ci_id            uuid,                                    -- resolved at ingest when cheap (cached lookup), else NULL
  service_id       uuid,                                    -- populated in Final via service models; column exists from day 1
  message          text        NOT NULL,
  dedup_key        text        NOT NULL,                    -- deterministic: hash(source_type, host|ci, event_class, discriminator)
  payload_schema   text        NOT NULL,                    -- e.g. 'patrol/v1'; validated by ingest-api
  payload          jsonb       NOT NULL,                    -- verbatim source body, <= 64 KB enforced at the API
  PRIMARY KEY (received_at, event_id),
  CHECK (jsonb_typeof(payload) = 'object')
) PARTITION BY RANGE (received_at);

-- monthly partitions managed by pg_partman (premake 3); retention handled by the archiver, not by partman
SELECT partman.create_parent('evt.event', 'received_at', '1 month', p_premake := 3);

CREATE INDEX event_dedup_time ON evt.event (dedup_key, received_at);                 -- alert drill-down
CREATE INDEX event_ci_time    ON evt.event (ci_id, received_at) WHERE ci_id IS NOT NULL;
CREATE INDEX event_class_time ON evt.event (source_type, event_class, received_at);
-- promotion path for a hot payload key: expression index scoped to one source, never a blanket GIN
-- CREATE INDEX event_patrol_app ON evt.event ((payload->>'app_id'), received_at) WHERE source_type = 'patrol';
ALTER TABLE evt.event ALTER COLUMN payload SET COMPRESSION lz4;
```

There is deliberately **no GIN index on `evt.event.payload`**. At 0.6–1.1M rows a month it would roughly double write amplification for little gain. Ad-hoc payload search is time-boxed to one or two partitions; a monthly partition is about 1.6 GB, which is a sequential scan of seconds. Payload search over deduplicated state uses the GIN index on `evt.alert.last_payload`.

Idempotent ingest (sources that send `source_event_id`):

```sql
CREATE TABLE evt.ingest_seen (
  seen_day date NOT NULL, source_id text NOT NULL, source_event_id text NOT NULL,
  PRIMARY KEY (seen_day, source_id, source_event_id)
) PARTITION BY RANGE (seen_day);          -- daily partitions, drop after 2 days
```

#### 2.1.2 Deduplicated alert state

```sql
CREATE TABLE evt.alert (
  alert_id      uuid PRIMARY KEY,
  dedup_key     text        NOT NULL,
  state         text        NOT NULL,                 -- open | ack | suppressed | closed
  severity      smallint    NOT NULL,
  max_severity  smallint    NOT NULL,
  first_seen    timestamptz NOT NULL,
  last_seen     timestamptz NOT NULL,
  occurrences   integer     NOT NULL DEFAULT 1,
  source_type   text NOT NULL, event_class text NOT NULL, host text, ci_id uuid, service_id uuid,
  message       text NOT NULL,
  last_payload  jsonb NOT NULL,
  correlation_key text,                               -- e.g. 'ci:<uuid>' or 'host:<name>'
  incident_id   uuid REFERENCES itsm.incident,
  closed_at     timestamptz,
  updated_at    timestamptz NOT NULL DEFAULT now()
) WITH (fillfactor = 80);                              -- room for HOT updates of counters

CREATE UNIQUE INDEX alert_open_dedup ON evt.alert (dedup_key) WHERE state <> 'closed';
CREATE INDEX alert_open_ci   ON evt.alert (ci_id) WHERE state <> 'closed';
CREATE INDEX alert_incident  ON evt.alert (incident_id);
CREATE INDEX alert_last_seen ON evt.alert (last_seen);
CREATE INDEX alert_payload   ON evt.alert USING gin (last_payload jsonb_path_ops);

CREATE TABLE evt.maintenance_window (
  window_id uuid PRIMARY KEY, ci_id uuid, host text, during tstzrange NOT NULL, reason text
);
CREATE INDEX mw_during ON evt.maintenance_window USING gist (ci_id, during);    -- btree_gist
```

To find the events behind an alert, look up `dedup_key` between `first_seen` and `coalesce(closed_at, now())` (index `event_dedup_time`). An alert row never has to be written back onto the event row.

#### 2.1.3 Queue pattern: transactional outbox + `FOR UPDATE SKIP LOCKED`

One table covers event processing, notifications, UI fan-out, delayed timers (SLA), imports and archive jobs.

```sql
CREATE TABLE core.outbox (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic         text        NOT NULL,        -- 'event.received','incident.changed','notify.email','ui.fanout','sla.check',...
  aggregate_id  uuid,
  payload       jsonb       NOT NULL,        -- small: ids + routing info, never the 64 KB body
  available_at  timestamptz NOT NULL DEFAULT now(),   -- future value = delayed job / timer
  attempts      integer     NOT NULL DEFAULT 0,
  last_error    text,
  created_at    timestamptz NOT NULL DEFAULT now()
) WITH (fillfactor = 90, autovacuum_vacuum_scale_factor = 0.0, autovacuum_vacuum_threshold = 5000,
        autovacuum_vacuum_cost_delay = 0);
CREATE INDEX outbox_ready ON core.outbox (topic, available_at, id);
CREATE INDEX outbox_aggr  ON core.outbox (aggregate_id, topic);       -- cancel timers on resolve
CREATE TABLE core.outbox_dead (LIKE core.outbox INCLUDING ALL);        -- after N attempts, kept 30 days
CREATE TABLE core.queue_metrics (topic text PRIMARY KEY, depth bigint, oldest_age_s int, sampled_at timestamptz);
```

**Ingest (one transaction):** `INSERT INTO evt.event …` (multi-row, up to 500 per request) and `INSERT INTO core.outbox (topic='event.received', payload={received_at, event_id, dedup_key})`, then `COMMIT`. Only after the commit does the API return `202`. The event cannot be stored without its work item, and the work item cannot exist without the event.

**Processing in the database (claim and work in the same transaction, so the effect on DB state happens exactly once):**

```sql
BEGIN;
WITH claimed AS (
  SELECT id FROM core.outbox
  WHERE topic = 'event.received' AND available_at <= now()
  ORDER BY available_at, id
  LIMIT 500
  FOR UPDATE SKIP LOCKED)
DELETE FROM core.outbox o USING claimed c WHERE o.id = c.id
RETURNING o.payload;
-- app: load the events, coalesce by dedup_key in memory (a 500-event storm batch -> a handful of keys),
--      sort keys (deadlock avoidance), then per key:
INSERT INTO evt.alert (...) VALUES (...)
ON CONFLICT (dedup_key) WHERE state <> 'closed'
DO UPDATE SET occurrences = evt.alert.occurrences + EXCLUDED.occurrences,
              last_seen   = greatest(evt.alert.last_seen, EXCLUDED.last_seen),
              severity    = EXCLUDED.severity,
              max_severity= greatest(evt.alert.max_severity, EXCLUDED.severity),
              last_payload= EXCLUDED.last_payload, updated_at = now()
RETURNING alert_id, (xmax = 0) AS inserted, incident_id;
-- for new/escalated alerts outside a maintenance window:
SELECT pg_advisory_xact_lock(hashtextextended(:correlation_key, 0));   -- one correlator per CI/host at a time
-- attach to an open incident for the same correlation_key within the window, or INSERT itsm.incident
-- INSERT core.outbox ('incident.changed' -> notify + ui.fanout)
COMMIT;
```

A crash at any point rolls back everything: the claimed rows reappear and nothing is half-written. Deduplication, correlation, incident creation and the notification request either all commit or none do.

**External side effects** (email, webhooks) use a lease. `UPDATE … SET available_at = now() + '60 s', attempts = attempts + 1 … RETURNING` runs inside the `SKIP LOCKED` claim, and the transaction commits before delivery. The worker then delivers with an idempotency key (`outbox.id`) and deletes the row. This gives at-least-once delivery with exponential backoff, and rows move to `outbox_dead` after 8 attempts.

**Wake-up:** after committing, workers are woken by `NOTIFY outbox_<topic>`. A 1-second poll is the fallback, so a missed notification costs at most 1 s of latency.

**Why no external broker in the MVP.** At the 10× design rate (133 events/s), the queue sees ~133 inserts and ~133 deletes per second. That is two orders of magnitude below where a well-vacuumed SKIP LOCKED table becomes the bottleneck (a judgment call; to be proven in load test LT-1, see Q&A). A broker would add a dual write (DB commit vs publish) that needs an outbox anyway. It would add a second system that must be up for ingest to work, and it would lose the single-transaction dedup → incident guarantee. Reverse triggers are in rationale 2/5.

#### 2.1.4 Backpressure at 10× peak, without a broker

| Layer | Mechanism | Threshold (initial; tune after LT-1) |
|---|---|---|
| Source | Collectors batch up to 500 events per request and keep a disk spool on 429/503 (A15). Spool sized 8,000/min × 2 KB × 4 h ≈ 3.8 GB | - |
| Edge | WAF rate-based rule per source IP; ALB | 20,000 req / 5 min / IP (webhooks) |
| ingest-api | Payload ≤ 64 KB; bounded in-process request queue; DB pool capped at 5 connections per task | queue full → 503 |
| ingest-api admission | Reads `core.queue_metrics` (refreshed every 1 s by the dispatcher leader) | soft: oldest `event.received` > 60 s → 429 for severity ≤ 2 (info/ok/minor); hard: depth > 500k or oldest > 10 min, or DB CPU > 85 % → 503 + `Retry-After: 30` for everything except critical |
| event-processor | 500-event batches, coalesced by `dedup_key`; autoscale on queue age | scale out at oldest > 30 s (max 4 tasks) |
| Database | Per-role `connection limit`, `statement_timeout`; ingest role cannot starve UI role | ingest 40 conns, ui 250, worker 60 |

Drain arithmetic: a 10-minute processor outage at 10× builds a backlog of 80,000 events. Processor target throughput is ≥ 1,000 events/s per task (to be proven in LT-1), so 2 tasks drain it in ≈ 40 s.

#### 2.1.5 Minimum MVP tables (beyond events)

```sql
-- identity (SSO: OIDC/SAML subject from the corporate IdP; JIT provisioning + nightly group sync)
CREATE TABLE core.app_user (user_id uuid PRIMARY KEY, idp_subject text UNIQUE NOT NULL, email text, display_name text,
                            active boolean NOT NULL DEFAULT true, last_login_at timestamptz);
CREATE TABLE core.app_group (group_id uuid PRIMARY KEY, name text UNIQUE NOT NULL, idp_group text);
CREATE TABLE core.group_member (group_id uuid, user_id uuid, PRIMARY KEY (group_id, user_id));
CREATE TABLE core.role_grant (principal_id uuid, role text, scope jsonb, PRIMARY KEY (principal_id, role));

-- audit: partitioned monthly, archived with the same pipeline as events
CREATE TABLE core.audit_log (at timestamptz NOT NULL, actor uuid, entity text, entity_id uuid, action text, diff jsonb)
  PARTITION BY RANGE (at);

-- CMDB (MVP: one authoritative source per CI class, no reconciliation engine)
CREATE TABLE cmdb.ci_class (class_id text PRIMARY KEY, parent_class text REFERENCES cmdb.ci_class, attribute_schema jsonb NOT NULL);
CREATE TABLE cmdb.ci (
  ci_id uuid PRIMARY KEY, class_id text NOT NULL REFERENCES cmdb.ci_class, name text NOT NULL,
  lifecycle_state text NOT NULL DEFAULT 'active', environment text, owner_group_id uuid,
  source text NOT NULL, source_key text NOT NULL, last_seen_at timestamptz NOT NULL,
  attributes jsonb NOT NULL DEFAULT '{}', UNIQUE (source, source_key));
CREATE INDEX ci_name_trgm ON cmdb.ci USING gin (name gin_trgm_ops);
CREATE INDEX ci_attrs     ON cmdb.ci USING gin (attributes jsonb_path_ops);
CREATE INDEX ci_host      ON cmdb.ci ((lower(attributes->>'hostname')));    -- event -> CI resolution
CREATE TABLE cmdb.ci_relationship (from_ci uuid, to_ci uuid, rel_type text, source text, last_seen_at timestamptz,
                                   PRIMARY KEY (from_ci, to_ci, rel_type));
CREATE INDEX rel_to ON cmdb.ci_relationship (to_ci, rel_type);

-- incidents
CREATE TABLE itsm.incident (
  incident_id uuid PRIMARY KEY, number bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
  summary text NOT NULL, description text, status text NOT NULL, priority smallint NOT NULL,
  impact smallint, urgency smallint, ci_id uuid REFERENCES cmdb.ci, service_id uuid,
  assignee_id uuid, group_id uuid, opened_at timestamptz NOT NULL, resolved_at timestamptz, closed_at timestamptz,
  sla_response_due timestamptz, sla_resolve_due timestamptz,
  attributes jsonb NOT NULL DEFAULT '{}',                 -- org-specific fields; validated by form definition in Final
  helix_id text UNIQUE,                                   -- migrated open records
  version integer NOT NULL DEFAULT 1,                     -- optimistic locking
  updated_at timestamptz NOT NULL DEFAULT now(),
  search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', coalesce(summary, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(description, '')), 'B')) STORED);
CREATE INDEX inc_search  ON itsm.incident USING gin (search);
CREATE INDEX inc_sum_trg ON itsm.incident USING gin (summary gin_trgm_ops);         -- typeahead, fuzzy "INC" lookups
CREATE INDEX inc_queue   ON itsm.incident (group_id, priority, opened_at) WHERE status NOT IN ('closed', 'cancelled');
CREATE INDEX inc_mine    ON itsm.incident (assignee_id, status) WHERE status NOT IN ('closed', 'cancelled');
CREATE INDEX inc_ci      ON itsm.incident (ci_id);
CREATE INDEX inc_opened  ON itsm.incident (opened_at);

CREATE TABLE itsm.work_note (note_id uuid PRIMARY KEY, incident_id uuid NOT NULL REFERENCES itsm.incident,
  created_at timestamptz NOT NULL, author_id uuid, body text NOT NULL, visibility text NOT NULL,
  search tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED);
CREATE INDEX wn_inc ON itsm.work_note (incident_id, created_at);
CREATE INDEX wn_search ON itsm.work_note USING gin (search);
CREATE TABLE itsm.attachment (attachment_id uuid PRIMARY KEY, entity_id uuid, s3_key text, sha256 bytea, bytes bigint);

-- knowledge (MVP: imported from Helix, searchable, linkable; authoring lifecycle in Final)
CREATE TABLE kb.article (article_id uuid PRIMARY KEY, number bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
  title text NOT NULL, body text NOT NULL, status text NOT NULL, tags text[] NOT NULL DEFAULT '{}',
  helix_id text UNIQUE, updated_at timestamptz NOT NULL,
  search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', title), 'A') || setweight(to_tsvector('english', body), 'C')) STORED);
CREATE INDEX kb_search ON kb.article USING gin (search);
CREATE INDEX kb_title_trgm ON kb.article USING gin (title gin_trgm_ops);
CREATE INDEX kb_tags ON kb.article USING gin (tags);
```

#### 2.1.6 Full-text search (tickets and knowledge)

* Query: `search @@ websearch_to_tsquery('english', :q)`, ordered by `ts_rank_cd(search, q)`. The query is always combined with a selective predicate where the UI has one (status, group, time range). Results are limited to 50.
* Fuzzy and typeahead on short fields (incident summary, KB title, CI name) use `pg_trgm` `%` / `similarity()` through GIN trigram indexes.
* Work notes are searched by a second query and merged by `incident_id`.
* Bilingual option (A17): add `lang regconfig NOT NULL DEFAULT 'english'` and use `to_tsvector(lang, …)` in the generated column. The 2-argument form is immutable, so it is allowed in a generated column.

#### 2.1.7 Sessions, caching and pub/sub without Redis (behind swap-ready interfaces)

| Interface | MVP implementation |
|---|---|
| `SessionStore` | `core.session (session_hash bytea PK, user_id, created_at, last_seen_at, expires_at, data jsonb)` holds the SHA-256 of a 256-bit random token. It is a logged table, so sessions survive Multi-AZ failover. `last_seen_at` is written at most once per 5 min per session, about 7 writes/s at 2,000 users. Each instance keeps an in-process cache with a 60 s TTL. Revocation is broadcast with `NOTIFY session_revoked` |
| `Cache` | In-process LRU per instance for reference data (priority matrix, groups, routing rules, CI classes, role grants). TTL ≤ 5 min as a safety net. Invalidation by `NOTIFY cache_inval '{"cache":…,"key":…,"version":…}'`. When a LISTEN connection drops, the instance flushes all caches on reconnect |
| `PubSub` (live UI) | A business transaction writes `outbox(topic='ui.fanout')`. The dispatcher batches these into one `NOTIFY ui_events` transaction every 100 ms, so NOTIFY's commit-time lock never sits in business transactions. The payload is ids and versions only (< 8,000 bytes). Each web-api task holds **one** dedicated LISTEN connection and fans out to its SSE clients; browsers then re-fetch over REST |
| `PresenceStore` | `UNLOGGED TABLE core.presence (entity_id, user_id, instance_id, expires_at, PRIMARY KEY (entity_id, user_id))` with a 30 s heartbeat: worst case ~67 upserts/s. A sweeper deletes expired rows. Losing it on failover is acceptable |
| `RateLimiter` | WAF rate-based rule, plus an in-process token bucket per source (configured limit ÷ task count), plus the global queue-depth admission in 2.1.4 |
| Not interfaces, always Postgres | Queue/outbox, dedup, advisory locks, timers, idempotency, audit |

Scheduled jobs (partition premake, `queue_metrics` refresh, sweepers) run through `pg_cron`, or through an app-side scheduler guarded by `pg_try_advisory_lock` so only one leader runs. Nothing here needs Redis.

#### 2.1.8 Database configuration and limits that matter (MVP)

`max_connections` 400. Per-role `CONNECTION LIMIT` and `statement_timeout` (ui 15 s, worker 60 s, migration 0 with `lock_timeout` 5 s). `idle_in_transaction_session_timeout` 60 s, which also protects vacuum. `default_toast_compression` lz4. Aggressive per-table autovacuum on `core.outbox`, `evt.alert` and `core.presence`. Performance Insights / Database Insights standard (7 days, free).

### 2.2 Final layer (additions and changes)

**The event-record design is unchanged.** `evt.event`, `evt.alert`, partitions and indexes stay as in 2.1. The only behavioural change is that `service_id` (already a column) is now populated from service models during processing. No DDL change to events is required, so no data migration is needed between phases.

| Module | Additions |
|---|---|
| Problem | `itsm.problem`, `itsm.problem_incident (problem_id, incident_id)`, `itsm.known_error`; same typed + `attributes jsonb` + generated `tsvector` pattern |
| Change | `itsm.change (… planned tstzrange, risk smallint, cab_required bool, attributes jsonb, search tsvector)`, `itsm.change_task`, `itsm.change_ci (change_id, ci_id)`. Collision detection uses a GiST index on `(ci_id, planned)` (btree_gist) and `&&` overlap queries. Blackout windows reuse `evt.maintenance_window` |
| Request / catalog | `catalog.item (item_id, form_def_id, workflow_def_id, version)`, `itsm.request`, `itsm.request_item (… answers jsonb validated against the form version)`, `itsm.task` |
| Knowledge | `kb.article_version`, `kb.feedback`; workflow-driven lifecycle (draft → review → published → retired). Optional: `pgvector` column for semantic "similar articles" (see rationale 3) |
| SLM | `slm.calendar (business hours, holidays jsonb)`, `slm.agreement`, `slm.target (applies_to jsonb filter, metric, goal interval)`, `slm.measurement (entity_id, target_id, state, elapsed, paused tstzmultirange, breach_at)`. Breach timers are `core.outbox` rows with future `available_at`, cancelled through `outbox_aggr` |
| Asset | `asset.asset (asset_id, ci_id NULL UNIQUE, model, serial, financial jsonb, lifecycle)`, `asset.contract`, `asset.entitlement`, `asset.software_install` (fed by discovery) |
| Discovery | `disc.scanner (scanner_id, site, cert_fingerprint, version, last_heartbeat)`, `disc.scan_job`, `disc.scan_result` with **the same polymorphic pattern as events**: typed (`received_at, scanner_id, target, ci_class_hint, status`) + `result jsonb`, partitioned monthly, 3 months online |
| CMDB reconciliation | `cmdb.ci_source_record (source, source_key, class_id, attributes jsonb, last_seen_at, ci_id)`: one row per source per CI. `cmdb.identification_rule (class_id, priority, key_expr text[])`, e.g. serial → BIOS UUID → (hostname, domain). `cmdb.precedence_rule (class_id, attribute, source_rank text[])`. `cmdb.ci.attributes` becomes the reconciled view, with provenance in `cmdb.ci_attr_provenance (ci_id, attribute, source, observed_at)`. Lifecycle: not seen 14 days → `unconfirmed`; 60 days → `retired` |
| Service models | `cmdb.service (service_id, kind business|technical, owner)`, membership through `ci_relationship`. `cmdb.service_impact_closure (service_id, ci_id, depth)` is maintained incrementally on relationship change (recursive CTE over 50k CIs / ~200k relationships) |
| Workflow and form engine | `wf.form_def (form_id, version, schema jsonb, layout jsonb, status)`, `wf.workflow_def (workflow_id, version, definition jsonb)` (state machine: states, transitions, guards as declarative expressions, no scripts), `wf.instance (instance_id, workflow_id, version, entity, entity_id, state, context jsonb)`, `wf.task`, `wf.approval`. Timers go through `core.outbox`. Custom fields live in each record's `attributes jsonb`; a field becomes a typed column plus index once it is a report filter or join key (promotion rule) |
| Reporting | `rpt` schema on the **read replica**: daily snapshot facts (`rpt.fact_incident_daily`, `rpt.fact_change_daily`, `rpt.fact_event_hourly`), materialised views refreshed by `pg_cron` on the primary (replicated), report role with `statement_timeout` 300 s on the replica only |
| Helix history | `hist.helix_record (form_name text, request_id text, number text, status text, summary text, submitter text, created_at, modified_at, closed_at, fields jsonb, worklog jsonb, search tsvector, PRIMARY KEY (form_name, request_id)) PARTITION BY LIST (form_name)`. This is the same typed + jsonb pattern: every original Remedy field is kept verbatim in `fields`. `hist.attachment` points to S3 keys. Open and recent (≤ 24 months) records are also mapped into live tables (`helix_id`) |

**Redis offload boundaries (Final), aligned to rationale 4:**

| Moves to ElastiCache for Redis (behind the same interface) | Stays in Postgres |
|---|---|
| `SessionStore` (TTL keys), `Cache` L2 for form/workflow definitions, permission sets, CI-class schema (+ pub/sub invalidation), `PubSub` for live UI fan-out, `PresenceStore` (TTL keys), `RateLimiter` (distributed token buckets per source and API client) | outbox / SKIP LOCKED queues, event dedup (`ON CONFLICT`), advisory locks, SLA/workflow timers, idempotency keys, audit, every system-of-record table |

Each interface keeps its Postgres implementation. A circuit breaker falls back to it when Redis is unavailable, and the DR region runs the Postgres implementations, so Redis is never a hard dependency.

**Retention and archival (Final):**

* `evt.event` monthly partitions older than 13 months (G5): the archiver streams `COPY (SELECT …) TO STDOUT` into Parquet (zstd) at `s3://…-event-archive/year=/month=/`. It verifies row counts and checksums, records a manifest, then runs `DETACH PARTITION … CONCURRENTLY` and `DROP`.
* S3 lifecycle: Glacier Instant Retrieval at upload, expiry after 7 years (A7). Athena + Glue table over the archive.
* The same pipeline covers `core.audit_log` and `disc.scan_result` (3 months). Closed `evt.alert` rows > 13 months are exported, then deleted in batches.
* ITSM records (incident, change, request, problem, KB) stay online for 7 years. They grow by about 0.8 GB/month, so partitioning them is unnecessary.
* The archiver must be live before the first partition turns 13 months old. If Final slips past MVP month 12, it ships as an MVP patch.

**Partitioning and indexing that only becomes necessary in Final:** LIST partitioning of `hist.helix_record` by form. Monthly partitions for `disc.scan_result`. GiST on change windows. Trigram indexes on `ci_source_record` hostname/name for reconciliation candidate matching. Expression indexes on identification keys per class, e.g. `((attributes->>'serial_number')) WHERE class_id = 'server'`. Reporting indexes only on the replica's materialised views.

### 2.3 Limits of each choice

| Choice | Limit | Mitigation / measured trigger |
|---|---|---|
| Typed + jsonb events | jsonb isn't schema-enforced in the DB; planner statistics on keys are weak; TOAST overhead above ~2 KB | Validate at ingest by `payload_schema`; promote hot keys to expression indexes or columns; trigger: one source > 50 % of volume with a stable schema needing field queries → typed side table |
| Insert-only monthly partitions | Global uniqueness only with the partition key; cross-partition queries scan all partitions without a time predicate | UI always time-bounds event queries; idempotency via `evt.ingest_seen` |
| Outbox + SKIP LOCKED | Dead-tuple churn; vacuum blocked by long transactions; no consumer-group fan-out; consumed rows cannot be replayed | Aggressive autovacuum, `idle_in_transaction_session_timeout`, one outbox row per consumer topic, replay from immutable `evt.event`; trigger: sustained > 1,000 events/s or outbox dead tuples > 20 % for > 15 min → SQS (rationale 5) |
| LISTEN/NOTIFY | 8,000-byte payloads; global queue; lock at commit for notifying transactions; one dedicated connection per listener; not delivered across failover | ids-only payloads; NOTIFY only from the dispatcher, batched; resubscribe and full refresh on reconnect; trigger: > 200 NOTIFY tx/s or > 30 listeners → Redis pub/sub |
| Postgres FTS | `ts_rank` has no corpus-wide IDF (no BM25); common-term queries over millions of rows rank slowly; no facets | Selective predicates + LIMIT; rollups for counts; trigger: p95 search > 500 ms at 35 searches/s, or measured relevance failure → rationale 3 |
| Single primary | Vertical scaling only for writes; failover 60–120 s | Read replica for reporting; Multi-AZ; collectors spool; trigger: primary CPU p95 > 60 % for 7 days → next instance size (2xlarge → 4xlarge = +$1,419/mo OD) |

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

## 7. MVP: monthly and annual AWS hosting cost (ECS vs EKS) + FTE

### 7.0 Price sources and verification

* **Pulled from the AWS Price List API** (`pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<service>/current/ca-central-1/index.json`, plus the Compute Savings Plans file and ca-west-1 RDS/ELB), 2026-12-07: Fargate Linux/ARM, EKS control plane, EC2 m7g, EBS gp3, RDS PostgreSQL instances / gp3 / backup storage, ElastiCache, ALB/LCU, NAT gateway, public IPv4, Site-to-Site VPN, Direct Connect port, inter-region transfer, S3, CloudWatch, Secrets Manager, KMS, Route 53 queries / health checks, ECR.
* **Marked EST (not pulled; verify):** internet data transfer out ($0.09/GB tier), WAF web ACL/rule fees, SES, EventBridge API destinations, Athena, GuardDuty (usage-based), Container Insights, CloudWatch dashboards, Route 53 hosted-zone fee, DX data-out rate, ca-west-1 gp3/backup/S3-IA (assumed equal to ca-central-1).
* **1-year commitment variant:** Compute Savings Plan, 1 yr, no upfront (Fargate ARM $0.02807/vCPU-h and $0.00306/GB-h, which is −21 %; m7g.xlarge $0.133/h, −27 %; m7g.large $0.0665/h). RDS and ElastiCache use 1-yr no-upfront Reserved Instances (rates in the tables). Load balancers, NAT, data transfer, the EKS control plane etc. can't be committed, so they are unchanged.
* **AWS Pricing Calculator inputs to verify:** Region Canada (Central). (1) *AWS Fargate*: Linux, ARM, 11 tasks, average 0.91 vCPU / 1.82 GB per task, 730 h (= 10 vCPU / 20 GB). (2) *Amazon EKS*: 1 cluster + *EC2* m7g.xlarge × 4.5 average, 730 h, 50 GB gp3 each. (3) *RDS for PostgreSQL*: db.r6g.xlarge, Multi-AZ, 400 GB gp3, 100 GB extra backup, on-demand and 1-yr no-upfront RI. (4) *ELB*: 2 ALBs, 3 and 0.5 LCU average. (5) *VPC*: 2 NAT gateways, 100 GB processed, 4 public IPv4, 1 Site-to-Site VPN. (6) *WAF*: 1 web ACL, 6 rules, 158M requests. (7) *CloudWatch*: 40 GB logs, 100 metrics, 50 alarms. (8) S3 60 GB; SES 200k emails; Secrets 10; KMS 3 keys; Route 53 1 zone, 5M queries. Repeat for non-prod with the quantities in the tables.

### 7.1 MVP sizing (one sizing, used for both ECS and EKS)

| Quantity | Arithmetic | Result |
|---|---|---|
| Average events | 600,000 / (30 × 1,440 min) | 13.9 /min = 0.23 /s |
| Stated peak | 800 /min | 13.3 /s |
| Design peak (10×) | 8,000 /min | **133 /s** sustained |
| Ingest HTTP | batched ≤ 500 events per request (collectors); worst case unbatched | 1–133 req/s |
| DB row operations, events | per event: event insert + outbox insert + outbox delete + coalesced alert upsert ≈ 3.2 | ≈ 425 row-ops/s at 10× |
| WAL, events | ≈ 4 KB/event (2 KB payload + indexes + outbox) | 0.53 MB/s at 10×; 2.4 GB/month normal |
| Event storage | 600k × 2.6 KB = 1.56 GB + alerts 200k × 1.5 KB = 0.3 GB + storms 2 h × 480k × 2.6 KB = 2.5 GB | **≈ 4.4 GB/month → 57 GB at 13 months** |
| ITSM storage | 15,000 incidents × 20 KB (rows, notes, audit, tsvector) | 0.3 GB/month → 3.9 GB / 13 mo |
| CMDB | 50k CIs × 5 KB + 200k relationships × 0.5 KB, with history | ≈ 2 GB |
| core (sessions, audit, outbox) | | ≈ 5 GB / 13 mo |
| DB size at month 13 | (57 + 4 + 2 + 5) × 1.5 bloat/free-space factor | **≈ 100 GB**. Provisioned 400 GB gp3 for the 12,000 IOPS / 500 MiB/s baseline that RDS gp3 gives at ≥ 400 GB (verify), not for capacity |
| Interactive requests | 2,000 concurrent × 1 req/15 s (A4) | 133 rps busy-hour avg; **400 rps peak** (×3) |
| Live connections | 1 SSE stream per user | 2,000 (≈ 500 per web-api task) |
| DB queries | 400 rps × 5 queries | ≈ 2,000 qps + event path |
| DB connections | web-api 4×15 + 4 LISTEN; ingest 2×5; processor 2×10; dispatcher 2×5 + 1 LISTEN; cmdb-sync 5 | **≈ 110 at minimum scale, ≈ 200 at max scale**; `max_connections` 400, so RDS Proxy isn't needed |
| DB CPU (judgment, verify LT-1) | 2,000 qps × ~0.5 ms ≈ 1 vCPU + events at 10× ≈ 0.5 + vacuum/checkpoint ≈ 0.5 | ≈ 2 of 4 vCPU (50 %) when a storm coincides with business peak → **db.r6g.xlarge**. db.r6g.large would run at ~100 % in that coincidence |
| Compute (tasks min / max) | web-api 4/8 × 1 vCPU 2 GB; ingest-api 2/4 × 0.5/1; event-processor 2/4 × 1/2; dispatcher 2 × 0.5/1; cmdb-sync 1 × 0.5/1 | **8.5 vCPU / 17 GB minimum; 10 vCPU / 20 GB monthly average** |
| EKS node equivalent | 8.5 vCPU requests + add-ons ~1 vCPU + DaemonSets 0.2/node, N+1 across 2 AZs | 4 × m7g.xlarge baseline, 4.5 average |
| Storage growth | events 4.4 + ITSM 0.3 + core 0.4 GB | **≈ 5 GB/month** |

**Launch types.** *ECS → Fargate (Linux/ARM64).* Fargate ARM costs $0.0434/h for 1 vCPU + 2 GB. m7g.xlarge costs $0.0455/h per vCPU (with 4 GB) at **100 %** utilisation and ~$0.065/h at a realistic 70 %, so EC2 only wins above roughly 95 % bin-packing, and it brings node management with it. *EKS → EC2 managed node groups (m7g.xlarge, Graviton).* EKS on Fargate doesn't support ARM (AWS Fargate pricing page: ARM is ECS-only). It also runs no DaemonSets and adds per-pod overhead, and a team with EKS experience would run nodes anyway. EKS Auto Mode is a sensitivity option: +$0.02183/h per m7g.xlarge (+12 %), which removes most node and add-on toil.

### 7.2 MVP cost tables (USD/month; from `cost/model.py`)


#### MVP production (ca-central-1, 2 AZ)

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

#### MVP non-production (dev + staging)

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

| **Phase total** | **On-demand** | **1-yr commit** |
|---|---:|---:|
| ECS monthly | 2,322 | 1,833 |
| ECS annual | 27,867 | 21,999 |
| EKS monthly | 2,983 | 2,348 |
| EKS annual | 35,797 | 28,181 |

### 7.3 MVP platform maintenance FTE (separate from the AWS bill)

Loaded cost per FTE: **$15,000/month (A10, placeholder; replace with your figure)**. These figures cover **platform** effort only. Application development is the same for both options and is excluded.

| Activity | ECS on Fargate | EKS on EC2 (existing EKS skills) | Basis |
|---|---:|---:|---|
| Control-plane / cluster version upgrades | 0.00 | 0.08 | ~3 Kubernetes minor upgrades/year (14-month standard support) × 2 clusters × 3–5 eng-days incl. API deprecations and add-on compatibility; Fargate platform versions are AWS-managed |
| Add-on lifecycle (VPC CNI, CoreDNS, kube-proxy, LB controller, Karpenter/CA, external-secrets, metrics-server, ADOT/Fluent Bit) | 0.02 | 0.06 | ECS: FireLens/ADOT sidecar config only |
| Node lifecycle (AMI rotation, patching, capacity, bin-packing) | 0.00 | 0.05 | monthly AMI rotation, drain/PDB issues |
| Networking and ingress (SGs, target groups, IP planning; CNI IP exhaustion) | 0.03 | 0.04 | |
| IaC and deployment pipelines (task defs vs Helm/manifests) | 0.08 | 0.08 | similar either way |
| Security and compliance (task roles vs Pod Identity/IRSA, policies, CVEs in add-ons) | 0.04 | 0.05 | |
| Observability plumbing | 0.03 | 0.04 | |
| Platform on-call share | 0.05 | 0.07 | |
| **Steady-state total** | **0.25** | **0.47** | |
| Year-1 ramp | +0.05 (EKS-native team learning ECS idioms ≈ 0.1 FTE for 6 months) | 0.00 | existing skills credited to EKS |
| **Year-1 FTE cost / month** | **$4,500** (0.30) | **$7,050** (0.47) | |

### 7.4 MVP total cost of ownership (AWS bill and FTE in separate columns)

| | AWS bill on-demand /mo | AWS bill 1-yr commit /mo | Platform FTE /mo (yr 1) | **TCO /mo (1-yr commit)** | **TCO /yr (1-yr commit)** | TCO /yr (on-demand) |
|---|---:|---:|---:|---:|---:|---:|
| **ECS (Fargate)** | 2,322 | 1,833 | 4,500 | **6,333** | **75,999** | 81,867 |
| **EKS (EC2 nodes)** | 2,983 | 2,348 | 7,050 | **9,398** | **112,781** | 120,397 |
| EKS − ECS | +661 | +515 | +2,550 | +3,065 | +36,782 | +38,530 |

Annual AWS bill: ECS $27,867 on-demand / $21,999 committed; EKS $35,797 / $28,181.

**Operational effort difference.** The team's EKS experience removes EKS *learning* cost and lowers incident risk on EKS. It does not remove EKS's *recurring* work: version upgrades every ~4 months per cluster, add-on compatibility, and node rotation. ECS has no cluster version to upgrade. Its concepts map closely to Kubernetes (task definition ≈ pod spec, service ≈ deployment, task role ≈ Pod Identity, ALB target groups are identical), so the ramp is weeks, not months. The FTE delta ($2,550–3,300/month) is about 4–5× the bill delta ($515–661/month).

## 8. Final product: monthly and annual AWS hosting cost (ECS vs EKS) + FTE

### 8.1 Final sizing (one sizing, used for both ECS and EKS)

| Quantity | Arithmetic | Result |
|---|---|---|
| Events | unchanged from 7.1 (G3); 10× design peak retained | 133 /s design |
| Interactive requests | 2,000 concurrent × 1 req/10 s (A4: more modules, self-service portal) | 200 rps busy-hour avg; **600 rps peak** |
| WAF requests | ~90 rps month-average × 2.63M s | 237M / month |
| Discovery | 30,000 on-prem CIs (A16) × 20 KB scan result per day | 600 MB/day → 18 GB/month; 3 months online = 54 GB |
| Reconciliation | 50,000 CIs in a 2-hour nightly window | ≈ 7 CIs/s |
| Helix history (A6) | 3M records × 30 KB × 1.5 (FTS + indexes) | ≈ 135 GB DB + 2 TB attachments in S3 |
| ITSM growth | incidents 0.3 + changes 0.09 + requests 0.3 + SLM/workflow 0.1 GB | ≈ 0.8 GB/month |
| DB size | events 57 + history 135 + discovery 54 + CMDB 10 + ITSM/workflow/audit 50 = 306 GB × 1.5 | **≈ 460 GB → 800 GB gp3 provisioned** (≈ 2 years' growth at ~6 GB/month incl. discovery churn) |
| DB instance | 600 rps × 5 = 3,000 qps + workflow + reconciliation; reporting on replica; hot set ≈ 40 GB | **db.r6g.2xlarge Multi-AZ** (8 vCPU / 64 GB) + db.r6g.xlarge reporting replica |
| DB connections | ~22 tasks min, ~40 max × ≤ 15 | ≈ 330 max; `max_connections` 600 |
| Redis | sessions 2,000 × 4 KB + L2 cache ≈ 500 MB + presence/rate-limit keys | < 1 GB; ≈ 4,500 ops/s peak (cache 3,000, sessions 600, presence 130, rate-limit 133, pub/sub ~100 msg/s) → **cache.m7g.large ×2**. A cache.t4g.medium would fit the load, but is burstable, and storms are exactly when pub/sub and rate limiting peak (judgment) |
| Compute (min tasks) | MVP set × 1.5 (web 6, ingest 3, processor 3, dispatcher 2, cmdb 1) + discovery-recon 2 × 1/2, workflow-engine 3 × 1/2, reporting-svc 2 × 1/4, archiver (scheduled) | **19 vCPU / 42 GB min; 23 vCPU / 50 GB average** |
| EKS node equivalent | (23 + 1.5 add-ons + 0.25/node) ÷ (3.92 allocatable × 0.8 target), N+1 across 3 AZs | 9 baseline (3 per AZ), 9.5 average m7g.xlarge |
| DR (ca-west-1) | pilot light: replica db.r6g.xlarge, ALBs/NAT pre-created, ECS desired 0; EKS variant needs a warm cluster | see table |
| Time-boxed migration runner | 4 vCPU / 8 GB for ~6 months | ECS $127/mo ($761 total); EKS $137/mo ($823) |

Launch types are unchanged from 7.1. The DR region uses ECS services at desired count 0. Under EKS, DR needs a pre-created ("warm") cluster: building a cluster plus add-ons during a disaster is a slow, failure-prone step to add to a 4-hour RTO.

### 8.2 Final cost tables (USD/month; from `cost/model.py`)


#### Final production (ca-central-1, 3 AZ)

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

#### Final DR pilot light (ca-west-1)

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

#### Final non-production (dev + staging)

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

| **Phase total** | **On-demand** | **1-yr commit** |
|---|---:|---:|
| ECS monthly | 6,307 | 4,962 |
| ECS annual | 75,680 | 59,550 |
| EKS monthly | 7,531 | 5,892 |
| EKS annual | 90,370 | 70,704 |

The migration runner is **excluded** from the steady-state totals above. It adds ECS $127/mo (EKS $137/mo) for about 6 months: $761 (ECS) / $823 (EKS) in total.

**Cost notes tied to rationales.** Redis appears only here, as its own line: $251/mo on-demand, $171 RI, plus $51 in non-prod (rationale 4). No Kafka, RabbitMQ or OpenSearch line exists (rationales 2, 3, 5). The DR pilot light costs $729/mo under ECS vs $946 under EKS (rationale 7). Event archive storage is negligible: about 1 GB/month compressed in Glacier IR at $0.005/GB-month (rationale 8). The DX gateway replaces a Transit Gateway: with 3 VPCs and no transitive routing need, 3 TGW attachments would cost $137/mo, so TGW is rejected until > ~10 VPCs or centralised inspection is required.

### 8.3 Final platform maintenance FTE

| Activity | ECS on Fargate | EKS on EC2 (existing skills) |
|---|---:|---:|
| Cluster version upgrades (prod, non-prod, DR) | 0.00 | 0.15 |
| Add-on lifecycle | 0.03 | 0.10 |
| Node lifecycle | 0.00 | 0.08 |
| Networking and ingress (3 AZ, DX, DR) | 0.04 | 0.07 |
| IaC and pipelines (10 services, 3 environments) | 0.10 | 0.10 |
| Security and compliance | 0.05 | 0.08 |
| Observability | 0.05 | 0.06 |
| DR drills, platform share (2/year) | 0.03 | 0.05 |
| Platform on-call share | 0.07 | 0.10 |
| **Total** | **0.37** | **0.79** |
| **FTE cost / month** at $15,000 | **$5,550** | **$11,850** |

### 8.4 Final total cost of ownership

| | AWS bill on-demand /mo | AWS bill 1-yr commit /mo | Platform FTE /mo | **TCO /mo (1-yr commit)** | **TCO /yr (1-yr commit)** | TCO /yr (on-demand) |
|---|---:|---:|---:|---:|---:|---:|
| **ECS (Fargate)** | 6,307 | 4,962 | 5,550 | **10,512** | **126,150** | 142,280 |
| **EKS (EC2 nodes)** | 7,531 | 5,892 | 11,850 | **17,742** | **212,904** | 232,570 |
| EKS − ECS | +1,224 | +930 | +6,300 | +7,230 | +86,754 | +90,290 |

Annual AWS bill: ECS $75,680 on-demand / $59,550 committed; EKS $90,370 / $70,704.

**Sensitivity.** The conclusion holds if the FTE estimates are wrong by ±50 %. At half the EKS FTE delta (0.21 FTE), EKS still costs about $4,100/month more in Final TCO. EKS only wins if its marginal platform FTE is near zero, i.e. a central platform team already runs and upgrades EKS clusters for other workloads and hosts us as a tenant (reverse trigger in rationale 6).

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
