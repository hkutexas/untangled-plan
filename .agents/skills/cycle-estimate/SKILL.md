---
name: cycle-estimate
description: >-
  Estimates tokens, story points, and Devin ACUs for a full software
  lifecycle from a project prompt, including named epics and stories.
  Prices design, brainstorming, and other complex stories as premier-model
  work. Use when the user asks what a project will cost to design, build,
  test, automate, or deploy with Devin, or asks for an ACU, token,
  story-point, epic, or story estimate from a prompt.
argument-hint: <project description to estimate>
---

# Cycle estimate

Estimate the full development lifecycle of the software described in $ARGUMENTS, as if Devin does the work. Name every epic and every story. Size each story by complexity. Let the pricer assign story points, model tiers, tokens, and ACUs.

Every number is an estimate. Never present a figure as Cognition's bill, an official quote, or a guaranteed ACU charge.

Supporting files, one level deep:

- [reference.md](reference.md): official metering notes, model-rate notes, priors, bands, and rounding.
- [examples.md](examples.md): a worked CSV-to-JSON example with the invocation and the report tables.
- [scripts/price.mjs](scripts/price.mjs): the pricer. Node, no dependencies.

## Procedure

1. Read .agents/skills/cycle-estimate/reference.md.
2. Read $ARGUMENTS. For a brownfield repo, inspect the repository structure before naming scope.
3. Write the epic and story breakdown as JSON. Set complexity on every story. Do not calculate story points, model tiers, ACUs, or token totals in this step.
4. Run `node .agents/skills/cycle-estimate/scripts/price.mjs` with that JSON on stdin.
5. Reply in the session with the report template, using the script's numbers verbatim, including story points and model tier.
6. Stop.

## Specifications

### How to break down the work

An **epic** is a product or delivery outcome with a specific name, such as "Guest checkout" or "Migrate billing off the legacy gateway". An epic is not a lifecycle phase and not a label like "Backend".

A **story** is one Devin-sized slice with a specific name, such as "Reject expired invite tokens". A story belongs to exactly one epic and exactly one lifecycle phase.

Phase keys: `discovery`, `brainstorming`, `design`, `planning`, `implementation`, `review` (review and rework), `testing`, `automation`, `cicd` (CI/CD and deployment), `docs` (docs and handoff).

Breakdown rules:

- Derive epics from seams in $ARGUMENTS: each major surface, integration, data store, and migration. Add one delivery epic named "Ship and operate" for CI/CD, shared automation, and handoff when those phases are included.
- Put discovery and brainstorming in an epic named "Frame the work" when product decisions are still open. When a decision belongs to one feature, attach that story to the feature epic.
- Cover every included phase with at least one story. When a phase does not apply, emit one story with complexity 0 and a one-line reason in `acceptance` (or an optional `reason` field).
- Complexity is an integer from 1 to 5. Complexity 0 is only for an omitted phase. Set it from the work in that story:
  - 1: a tiny, well-known change with one clear acceptance check.
  - 2: a small change in one area, little uncertainty.
  - 3: a normal feature slice across a few files or one integration.
  - 4: a cross-cutting slice, a migration step, or notable uncertainty.
  - 5: the largest slice that still belongs in one Devin session. Split anything larger into more stories instead of going past 5.
- Split a story that would be a multi-day effort into smaller named stories.
- Keep the backlog concrete. A single-command CLI often lands around 1–3 epics and 6–14 stories. A small CRUD app with auth often lands around 4–8 epics and 16–35 stories. A vague description gets a short backlog and a low confidence flag.
- Each story records a `source`: a short quote from $ARGUMENTS, `repo`, or `inferred` when the story completes the lifecycle (tests, CI, docs) rather than something the user named.
- Each story has a one-line `acceptance` check Devin can demonstrate.
- Open questions become discovery stories whose names state the question, and they also appear in `unknowns`.
- Leave model tier out of the JSON. Under the default policy the script marks a story premier when its phase is design, its phase is brainstorming, or its complexity is 4 or 5. Every other priced story is standard. Complexity 0 stays standard at zero cost.

Story points are not a field in this JSON. The script assigns them from complexity:

| Complexity | 0 | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Story points | 0 | 1 | 2 | 3 | 5 | 8 |

### Breakdown JSON

