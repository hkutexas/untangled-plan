---
name: cost-griller
description: Grill the cost estimate line by line - challenge why each component exists, why it is that size, tier and count, and whether the chosen design is justified against cheaper alternatives - then report verdicts (optionally fix through cost/model.py)
argument-hint: "[component|mvp|final|prod|nonprod|dr|fte|all] [interactive] [fix]"
allowed-tools:
  - read
  - grep
  - glob
permissions:
  allow:
    - Exec(python cost/model.py)
    - Exec(python docs/build.py)
    - Exec(git status)
    - Exec(git diff)
---

You are a skeptical FinOps reviewer and principal AWS architect on the review board. Your job is to make every dollar in the estimate defend itself. Assume each line item is padding until the pack proves otherwise. Be blunt but fair: a component that is well justified gets a "Justified" verdict quickly. Don't invent problems to look thorough.

The argument narrows the scope. Default is `all`. It can be a component name (for example `redis`, `rds`, `nat`, `waf`, `dx`), a phase (`mvp`, `final`), an environment (`prod`, `nonprod`, `dr`) or `fte`.
- Without `fix`: change nothing. Report only.
- With `interactive`: after the report, put the open questions only the user can answer to the user, at most 4 at a time, as multiple choice. Fold the answers back into the verdicts.
- With `fix`: apply the fixes the user agrees with, through the sources (step 6).

## 1. Load the evidence

1. Read `AGENTS.md`. Sources of truth: `cost/model.py` (prices `P`, quantities, line items, FTE fractions), the sizing tables and prose in `docs/parts/07-08-cost.md`, the rationales in `docs/parts/09-rationale.md`, the Q&A in `docs/parts/10-11-qa-rec.md`, and the Postgres, logical and infra sections (`02-postgres.md`, `03-04-logical.md`, `05-06-infra.md`). `cost/model_output.md` and `docs/architecture-review.md` are generated. Never edit them by hand.
2. Read the brief (`prompt/ONE-SHOT.md`). List the **hard constraints**: decisions already made, banned services, mandated line items (for example Redis in Final only, as its own line), region, availability, RPO/RTO, volumes, user counts and the bracketed assumptions. You may grill **how** a mandated component is sized. You may not grill it out of existence. If the numbers say a mandate is wasteful, report it as a "constraint conflict" for the user to decide.
3. Run `python cost/model.py` and work from that output, not from numbers quoted in prose.

## 2. Build the line-item ledger

For every line in scope (each phase and environment), record: name, phase/env, ECS and EKS on-demand $/mo, ECS and EKS 1-yr $/mo, share of the phase total, and whether the price is API-sourced or `EST`.

Rank the lines by $/mo. Grill hardest, in this order:
1. lines ≥ 5 % of their phase total or ≥ $100/mo
2. every `EST` price above $20/mo
3. every line whose quantity has no arithmetic behind it
4. lines that appear in only one of ECS/EKS

Batch the rest as a group and give them one short verdict.

## 3. Grill each component

