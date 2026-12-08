# untangled-plan

Architecture and cost pack for replacing the BMC Helix suite (BHOM, ITSM/Remedy, Discovery, CMDB) on AWS.

| Artifact | Path |
|---|---|
| Full review document (deliverables 1-11, Mermaid diagrams, cost tables) | `docs/architecture-review.md` |
| Editable draw.io diagrams (official AWS icons, aws4 library) | `diagrams/logical-mvp.drawio`, `diagrams/logical-final.drawio`, `diagrams/infra-mvp.drawio`, `diagrams/infra-final.drawio` |
| Cost model (unit price x quantity, AWS Price List API 2026-12-07) | `cost/model.py` (output: `cost/model_output.md`) |

Regenerate after changing an assumption:

```
python cost/model.py > cost/model_output.md   # cost tables + TCO
python diagrams/generate.py                   # draw.io files (+ label-overlap check)
python docs/build.py                          # rebuild docs/architecture-review.md from docs/parts/
```
