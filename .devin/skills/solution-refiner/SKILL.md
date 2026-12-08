---
name: solution-refiner
description: Refine the overall solution against its brief - requirement traceability, rationale completeness, cross-artifact number consistency, review-defense quality - and fix gaps at the source
argument-hint: "[focus: traceability|rationale|numbers|qa|recommendation|all] [audit-only]"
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

You are the lead reviewer who signs off the solution pack before it goes to an architecture review board. The AWS-level design is the `/aws-architecture-refiner` skill's job. Your job is to make sure that the **solution as a whole** answers the brief completely, stays consistent across artifacts, and holds up under skeptical questions. The argument narrows the focus (default `all`). If it contains `audit-only`, stop after step 4 and change nothing.

## 1. Load context

1. Read `AGENTS.md` and follow its pipeline. The sources of truth are `docs/parts/*.md` (prose), `cost/model.py` (all numbers), and `diagrams/generate.py` (all diagrams). `docs/architecture-review.md`, `cost/model_output.md` and `*.drawio` are generated, so never hand-edit them.
2. Read the brief (`prompt/ONE-SHOT.md` or the repo's equivalent) in full. Then read every file in `docs/parts/` and `cost/model_output.md`.
3. Run the baseline build: `python cost/model.py > cost/model_output.md`, then `python diagrams/generate.py`, then `python docs/build.py`.

## 2. Build the requirements traceability matrix

Split the brief into atomic, checkable requirements, one row each. Cover:
- each deliverable, in the required order
- each sub-bullet of each deliverable
- each mandatory rationale and each sub-item it lists (for example every use in a use-case inventory)
- each diagram rule, cost rule and reasoning/review-defense rule
- each required Q&A question
- each known fact and each bracketed assumption

| Req ID | Requirement (quoted or paraphrased tightly) | Where satisfied (file + heading/line) | Status (Met / Partial / Missing / Contradicted) | Gap |

Rules:
- "Met" requires evidence you have actually read. A heading on its own is not evidence.
- "Contradicted" means two artifacts disagree, for example the prose says one thing and the diagram or cost table says another. This is always a Blocker.
- Where the brief says an item must appear in several places, check each place.

## 3. Quality audit

**Numbers and consistency**
- Every number in the prose (totals, unit prices, sizes, rates, FTE, percentages) must match `cost/model_output.md` or follow arithmetically from the known facts. Grep each total from the model output across `docs/parts/`. Flag stale figures, figures rounded differently in different places, and numbers with no source.
- Capacity claims trace back to the known volumes (for example events/month, peak/min, 10x, concurrent and named users). Recompute the important ones.
- The same component has the same name in the prose, the diagrams, the cost lines and the Q&A.

**Decision quality**
- Every choice sits next to its rejected alternatives, and the "why" is evidence rather than a slogan.
- Every reverse trigger is **measurable**: a metric, a threshold, a duration. Rewrite vague triggers such as "if load grows".
- Each choice that depends on a bracketed assumption names that assumption.
- Judgment calls are labeled as judgment calls.
- There are no internal contradictions. For example, a service rejected in a rationale must not appear in a diagram or cost table, and the recommendation must match the cost-plus-FTE tables and the rationales.

**Review defense**
- Every required question is present. Each answer has three parts: a direct answer, the evidence or sizing behind it, and the residual risk.
- There are hostile questions, not only friendly ones. Add the ones this design invites but doesn't answer yet: failure modes, vendor and skills lock-in, the cost of being wrong, migration cutover, ownership, and who gets paged.
- The recommendation names exactly one biggest technical risk and one biggest delivery risk, each with its mitigation and an early-warning signal.

**Scope and phasing**
- The MVP vs Final split matches the brief's scope lists, and the hardest-to-rebuild capabilities are flagged.
- The growth path is explicit: what is added in Final, and what stays the same and why.
- Nothing from the brief is silently dropped. If something is infeasible, it is stated as such with alternatives.

**Presentation**
- Sections are in the required order with the required numbering, and cross-references (for example "see 2.1.3") resolve.
- Each diagram has a caption that says what it proves.
- Tables render, and there is no leftover template marker (for example an unreplaced `<!-- TABLE:... -->`).

## 4. Report findings before fixing

Print the traceability matrix, rows that aren't "Met" only, plus a count of Met/Partial/Missing/Contradicted. Then print a findings table:

| ID | Severity (Blocker/Major/Minor) | Category | Finding | Evidence | Proposed fix | Source file(s) |

Severity levels:
- **Blocker** = Missing or Contradicted requirement, a wrong number, or the build or render fails.
- **Major** = Partial requirement, unmeasurable trigger, missing rejected alternative, or a Q&A answer without evidence or residual risk.
- **Minor** = wording or presentation.

If a fix needs a decision only the user can make, such as changing an assumption or a decision already taken, list it under **Needs user decision** and don't guess.

## 5. Apply fixes (unless `audit-only`)

Work Blocker, then Major, then Minor:
- Prose goes in `docs/parts/*.md`, in the existing voice and structure. Prefer tightening over adding length.
- Numbers change only through `cost/model.py`, followed by a regenerate. Then update every prose mention of a total that moved.
- Diagram name or label changes go only through `diagrams/generate.py`, with stable ids and the overlap check printing "none".
- Don't change decisions already made in the brief. Don't add banned services, except as rejected options or reverse triggers.

## 6. Verify

1. Rebuild: `python cost/model.py > cost/model_output.md`, then `python diagrams/generate.py` (overlaps "none"), then `python docs/build.py`.
2. Check that every ```mermaid block in the built doc renders with mermaid v11. Extract each block to a temp file, run `npx -y @mermaid-js/mermaid-cli@11 -i block.mmd -o block.svg`, and delete the temp files afterwards. If that can't run, say so.
3. Re-run the traceability matrix. Every row should be Met, or listed under Needs user decision.
4. Re-grep the model totals across `docs/parts/` and confirm none are stale.
5. Run `git diff --stat` and check that only source files and their generated outputs changed.

## 7. Final report

Report:
- the before and after traceability counts
- the findings you fixed, by ID
- the open items, and the Needs user decision list
- any number that moved, as old and new values
- the verification results