```json
{
  "title": "string",
  "summary": "one sentence",
  "assumptions": {
    "greenfield": true,
    "repoSize": "unknown",
    "repoInspected": false,
    "stack": null,
    "machine": "linux",
    "testDepth": "standard",
    "deployTarget": "preview",
    "promptQuality": "normal",
    "preset": "expected",
    "modelPolicy": "premier-on-design-and-complex",
    "planView": "enterprise",
    "dollarsPerAcu": null,
    "phases": ["discovery", "brainstorming", "design", "planning", "implementation", "review", "testing", "automation", "cicd", "docs"]
  },
  "specificity": 0.0,
  "unknowns": ["string"],
  "epics": [
    {
      "id": "E1",
      "name": "string",
      "outcome": "string",
      "stories": [
        {
          "id": "E1-S1",
          "name": "string",
          "phase": "design",
          "complexity": 3,
          "acceptance": "string",
          "source": "string"
        }
      ]
    }
  ]
}
```

- Set `specificity` from 0 to 1. Use about 0.3 when the description has no stack and no acceptance bar, about 0.6 for a normal feature description, and about 0.85 when stack, scope, and done-ness are explicit.
- Set `promptQuality` to `vague`, `normal`, or `specific` from the same evidence.
- Set `stack` to the stack the description names, or `null`. Set `repoInspected` to `true` only after inspecting a brownfield repo. Confidence uses both.
- `planView` is `enterprise` or `self-serve`. `dollarsPerAcu` is a number only when the user gave an order-form rate.
- Ids are unique across epics and stories.

The script exits non-zero on a missing phase, a story with no epic, a complexity outside 0–5, an unknown `modelPolicy`, or a duplicate id. Fix the JSON and rerun. Do not work around the error.

### Report template

Keep every epic name and every story name. Include the counts, the names, the story points, and the model tier. Field names in backticks are keys in the script output.

```markdown
# Cycle estimate: {title}

{summary}

**Epics:** {n} · **Stories:** {n} · **Story points:** {n} · **Devin sessions:** {n} · **Confidence:** {high|medium|low}

**Model mix:** {n}% of expected ACUs are premier-model work ({n} ACUs). {n}% are standard-model work ({n} ACUs).

## Totals

|  | Low | Expected | High |
| --- | ---: | ---: | ---: |
| Story points | | | |
| Tokens | | | |
| ACUs | | | |
| Premier ACUs | | | |
| Standard ACUs | | | |
| Dollars | | | |
```

- Counts come from `counts`, the model mix from `modelMix`, and the table from `totals`.
- Story points are a single size, so the low, expected, and high columns are the same number.
- Omit the dollars row when no rate was supplied (`totals.dollars` is null).

Under the table, state all of the following:

- Story points are Fibonacci sizes derived from complexity.
- Design, brainstorming, and complexity 4–5 stories are estimated as premier-model runs, with a 3× ACU factor and 1.75× output tokens.
- Enterprise consumes ACUs against the order form.
- Self-serve consumes included quota and then on-demand credits, and premier models draw quota at a higher per-token rate. Quote `views.selfServe` for the premier and standard token split.
- This forecast is a planning proxy, not a Cognition bill, an official quote, or a guaranteed ACU charge.
- The heuristic version from the script (`heuristicVersion`).

Then show each entry in `projectLines`: the VM allowance, the Windows +9% line when the machine is Windows, contingency, and the low-confidence widening when present. Those lines adjust tokens and ACUs. They do not change story points.

#### Epics

For each entry in `epics`:

```markdown
### {id}. {name}

{outcome}

**Stories:** {count} · **Story points:** {n} · **Premier stories:** {n} · **Expected tokens:** {n} · **Expected ACUs:** {low–expected–high}

| Story | Phase | Model | Session | Complexity | Points | Expected tokens | ACUs (low / expected / high) |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| {id}. {name} | | Premier or Standard | | | | | |
```

Under each table, list every story:

- **{id}. {name}.** Phase. Model tier. Complexity {n}, {n} story points. Acceptance: {acceptance}. Source: {source}.

Show a story with no session (zero ACUs) as "—" in the Session column.

#### Sessions

For each entry in `sessions`, give: name, phase, model tier, story ids, story points, expected user messages, ACU low/expected/high, and size band (XS, S, M, L, or XL). Warn when the band is L or XL, and quote the session's `flags`.

- A session's model tier is Premier when every story in it is premier, Standard when every story is standard, and Mixed when it contains both.
- Prefer the script's packing, which keeps a session to one phase.
- Standard bands: XS up to 2 ACUs, S up to 5, M up to 10, L up to 20, XL above 20.
- For an Enterprise plan view, also give `enterpriseBand`, which uses the 10x ACU thresholds. User-message thresholds stay the same.
- The session band is the larger of the ACU band and the message band. Story points do not set the band.

#### Phases

A table of all ten phases plus contingency, from `phases`: story count, story points, premier story count, expected tokens by class (prompt, context, tool results, model output), and ACU low/expected/high.

- A skipped phase shows 0 points and the reason from its zero-complexity story.
- A zero-cost phase (CI/CD with deploy target none) keeps its points and shows the script's reason.
- Contingency shows 0 story points.

