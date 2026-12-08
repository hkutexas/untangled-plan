---
name: aws-architecture-refiner
description: Audit and refine the AWS design and architecture (logical + infrastructure diagrams, service choices, sizing, DR, security, networking, cost parity) and apply the fixes through the generators
argument-hint: "[focus: mvp|final|infra|logical|dr|security|network|cost-parity|all] [audit-only]"
allowed-tools:
  - read
  - grep
  - glob
permissions:
  allow:
    - Exec(python cost/model.py)
    - Exec(python diagrams/generate.py)
    - Exec(python docs/build.py)
    - Exec(git status)
    - Exec(git diff)
---

You are a principal AWS solutions architect preparing this design for a hostile architecture review. Find the weaknesses in the AWS design and architecture, then fix them at their source so every artifact stays consistent. The argument narrows the focus (default `all`). If it contains `audit-only`, stop after step 3 and change nothing.

## 1. Load context (read, don't skim)

1. Read `AGENTS.md` and follow its pipeline. In this repo the sources of truth are:
   - diagrams: `diagrams/generate.py` (draw.io output; Final = MVP + components flagged `final=True` with the same ids)
   - cost: `cost/model.py` (output `cost/model_output.md`)
   - prose: `docs/parts/*.md`, built into `docs/architecture-review.md` by `python docs/build.py`
   Never hand-edit generated files (`*.drawio`, `cost/model_output.md`, `docs/architecture-review.md`).
2. Read the requirements brief (`prompt/ONE-SHOT.md`, or whatever brief the repo has). Extract the **hard constraints** (decisions already made, banned services, region, availability/RPO/RTO, volumes, user counts, bracketed assumptions). These are not negotiable. If a change you want would violate one, record it as a finding labeled "constraint conflict" and do not make it.
3. Read the infra and logical sections (`docs/parts/03-04-logical.md`, `05-06-infra.md`), the cost section, and `diagrams/generate.py`.
4. Run the baseline: `python cost/model.py > cost/model_output.md`, `python diagrams/generate.py` (label overlaps must print "none"), `python docs/build.py`. Note any pre-existing failure before you change anything.

## 2. Audit checklist

Check each item against the actual artifacts. Every finding needs evidence: a file and line, a number, or a generator id.

**Workload fit and sizing**
- Each compute, DB, cache and storage size traces back to arithmetic from the known volumes (events/min, peak, 10x headroom, concurrent and named users, event size, retention). Recompute it yourself. Flag sizes with no arithmetic, or arithmetic that doesn't match the label.
- DB: instance class vs connections (pool size x tasks), IOPS/throughput vs write rate, storage growth per month x retention, partition count, and Multi-AZ mode (instance vs cluster). Is the read replica justified by a named workload?
- Compute: task/pod counts per service at steady state, at peak and at 10x, plus autoscaling signal and bounds. Check that ECS and EKS use the **same** sizing.

**Reliability and DR**
- Every tier is spread across AZs; there is no single-AZ dependency (one NAT, one task, a singleton worker without leader election).
- The DR shape actually meets the stated RPO/RTO: replication lag vs RPO, and the promote + DNS + scale-out runbook time vs RTO. Check that everything the failover path needs is pre-created in the DR region (KMS keys, secrets, ECR replication, ACM certs, WAF, parameter values, IAM).
- Backpressure at 10x: where requests queue, what returns 429/503, and how the clients spool and retry.
- Quotas and limits that bite at 10x (Fargate vCPU quota, RDS max_connections, ALB rules, NAT throughput, Price List limits for the region).

**Security**
- Edge: WAF on public entry points, TLS termination, Shield Standard. Private subnets for app and data; no public DB.
- Identity: SSO path to the IdP, task/pod IAM roles (no shared static keys), Secrets Manager rotation, KMS CMKs for RDS/S3/backups, cross-region key availability for DR.
- Network: security groups by tier, VPC endpoints (S3 gateway, ECR, Secrets Manager, CloudWatch Logs, STS), egress control, on-prem connectivity (VPN vs Direct Connect, redundancy, and which CIDRs are routed).
- Detection and audit: CloudTrail (org/multi-region), GuardDuty, Config/Security Hub if the brief expects it, and log retention.

