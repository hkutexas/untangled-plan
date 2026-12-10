# cycle-estimate example

The numbers below came from running `scripts/price.mjs` (heuristic version `2026-12-09.5`) on the breakdown shown here. They are illustrative. The script is authoritative: rerun it rather than copying these figures, and expect them to change when the priors change. None of these figures is a Cognition bill, an official quote, or a guaranteed ACU charge.

## Invocation

```text
@skills:cycle-estimate Build a CLI that converts a CSV file to JSON, with a README and a test run in CI.
```

No repository is attached, so the run is greenfield. No stack is named, so `stack` is null and confidence is medium at specificity 0.55. Every other override uses its default: Linux, standard test depth, preview deploy target, expected preset, premier-on-design-and-complex, Enterprise view, no dollar rate.

## Backlog at a glance

The backlog spans every complexity from 0 to 5 so the point scale is visible. It includes a premier design story (E2-S1, complexity 2) and a low-complexity standard implementation story (E2-S4, complexity 1).

| Epic | Story | Phase | Complexity | Points | Model |
| --- | --- | --- | ---: | ---: | --- |
| E1. Frame the work | E1-S1. Which Node.js version and install channel should the CLI support? | Discovery | 1 | 1 | Standard |
| E1. Frame the work | E1-S2. Choose the JSON shape for headerless and ragged rows | Brainstorming | 1 | 1 | Premier |
| E2. CSV to JSON conversion | E2-S1. Design the command flags and row-to-object mapping | Design | 2 | 2 | Premier |
| E2. CSV to JSON conversion | E2-S2. Plan the parser, writer, and fixture layout | Planning | 1 | 1 | Standard |
| E2. CSV to JSON conversion | E2-S3. Convert a headered CSV file to an array of JSON objects | Implementation | 3 | 3 | Standard |
| E2. CSV to JSON conversion | E2-S4. Write output to stdout or an --out file | Implementation | 1 | 1 | Standard |
| E2. CSV to JSON conversion | E2-S5. Stream large files without loading them into memory | Implementation | 4 | 5 | Premier |
| E2. CSV to JSON conversion | E2-S6. Parse RFC 4180 quoting, escaped quotes, embedded newlines, and CRLF | Implementation | 5 | 8 | Premier |
| E2. CSV to JSON conversion | E2-S7. Review and rework the converter against the fixtures | Review and rework | 2 | 2 | Standard |
| E2. CSV to JSON conversion | E2-S8. Golden-file tests for headers, quoting, and empty input | Testing | 2 | 2 | Standard |
| E3. Ship and operate | E3-S1. No shared automation beyond the CI test job | Automation | 0 | 0 | Standard |
| E3. Ship and operate | E3-S2. Run the test suite in GitHub Actions on every push | CI/CD and deployment | 2 | 2 | Standard |
| E3. Ship and operate | E3-S3. Write the README with install, usage, and examples | Docs and handoff | 1 | 1 | Standard |

## Breakdown JSON (step 3)

This is what the skill writes. There are no story points and no model tiers in it.

