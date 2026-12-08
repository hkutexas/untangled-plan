I'm designing an in-house replacement for the BMC Helix suite my company runs
today: Helix Operations Management (BHOM, event management), ITSM/Remedy
(incident, problem, change, service request, knowledge, SLM, asset), Discovery,
and CMDB. I have a mandate to replace all of them, so the question is how to
build and phase it, not whether to. I need architecture and cost artifacts for
an architecture review, so they must be consistent with each other and every
number must be traceable to an assumption.

KNOWN FACTS
- Event volume: about 600,000 events/month (about 14/min average), peaking at
  800/min (about 13/sec).
- Users: 10,000 named, 2,000 active.
- Hosting: AWS.

DECISIONS ALREADY MADE
- PostgreSQL is the system of record. Event records are polymorphic: common
  fields are typed columns, and the source-specific payload is jsonb.
- PostgreSQL also does queueing and search. No Kafka/MSK, no RabbitMQ, and no
  Elasticsearch/OpenSearch in the diagrams or the cost unless a measured
  threshold forces one in; if so, name the threshold and keep the default
  design free of them.
- Redis (ElastiCache): leave it out of the MVP and keep sessions, caching and
  pub/sub in PostgreSQL or in-process, behind interfaces that allow a later
  swap. Include it in the final-product diagrams and cost as a separate line
  item, and state which uses justify it.
- Prefer a Postgres outbox / FOR UPDATE SKIP LOCKED queue over an external
  broker. If a broker is justified later, prefer Amazon SQS over self-managed
  RabbitMQ on AWS, and document why.

ASSUMPTIONS (use these as given; list any others you need before you start)
- Region: [ca-central-1].
- "2,000 active" means peak concurrent users.
- The 600k/month figure is raw inbound events before deduplication. Design for
  10x the stated peak (8,000/min) with backpressure, to survive alert storms.
- Events only. Time-series metrics are out of scope.
- Average event size [2 KB], maximum [64 KB]. Retention: [13 months] online,
  then archived to S3.
- CMDB size: [50,000] configuration items, [mixed on-prem and AWS].
- Availability: MVP [99.5%], single region, Multi-AZ database. Final [99.9%],
  with cross-region disaster recovery, RPO [15 min], RTO [4 hours].
- Authentication: SSO through [our existing SAML/OIDC identity provider].
- Kubernetes experience on the team: [existing EKS experience].
- MVP scope: event ingestion, deduplication and correlation, incident
  management, a basic CMDB populated by import and cloud APIs, notifications,
  SSO. Final scope: everything listed in the first paragraph, including
  on-prem discovery scanners, CMDB reconciliation, service models, a
  configurable workflow and form engine, reporting, and migration of Helix
  history.

MANDATORY RATIONALES TO DOCUMENT IN THE ARTIFACTS
Every item below must appear in decision rationale (deliverable 9) and, where
it affects design, cost, or risk, also in the matching diagram caption, cost
notes, Postgres design limits, or cross-questions. For each: chosen option,
rejected options, why, and the measured condition that would reverse it.
1. Postgres as system of record, with typed columns + jsonb for polymorphic
   events, vs separate tables per source or a document store.
2. Postgres queueing (outbox + SKIP LOCKED) vs RabbitMQ vs SQS vs Kafka/MSK;
   include transactional dedup/incident creation as part of the argument.
3. No Elasticsearch/OpenSearch: Postgres full-text / pg_trgm / jsonb GIN vs
   a search engine; when relevance, common-term queries, or faceted analytics
   would force a revisit.
4. Redis deferred to final vs Redis in MVP. Document a use-case inventory
   covering at least: user sessions; shared cache and invalidation; cross-
   instance live UI updates (Postgres LISTEN/NOTIFY limits vs Redis pub/sub);
   presence (for example who is viewing a ticket); framework job/websocket
   needs if any; rate limiting; and explicitly which workloads stay in
   Postgres even after Redis exists (event deduplication, advisory locks,
   SKIP LOCKED / outbox queues). For each use: MVP mechanism, final
   mechanism, why, and the reverse trigger. Keep the swap behind interfaces.