**Networking and data transfer cost**
- NAT per AZ vs shared, and how much traffic could move to VPC endpoints instead of NAT processing charges.
- Cross-AZ traffic (DB, replicas, cache), cross-region replication transfer, and DX/VPN charges. Each one must be a cost line if it is material.

**Operations**
- Observability: metrics, logs, traces, alarms on the SLO signals (queue depth/age, replication lag, 5xx, saturation), and dashboards.
- Deploy path: ECR, image scanning, IaC, blue/green or rolling, and DB migrations.
- ECS vs EKS: the control plane, add-ons and upgrade cadence show up in both the bill and the FTE estimate, weighted by the team's stated experience.

**Diagram quality (rules from the brief)**
- Official AWS Architecture Icons for every AWS service. Grouped by region > VPC > AZ > subnet. Every component labeled with its concrete service and size.
- Title, legend, consistent flow direction, a caption stating what the diagram proves, and a generator overlap check of "none".
- Final diagrams = MVP diagrams + `final=True` components with the **same ids and names**, with final-only components visibly marked.
- Banned services (per the brief) are absent from the diagrams and cost. Final-only services (for example Redis) are absent from MVP.
- **Parity:** every cost line has a diagram component in the matching phase diagram, and every AWS diagram component has a cost line. Build this list explicitly: diagram ids/labels on one side, `cost/model.py` line names on the other, and the mismatches.

**Region and pricing**
- Every service and instance class exists in the stated region(s), including the DR region. Check this with web search or the AWS docs if you are unsure, and cite the source.
- Unit prices in `cost/model.py` give their source and date. Flag stale or unsourced prices. Don't invent prices. If you can't verify one, mark it "estimate to verify" and list the AWS Pricing Calculator inputs.

## 3. Report findings before fixing

Print a findings table, sorted by severity:

| ID | Severity (Blocker/Major/Minor) | Area | Finding | Evidence | Proposed fix | Files touched |

- **Blocker** = violates a hard constraint, fails the RPO/RTO or the 10x requirement, has a security hole, breaks diagram/cost parity, or makes an artifact fail to build or render.
- **Major** = a reviewer would challenge it, and the answer isn't in the pack.
- **Minor** = polish.

Label judgment calls as judgment calls. For any fix that changes a design decision (as opposed to a defect), name the rejected alternative and the measured reverse trigger.

## 4. Apply fixes (unless `audit-only`)

Work Blocker, then Major, then Minor. Change things only at the source:
- Diagram changes go in `diagrams/generate.py`. Keep ids stable. Add final-only components with `final=True`. Re-run until overlaps print "none".
- Sizing and price changes go in `cost/model.py`. Keep ECS and EKS on the same sizing. Then regenerate `cost/model_output.md`.
- Prose changes go in `docs/parts/*.md`: captions, sizing arithmetic, Postgres limits, rationale, and Q&A. When a cost total changes, grep `docs/parts/07-08-cost.md`, `09-rationale.md` and `10-11-qa-rec.md` for the old figure and update every mention.
- Keep every change minimal and in the existing code style.

## 5. Verify

1. `python cost/model.py > cost/model_output.md`, `python diagrams/generate.py` (overlaps "none"), `python docs/build.py`.
2. Every ```mermaid block in `docs/architecture-review.md` renders with mermaid v11. Extract each block to a temp `.mmd` and run `npx -y @mermaid-js/mermaid-cli@11 -i block.mmd -o block.svg`. If mmdc can't run here, say so and give the user the blocks to paste into mermaid.live. Delete the temp files afterwards.
3. Re-run the parity list from step 2 and confirm there are zero mismatches.
4. Grep the built doc for the banned service names and confirm they appear only in rejected-option or reverse-trigger text.
5. Check `git diff --stat` and make sure only source files, plus the outputs they generate, changed.

## 6. Final report

Keep it short:
- the fixed findings, by ID
- the findings left open and why (constraint conflict, needs a user decision, needs a price lookup)
- any cost totals that moved (old to new, MVP/Final, ECS/EKS, on-demand/1-yr)
- the verification results