```json
{
  "title": "CSV to JSON CLI",
  "summary": "A single-command CLI that converts a CSV file to JSON, with a README and a CI test run.",
  "assumptions": {"greenfield": true, "repoSize": "unknown", "stack": null, "machine": "linux", "testDepth": "standard", "deployTarget": "preview", "promptQuality": "normal", "preset": "expected", "modelPolicy": "premier-on-design-and-complex", "dollarsPerAcu": null,
    "phases": ["discovery", "brainstorming", "design", "planning", "implementation", "review", "testing", "automation", "cicd", "docs"]},
  "specificity": 0.55,
  "unknowns": ["Which Node.js version and install channel the CLI must support", "Expected JSON shape for headerless or ragged rows"],
  "epics": [
    {"id": "E1", "name": "Frame the work", "outcome": "The open product decisions are settled before code starts.", "stories": [
      {"id": "E1-S1", "name": "Which Node.js version and install channel should the CLI support?", "phase": "discovery", "complexity": 1, "acceptance": "A written decision names the minimum Node.js version and the install command.", "source": "inferred"},
      {"id": "E1-S2", "name": "Choose the JSON shape for headerless and ragged rows", "phase": "brainstorming", "complexity": 1, "acceptance": "Two options are compared and one is recorded with sample output.", "source": "converts a CSV file to JSON"}]},
    {"id": "E2", "name": "CSV to JSON conversion", "outcome": "csv2json in.csv prints a correct JSON array for real-world CSV files.", "stories": [
      {"id": "E2-S1", "name": "Design the command flags and row-to-object mapping", "phase": "design", "complexity": 2, "acceptance": "A usage spec lists every flag, its default, and the mapping rules.", "source": "a CLI that converts a CSV file to JSON"},
      {"id": "E2-S2", "name": "Plan the parser, writer, and fixture layout", "phase": "planning", "complexity": 1, "acceptance": "A task list maps each module to its fixtures.", "source": "inferred"},
      {"id": "E2-S3", "name": "Convert a headered CSV file to an array of JSON objects", "phase": "implementation", "complexity": 3, "acceptance": "csv2json people.csv prints one object per row keyed by the header.", "source": "converts a CSV file to JSON"},
      {"id": "E2-S4", "name": "Write output to stdout or an --out file", "phase": "implementation", "complexity": 1, "acceptance": "csv2json in.csv --out out.json writes the same bytes stdout would.", "source": "a CLI"},
      {"id": "E2-S5", "name": "Stream large files without loading them into memory", "phase": "implementation", "complexity": 4, "acceptance": "A 1 GB fixture converts with resident memory under 200 MB.", "source": "inferred"},
      {"id": "E2-S6", "name": "Parse RFC 4180 quoting, escaped quotes, embedded newlines, and CRLF", "phase": "implementation", "complexity": 5, "acceptance": "Every RFC 4180 sample in the fixtures round-trips to the expected JSON.", "source": "converts a CSV file"},
      {"id": "E2-S7", "name": "Review and rework the converter against the fixtures", "phase": "review", "complexity": 2, "acceptance": "Review comments are resolved and the fixture suite still passes.", "source": "inferred"},
      {"id": "E2-S8", "name": "Golden-file tests for headers, quoting, and empty input", "phase": "testing", "complexity": 2, "acceptance": "npm test runs the golden files and fails on any diff.", "source": "a test run"}]},
    {"id": "E3", "name": "Ship and operate", "outcome": "Every push runs the tests in CI and a new user can install the CLI from the README.", "stories": [
      {"id": "E3-S1", "name": "No shared automation beyond the CI test job", "phase": "automation", "complexity": 0, "acceptance": "Omitted: the CI story already runs the tests and no other automation was requested.", "source": "inferred"},
      {"id": "E3-S2", "name": "Run the test suite in GitHub Actions on every push", "phase": "cicd", "complexity": 2, "acceptance": "A push shows a green CI check that ran npm test.", "source": "a test run in CI"},
      {"id": "E3-S3", "name": "Write the README with install, usage, and examples", "phase": "docs", "complexity": 1, "acceptance": "Following the README from a clean clone converts the sample file.", "source": "with a README"}]}
  ]
}
```

## Command (step 4)

```sh
node .agents/skills/cycle-estimate/scripts/price.mjs < breakdown.json
```

## Report (step 5)

### Cycle estimate: CSV to JSON CLI

A single-command CLI that converts a CSV file to JSON, with a README and a CI test run.

**Epics:** 3 · **Stories:** 13 · **Story points:** 29 · **Devin sessions:** 11 · **Confidence:** medium

**Model mix:** 75% of expected ACUs are premier-model work (88.3 ACUs). 25% are standard-model work (29.5 ACUs).

### Totals

|  | Low | Expected | High |
| --- | ---: | ---: | ---: |
| Story points | 29 | 29 | 29 |
| Tokens | 284,000 | 380,000 | 578,000 |
| ACUs | 83 | 117.8 | 188.5 |
| Premier ACUs | 62.3 | 88.3 | 141.4 |
| Standard ACUs | 20.7 | 29.5 | 47.1 |

Story points are Fibonacci sizes derived from complexity. Design, brainstorming, and complexity 4–5 stories are estimated as premier-model runs, with a 3× ACU factor and 1.75× output tokens. Enterprise consumes ACUs against the order form. Self-serve consumes included quota and then on-demand credits, and premier models draw quota at a higher per-token rate. This forecast is a planning proxy, not a Cognition bill, an official quote, or a guaranteed ACU charge. Heuristic version 2026-12-09.5.

Project-level lines (included in the totals above; story points unchanged):