5. No Kafka and no self-managed RabbitMQ by default; if a broker is ever
   added, SQS preferred over RabbitMQ on AWS, with ops and replay tradeoffs.
6. ECS vs EKS per phase, Fargate vs EC2, weighted by existing EKS experience;
   AWS bill delta (including EKS control plane) and FTE maintenance delta.
7. Multi-AZ single-region MVP vs multi-region from day one; final DR shape
   against the stated RPO/RTO.
8. Online retention and S3 archival choices against the stated retention.
9. MVP discovery via import and cloud APIs vs full on-prem scanners only in
   final; CMDB trust and reconciliation implications.
10. Blast radius of Postgres as the only data plane, and how backpressure at
    10x peak is handled without a broker.

DELIVERABLES, IN THIS ORDER
1. Scope table: each Helix product, the module that replaces it, and whether it
   lands in MVP or final. Flag the capabilities that are hardest to rebuild.
2. PostgreSQL design, in two layers:
   - MVP: minimum tables and indexes to ship the MVP scope, including the
     event table DDL (typed columns plus jsonb), partitioning, indexes, the
     queue pattern (outbox + SKIP LOCKED), full-text search for tickets and
     knowledge articles, and how sessions, caching and pub/sub work without
     Redis. Explicitly document why an external broker is not used.
   - Final: additions and changes for the remaining modules (problem, change,
     request, knowledge, SLM, asset, discovery, CMDB reconciliation, service
     models, workflow and form engine, reporting, Helix history migration),
     Redis offload boundaries aligned to the use-case inventory in mandatory
     rationale 4, retention and archival, and any partitioning or indexing
     that only becomes necessary at final scope.
   Keep one shared event-record design across both layers unless a change is
   required; if something changes, say why. State the limits of each choice.
3. Logical design diagram, MVP.
4. Logical design diagram, final product.
5. AWS infrastructure diagram, MVP: VPC, availability zones, subnets, load
   balancing, compute, database, storage, connectivity to on-prem, security
   and observability services.
6. AWS infrastructure diagram, final product, including disaster recovery.
7. Monthly and annual AWS hosting cost for the MVP, ECS versus EKS, plus the
   FTE maintenance estimate described in the cost rules.
8. Monthly and annual AWS hosting cost for the final product, ECS versus EKS,
   plus the FTE maintenance estimate described in the cost rules.
9. Decision rationale: a dedicated section that covers every item in
   "MANDATORY RATIONALES TO DOCUMENT IN THE ARTIFACTS", with chosen option,
   rejected options, why, and reverse triggers. Do not skip any item. For
   rationale 4, include the full Redis use-case inventory table, not a
   summary sentence.
10. Anticipated cross-questions: write a Q&A for an architecture review. For
    each question give a direct answer, the evidence or sizing that supports
    it, and the residual risk. Include hostile or skeptical questions, not
    only friendly ones. Cover at least:
    - why rebuild Helix instead of buying another suite;
    - what happens at 10x the peak;
    - how we avoid a second Helix-shaped product;
    - how we migrate history without dual-running forever;
    - what is lost without Kafka, RabbitMQ, and Elasticsearch;
    - why Postgres queueing is enough and when SQS would replace it;
    - why Redis is absent from MVP and present in final, including which
      concrete uses move to Redis and which stay in Postgres;
    - how the CMDB stays trustworthy;
    - who owns on-prem discovery agents;
    - what is the blast radius of Postgres being the only data plane;
    - how we prove the cost model;
    - why pay EKS maintenance if ECS is cheaper on the bill;
    and any other questions this design would invite.
11. Recommendation: ECS or EKS for each phase, the single biggest technical
    risk, and the single biggest delivery risk. The recommendation must be
    consistent with the mandatory rationales and the cost-plus-FTE tables.