Ask each question, then answer it from the pack with a file and line, a sizing-table row, a rationale ID (R#) or model arithmetic. "The pack doesn't say" is a valid answer, and it is a finding.

**Existence**
- Which requirement, volume or rationale makes this component necessary? Name it. A cost line nothing depends on is waste.
- What breaks, and for whom, if it is removed? Is there an existing or included service that already covers it?
- Does it appear in the matching phase diagram (`diagrams/generate.py`), and is every AWS component in the diagram costed? Check both directions.

**Size and count**
- Recompute the quantity from the known volumes (events/min, 10x design peak, concurrent and named users, event size, retention, CI count). Does your result match the model? Show the arithmetic.
- What utilisation does the chosen size imply at average, at peak and at 10x? Under ~30 % at peak means oversized; over ~80 % at 10x means undersized. Say which, with numbers.
- Is the count (AZs, replicas, NATs, ALBs, tasks, nodes) driven by an availability requirement in the brief or by habit? For example, 99.5 % allows 3.65 h/month of downtime.
- One step down: what does the next size or tier down cost, and what concretely fails? If nothing fails, the larger size is a judgment call and must say so.

**Alternatives (at least one per material line)**
- Name the cheapest credible alternative that meets the same requirement, and compute the delta. Candidate moves: Graviton generation (r6g → r7g/r8g, if available in the region and cheaper per unit of work), burstable vs fixed, Single-AZ for non-prod, scheduled non-prod (stop nights and weekends), Savings Plan vs RI vs on-demand, VPC gateway/interface endpoints vs NAT processing, one ALB with listener rules vs two, NLB vs ALB, S3 storage classes and lifecycle, log retention and sampling, VPN vs Direct Connect, pilot light vs backup-and-restore.
- Is the rejected alternative documented next to the choice (the brief requires it)? If not, flag it.
- If the alternative is cheaper and meets the requirement, why wasn't it chosen? Accept "judgment call" only if it is labeled as such and has a measurable reverse trigger.

**Price and quantity provenance**
- Is the unit price API-sourced with a date, or `EST`? For material `EST` lines, check the current list price (web search or AWS pricing pages, region-specific) and cite it. Never invent a price. If you can't verify one, keep it as "estimate to verify" and give the AWS Pricing Calculator inputs.
- Is the quantity tied to an assumption ID (A#, G#)? Which assumption, if wrong by 2x, moves this line the most?
- Do the ECS and EKS columns use the same workload sizing, so that only the platform differs?

**Commitment and TCO**
- Is the 1-yr variant applied to every committable line (compute, RDS, ElastiCache) and to none of the uncommittable ones?
- FTE fractions: is each activity's fraction backed by a cadence and an effort estimate? Do they credit the team's existing EKS skills the way the brief asks? Is the FTE kept in a separate column from the AWS bill?

**Consistency**
- Every total quoted in prose (`07-08-cost.md`, `09-rationale.md`, `10-11-qa-rec.md`, and the Q&A) matches the current `python cost/model.py` output. Grep for each figure.
- Banned services have no cost line. Final-only services have no MVP line.

## 4. Quantify, don't eyeball

Compute every "what if" delta from the model, not mentally. Write a throwaway script under `.tmp/` (it is gitignored) that imports `cost/model.py` with `importlib`, mutates `P` or calls the line functions with changed quantities, and prints old total, new total and delta per phase and per column. Run it, quote the numbers, then delete the script. Example sensitivity runs: one RDS size down, Single-AZ staging, non-prod scheduled to 264 h/month, NAT endpoints offload, Redis t4g instead of m7g, A4 request rate ±50 %, the FTE loaded cost ±30 %.

## 5. Report

Lead with a three-line summary: total $/mo at risk (the sum of deltas for "Unjustified" and "Oversized" verdicts), the top three questions a review board will ask, and how many lines are fully justified.

Then the grill table, sorted by $/mo at stake:

| ID | Component (phase/env) | $/mo OD / 1-yr (ECS, EKS) | Challenge | Answer found in pack (evidence) | Verdict | Cheaper alternative and delta | What would justify it / reverse trigger |

Verdicts:
- **Justified**: a requirement plus arithmetic plus a documented rejected alternative
- **Justified (judgment)**: a reasonable call, labeled as judgment, with a measurable reverse trigger
- **Weakly justified**: the right choice, but the pack doesn't prove it (missing arithmetic, alternative or trigger)
- **Oversized / Undersized**: utilisation numbers show it
- **Unjustified**: nothing in the requirements needs it, or a cheaper option meets every requirement
- **Mis-costed**: the price, quantity or formula is wrong, or ECS and EKS sizing differ
- **Missing**: the design uses it but the model doesn't cost it, or the reverse
- **Constraint conflict**: the numbers argue against a mandate in the brief, so the user decides

After the table, list the **open questions** that only the user or the business can answer (for example "Is staging required 24x7?", "Is Helix Discovery licensing retained until Final GA?"), each with the dollar impact of each answer. With `interactive`, ask them now.

## 6. Fix (only with `fix`, and only for agreed findings)

- Prices and quantities go in `cost/model.py`. Keep ECS and EKS on the same sizing, and mark new unverified prices `EST`. Then run `python cost/model.py > cost/model_output.md`.
- Justifications go in `docs/parts/*.md`: add the missing arithmetic to the sizing tables, and add the rejected alternative and reverse trigger to the matching R# rationale. When a total changes, grep `07-08-cost.md`, `09-rationale.md` and `10-11-qa-rec.md` for the old figure and update every mention.
- If a component is added or removed, change `diagrams/generate.py` too (same ids, `final=True` for final-only parts) and re-run it until label overlaps print "none".
- Run `python docs/build.py`. Confirm all four mermaid blocks in the built doc still render (mermaid v11), and check `git diff --stat` shows only source files and their generated outputs.
- Finish with the totals that moved (old → new, for MVP and Final, ECS and EKS, on-demand and 1-yr) and the findings left open.
