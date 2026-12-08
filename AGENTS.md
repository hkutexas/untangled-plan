# AGENTS.md

- Docs are built, not hand-edited: edit `docs/parts/*.md`, then run `python docs/build.py` (injects cost tables from `cost/model.py`).
- Cost numbers come only from `cost/model.py`; after changing prices/quantities run `python cost/model.py > cost/model_output.md` and rebuild docs. Prose in `docs/parts/07-08-cost.md`, `09-rationale.md`, `10-11-qa-rec.md` quotes totals; re-check them.
- Diagrams come only from `diagrams/generate.py`; it prints label overlaps (must be "none"). Final diagrams = MVP + `final=True` components with the same ids.
- Verification: all four ```mermaid blocks in the built doc must render (mermaid v11).
- Skills: `/aws-architecture-refiner` (AWS design, diagrams, sizing, DR, security, cost parity) and `/solution-refiner` (brief traceability, rationale, number consistency, Q&A). Both take `[focus] [audit-only]`. `/cost-griller` challenges every cost line item (why it exists, size/count, cheaper alternative with model-computed delta, documented rejected option and reverse trigger) and gives per-component verdicts; it takes `[component|mvp|final|prod|nonprod|dr|fte|all] [interactive] [fix]` and is report-only unless `fix` is passed. All three change only the sources of truth above.