RULES FOR THE DIAGRAMS
- Produce two forms of every diagram:
  (a) A presentable Mermaid version in a fenced code block, for quick review
      in chat.
  (b) An editable diagrams.net / draw.io XML (mxfile) I can paste into
      diagrams.net. If XML is too long for one reply, give a clear step-by-
      step recipe to rebuild the same diagram there from the official AWS
      Architecture Icons, plus the layer/group structure and exact icon
      names, instead of truncating.
- AWS infrastructure diagrams (deliverables 5 and 6) must use the official
  AWS Architecture Icons for every AWS service (for example VPC, subnet,
  ALB/NLB, ECS, EKS, RDS/Aurora, ElastiCache, S3, CloudWatch, Secrets
  Manager, WAF, Route 53, NAT Gateway, Transit Gateway / Direct Connect /
  VPN). Group by VPC and availability zone. Label every component with the
  concrete service and size where known (for example "RDS PostgreSQL
  db.r6g.large, Multi-AZ").
- Logical diagrams (deliverables 3 and 4) may use plain boxes for application
  modules, but any AWS dependency they show must still use the matching AWS
  icon or be clearly labeled with the AWS service name.
- Diagrams must be presentation-ready: title, legend, consistent left-to-right
  or top-to-bottom flow, no overlapping labels, and a short caption under each
  stating what the diagram proves.
- The final-product diagrams must be the MVP diagrams extended, with the same
  component names, so the growth path is visible. Mark new final-only
  components clearly (for example a different border or a "Final" badge).
- Do not draw Kafka, RabbitMQ, Elasticsearch/OpenSearch, or MVP Redis. Final
  Redis/ElastiCache may appear only on final diagrams.
- Every component in a cost table must appear in the matching infrastructure
  diagram, and the reverse.

RULES FOR THE COSTS
- Size the workload once per phase, show the sizing arithmetic (requests/sec,
  connections, storage growth per month), and use the same sizing for ECS and
  EKS. State which launch type you chose for each (Fargate or EC2) and why.
- One table per phase: line item, unit price, quantity, monthly cost for ECS,
  monthly cost for EKS. Cover compute, the EKS control plane, the database
  (instance, storage, backups, Multi-AZ, replicas), Redis in the final product
  only, load balancers, NAT gateways, data transfer, S3, logging and
  monitoring, secrets and keys, WAF, DNS, container registry, and on-prem
  connectivity. Do not cost Kafka, RabbitMQ, or Elasticsearch/OpenSearch.
- Show production and non-production environments separately.
- Give on-demand pricing and a 1-year commitment variant.
- Say where each unit price comes from. If you cannot look up current prices,
  say so, mark them as estimates to verify, and list the inputs I would enter
  into the AWS Pricing Calculator to check them.
- Describe the difference in operational effort between ECS and EKS, and
  account for existing EKS skills when judging that effort.
- Also estimate ongoing platform maintenance as FTE fractions for ECS vs EKS
  (for example cluster upgrades, add-ons, networking, on-call), using the
  team's existing EKS experience, and show that next to the AWS bill so
  reviewers can see total cost of ownership. State the loaded cost assumption
  used for one FTE (or leave it as a placeholder I can replace), and keep the
  AWS bill and the FTE estimate in separate columns so they are not confused.

RULES FOR REASONING AND REVIEW DEFENSE
- Do not assert a choice without the rejected alternative next to it.
- Tie every capacity claim back to the known volumes (600k/month, 800/min
  peak, 10x headroom, 2,000 concurrent users, 10,000 named users).
- When a choice depends on an assumption in brackets above, name that
  assumption so I can change it later.
- Prefer evidence over slogans. If something is a judgment call, say so.
- Before finishing, self-check that every item under "MANDATORY RATIONALES TO
  DOCUMENT IN THE ARTIFACTS" appears explicitly in deliverable 9 and is not
  contradicted by the diagrams or cost tables. Confirm rationale 4 includes
  the full Redis use-case inventory.

Do not ask me questions before starting. Proceed on the assumptions above. If
the answer is too long for one reply, stop at the end of a numbered
deliverable and continue when I say "continue". Prefer finishing diagrams as
complete editable artifacts over truncating them mid-file.