| Line | Tokens (low / expected / high) | ACUs (low / expected / high) |
| --- | --- | --- |
| VM allowance (+5% of story ACUs) | 0 / 0 / 0 | 3.2 / 4.5 / 7.2 |
| Linux machine (no change) | 0 / 0 / 0 | 0 / 0 / 0 |
| Contingency (25% of ACUs and tokens) | 57,000 / 76,000 / 116,000 | 16.6 / 23.6 / 37.7 |

### Epics

#### E1. Frame the work

The open product decisions are settled before code starts.

**Stories:** 2 · **Story points:** 2 · **Premier stories:** 1 · **Expected tokens:** 24,000 · **Expected ACUs:** 5.2–7.2–11.6

| Story | Phase | Model | Session | Complexity | Points | Expected tokens | ACUs (low / expected / high) |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| E1-S1. Which Node.js version and install channel should the CLI support? | Discovery | Standard | S1 | 1 | 1 | 11,000 | 1.3 / 1.8 / 2.9 |
| E1-S2. Choose the JSON shape for headerless and ragged rows | Brainstorming | Premier | S2 | 1 | 1 | 13,000 | 3.9 / 5.4 / 8.7 |

#### E2. CSV to JSON conversion

csv2json in.csv prints a correct JSON array for real-world CSV files.

**Stories:** 8 · **Story points:** 24 · **Premier stories:** 3 · **Expected tokens:** 248,000 · **Expected ACUs:** 55.2–78.4–125.5

| Story | Phase | Model | Session | Complexity | Points | Expected tokens | ACUs (low / expected / high) |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| E2-S1. Design the command flags and row-to-object mapping | Design | Premier | S3 | 2 | 2 | 28,000 | 6.6 / 9.3 / 15 |
| E2-S2. Plan the parser, writer, and fixture layout | Planning | Standard | S4 | 1 | 1 | 11,000 | 0.8 / 1.2 / 1.9 |
| E2-S3. Convert a headered CSV file to an array of JSON objects | Implementation | Standard | S5 | 3 | 3 | 34,000 | 4.6 / 6.5 / 10.4 |
| E2-S4. Write output to stdout or an --out file | Implementation | Standard | S5 | 1 | 1 | 15,000 | 2.5 / 3.5 / 5.6 |
| E2-S5. Stream large files without loading them into memory | Implementation | Premier | S6 | 4 | 5 | 54,000 | 16.8 / 24 / 38.4 |
| E2-S6. Parse RFC 4180 quoting, escaped quotes, embedded newlines, and CRLF | Implementation | Premier | S7 | 5 | 8 | 67,000 | 20.1 / 28.5 / 45.6 |
| E2-S7. Review and rework the converter against the fixtures | Review and rework | Standard | S8 | 2 | 2 | 18,000 | 1.7 / 2.4 / 3.8 |
| E2-S8. Golden-file tests for headers, quoting, and empty input | Testing | Standard | S9 | 2 | 2 | 21,000 | 2.1 / 3 / 4.8 |

#### E3. Ship and operate

Every push runs the tests in CI and a new user can install the CLI from the README.

**Stories:** 3 · **Story points:** 3 · **Premier stories:** 0 · **Expected tokens:** 32,000 · **Expected ACUs:** 2.8–4.1–6.5

| Story | Phase | Model | Session | Complexity | Points | Expected tokens | ACUs (low / expected / high) |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| E3-S1. No shared automation beyond the CI test job | Automation | Standard | — | 0 | 0 | 0 | 0 / 0 / 0 |
| E3-S2. Run the test suite in GitHub Actions on every push | CI/CD and deployment | Standard | S10 | 2 | 2 | 21,000 | 2 / 2.9 / 4.6 |
| E3-S3. Write the README with install, usage, and examples | Docs and handoff | Standard | S11 | 1 | 1 | 11,000 | 0.8 / 1.2 / 1.9 |

### Sessions