#### Assumptions

- Unknowns, inferred stories (`inferredStories`), the repo-size multiplier, test depth, deploy target, prompt quality, model policy, and the confidence reason (`confidence.reason`).
- The three inputs that move this estimate the most, from `topDrivers`, with each alternative and its ACU delta.
- The point scale in one line: 1, 2, 3, 5, 8 from complexity 1 through 5.
- The premier rule in one line: design and brainstorming at any complexity, plus every story at complexity 4 or 5, priced at 3× ACUs and 1.75× output tokens.

#### How to run it

An ordered list of the sessions. Each item is a Devin prompt seed: the goal, the story ids in scope, the story points in that session, the acceptance check, and which model to select.

- For a Premier session, say to select a frontier model.
- For a Standard session, say an efficient SWE model is the planning assumption.
- For a Mixed session, say to use Fusion: a frontier lead for the design and complex stories, and the efficient sidekick for the routine stories in that session.

### Invariants

- The script is the only source of story points, model tiers, token totals, and ACU totals.
- Story points follow the complexity scale exactly and ignore model tier.
- Under `premier-on-design-and-complex`, design stories, brainstorming stories, and stories at complexity 4 or 5 are premier. Other priced stories are standard.
- Under `standard-only`, every story is standard and the premier factor is 1.
- Premier expected ACUs are 3× the standard formula. Premier model-output tokens are 1.75× the standard formula. Low and high stay proportional.
- Epic story points, phase story points, and the project story-point total equal the sum of their stories.
- Premier ACUs plus standard ACUs equal the ACU total before the VM, Windows, and contingency lines (`storySubtotal`). After those lines, the report still shows how much of the final expected ACUs came from premier stories (`totals.premierAcus`).
- Low is less than or equal to expected, and expected is less than or equal to high, on every token and ACU row.
- Every included phase appears in the report.
- The reply contains the epic count, each epic name, the story count, each story name, each story's points, and each story's model tier.

## Advice

- Read reference.md while estimating. Follow its priors exactly. The script is authoritative when the prose and the script disagree.
- Choose complexity from the story's scope, then let the script assign points and model tier.
- Design sessions are premier even when the slice is small.
- When piping is awkward (for example in PowerShell), write the JSON to a temporary file and pass its path as the first argument: `node .agents/skills/cycle-estimate/scripts/price.mjs breakdown.json`. Delete the file afterwards.
- See [examples.md](examples.md) for a complete breakdown and report.

## Forbidden actions

- Do not invent a story-point, model tier, ACU, or token total the script did not print.
- Do not put story points or model tier in the breakdown JSON.
- Do not convert story points to ACUs, or tokens to ACUs, with a fixed ratio.
- Do not apply the 3× premier factor to story points.
- Do not price idle time, waiting on the user, waiting on tests, or repo clone time.
- Do not state a public price per ACU. Dollars appear only when the user supplied a rate.
- Do not present any figure as Cognition's bill, an official quote, or a guaranteed ACU charge.
- Do not start implementing the project described in $ARGUMENTS.

## Required from user

The project description arrives as $ARGUMENTS. That text is the only required input. It is the software to estimate, in plain language.

If $ARGUMENTS is empty, ask for the project description and wait.

Optional overrides may appear in the same message. When an override is absent, use the default:

| Override | Values | Default | JSON field |
| --- | --- | --- | --- |
| Greenfield or brownfield | greenfield, brownfield | Brownfield when this session has a code repository, otherwise greenfield | `greenfield` |
| Repo size, when brownfield and the repo cannot be inspected | small, medium, large, unknown | unknown | `repoSize` |
| Stack | free text | Whatever the description names | `stack` |
| Devin machine | Linux, macOS, Windows | Linux | `machine` |
| Plan view to emphasize | Enterprise ACUs, self-serve quota | Enterprise. Always compute both views. | `planView` |
| Dollars per ACU from an Enterprise order form | number | Blank. Leave dollars out of the report when blank. | `dollarsPerAcu` |
| Test depth | smoke, standard, strict | standard | `testDepth` |
| Deploy target | none, preview, production | preview | `deployTarget` |
| Budget preset | aggressive, expected, conservative | expected. Use conservative when the user asks for a safe budget. | `preset` |
| Model policy | premier-on-design-and-complex, standard-only | premier-on-design-and-complex | `modelPolicy` |
| Phases | discovery, brainstorming, design, planning, implementation, review and rework, testing, automation, CI/CD and deployment, docs and handoff | All ten | `phases` |

The user does not provide epics, stories, complexities, story points, or model tiers. The skill names the epics and stories and sets a complexity on each story. The script assigns story points and the model tier.
