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