| Session | Phase | Model | Stories | Points | Messages | ACUs (low / expected / high) | Band | Enterprise band |
| --- | --- | --- | --- | ---: | ---: | --- | --- | --- |
| S1. Discovery: Which Node.js version and install channel should the CLI support? | Discovery | Standard | E1-S1 | 1 | 2 | 1.3 / 1.8 / 2.9 | XS | XS |
| S2. Brainstorming: Choose the JSON shape for headerless and ragged rows | Brainstorming | Premier | E1-S2 | 1 | 2 | 3.9 / 5.4 / 8.7 | M | XS |
| S3. Design: Design the command flags and row-to-object mapping | Design | Premier | E2-S1 | 2 | 2 | 6.6 / 9.3 / 15 | M | XS |
| S4. Planning: Plan the parser, writer, and fixture layout | Planning | Standard | E2-S2 | 1 | 2 | 0.8 / 1.2 / 1.9 | XS | XS |
| S5. Implementation: Convert a headered CSV file to an array of JSON objects (+1 more) | Implementation | Standard | E2-S3, E2-S4 | 4 | 3 | 7.1 / 10 / 16 | M | S |
| S6. Implementation: Stream large files without loading them into memory | Implementation | Premier | E2-S5 | 5 | 3 | 16.8 / 24 / 38.4 | XL (warn) | S |
| S7. Implementation: Parse RFC 4180 quoting, escaped quotes, embedded newlines, and CRLF | Implementation | Premier | E2-S6 | 8 | 3 | 20.1 / 28.5 / 45.6 | XL (warn) | S |
| S8. Review and rework: Review and rework the converter against the fixtures | Review and rework | Standard | E2-S7 | 2 | 2 | 1.7 / 2.4 / 3.8 | S | XS |
| S9. Testing: Golden-file tests for headers, quoting, and empty input | Testing | Standard | E2-S8 | 2 | 2 | 2.1 / 3 / 4.8 | S | XS |
| S10. CI/CD and deployment: Run the test suite in GitHub Actions on every push | CI/CD and deployment | Standard | E3-S2 | 2 | 2 | 2 / 2.9 / 4.6 | S | XS |
| S11. Docs and handoff: Write the README with install, usage, and examples | Docs and handoff | Standard | E3-S3 | 1 | 2 | 0.8 / 1.2 / 1.9 | XS | XS |

### Phases

| Phase | Stories | Points | Premier | Prompt | Context | Tool results | Model output | ACUs (low / expected / high) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Discovery | 1 | 1 | 0 | 1,000 | 5,000 | 2,000 | 3,000 | 1.3 / 1.8 / 2.9 |
| Brainstorming | 1 | 1 | 1 | 1,000 | 5,000 | 2,000 | 5,000 | 3.9 / 5.4 / 8.7 |
| Design | 1 | 2 | 1 | 2,000 | 8,000 | 3,000 | 15,000 | 6.6 / 9.3 / 15 |
| Planning | 1 | 1 | 0 | 1,000 | 5,000 | 2,000 | 3,000 | 0.8 / 1.2 / 1.9 |
| Implementation | 4 | 17 | 2 | 8,000 | 47,000 | 38,000 | 77,000 | 44 / 62.5 / 100 |
| Review and rework | 1 | 2 | 0 | 2,000 | 8,000 | 3,000 | 5,000 | 1.7 / 2.4 / 3.8 |
| Testing | 1 | 2 | 0 | 2,000 | 8,000 | 6,000 | 5,000 | 2.1 / 3 / 4.8 |
| Automation (skipped: Omitted: the CI story already runs the tests and no other automation was requested.) | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 |
| CI/CD and deployment | 1 | 2 | 0 | 2,000 | 8,000 | 6,000 | 5,000 | 2 / 2.9 / 4.6 |
| Docs and handoff | 1 | 1 | 0 | 1,000 | 5,000 | 2,000 | 3,000 | 0.8 / 1.2 / 1.9 |
| Contingency (25%) | 0 | 0 | 0 | 5,000 | 25,000 | 16,000 | 30,000 | 16.6 / 23.6 / 37.7 |

Top drivers: preset expected → conservative (+59.9 ACUs); modelPolicy premier-on-design-and-complex → standard-only (-58.9 ACUs); promptQuality normal → vague (+14.1 ACUs).

## What the full reply adds

A real reply also lists every story under its epic table (phase, model tier, complexity, points, acceptance, source), the Assumptions section, and the How to run it list. For example, S5 is a Standard session ("an efficient SWE model is the planning assumption"), while S2, S3, S6, and S7 are Premier sessions ("select a frontier model"). S6 and S7 are flagged XL in the standard bands because each holds one premier implementation story that exceeds 20 expected ACUs on its own. They are S in the Enterprise 10x bands. The skill splits a story further only when the work itself is more than one session, not to shrink a band.
