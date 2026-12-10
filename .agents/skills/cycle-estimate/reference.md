# cycle-estimate reference

Priors for heuristic version `2026-12-09.5`. `scripts/price.mjs` implements every number on this page. When this page and the script disagree, the script wins. Every figure the skill produces is a planning estimate. It is not a Cognition bill, not an official quote, and not a guaranteed ACU charge.

## Official metering

Summarized from <https://docs.devin.ai/admin/billing/usage>.

- Usage follows the number and complexity of the actions Devin takes: planning, context gathering, task execution, browser actions, and code execution.
- Virtual-machine time is typically a small fraction of usage. The script models it as a separate VM allowance line.
- Waiting for the user, waiting for a test suite, and setting up or cloning repositories are not meaningful usage. The script prices none of them.
- Windows sessions use about 9% more than equivalent Linux sessions. macOS currently matches Linux (promotional launch pricing).
- Usage rises with task complexity, vague prompts, large context or codebase, more files touched, longer runtime, longer conversations, and more back-and-forth messaging.

## Model rates

Summarized from <https://docs.devin.ai/desktop/models> and <https://docs.devin.ai/desktop/fusion>.

- ACU consumption scales with the tokens used and with each model's rate.
- Fusion bills a frontier lead and an efficient sidekick, each at its own rate.
- Published examples used to set the prior: Claude Fable 5.2 at $8 per million input tokens and $40 per million output tokens, GPT-5.6 Sol at $5 and $30, and SWE-2.1 list price at $2 and $10.
- Frontier output list price is about 3–4× the SWE-2.1 list output price. The skill uses **3×** as the premier ACU factor.
- These list prices change, and promotions apply. The factor is a calibration prior, not a Cognition quote.

## Plans

- **Enterprise** consumes ACUs against the volume in the order form, at the order-form rate. Cognition does not publish an Enterprise price per ACU. Dollars appear in a report only when the user supplies a rate (`dollarsPerAcu`).
- **Self-serve** consumes the plan's included quota first, then prepaid on-demand credits. Premier models draw quota at a higher per-token rate. The script's `views.selfServe` splits expected story tokens into premier and standard for that view.

## Session size bands

A session's band is the larger of its ACU band and its user-message band. Story points do not set the band.

| Band | Standard ACUs | Enterprise ACUs (10x) | Expected user messages |
| --- | --- | --- | --- |
| XS | up to 2 | up to 20 | up to 2 |
| S | up to 5 | up to 50 | up to 4 |
| M | up to 10 | up to 100 | up to 8 |
| L | up to 20 | up to 200 | up to 15 |
| XL | above 20 | above 200 | above 15 |

- Expected user messages per session = 1 kickoff + 1 per story + 1 more per story at complexity 4 or 5.
- Warn when the standard band is L or XL. The script lists the reason in `flags`.

## Session packing

- Each session holds stories of one phase. Phases are packed in lifecycle order, and stories keep their epic order.
- A session closes when the next story would push its expected ACUs (after the premier factor) over 10. A single story above 10 gets its own session and a flag.
- Stories with 0 expected ACUs (complexity 0, or CI/CD with deploy target none) are not packed.
- A session is **Premier** when every story is premier, **Standard** when every story is standard, and **Mixed** otherwise.

## Story points

Story points are a planning size, separate from ACUs, tokens, and model tier.

| Complexity | 0 | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Story points | 0 | 1 | 2 | 3 | 5 | 8 |

Epic, phase, session, and project points are plain sums. Preset, test depth, deploy target, repo size, Windows, the VM allowance, contingency, and the premier factor never change points.

## Premier rule

With `modelPolicy` `premier-on-design-and-complex` (the default), the tier is decided in this order:

1. Complexity 0 → standard, at zero cost.
2. Phase `design` or `brainstorming` → premier, at any complexity.
3. Complexity 4 or 5 → premier.
4. Otherwise → standard.

A premier story's ACUs (low, expected, and high) are 3× the standard formula, and its model-output tokens are 1.75× the standard formula. Prompt, context, and tool-result tokens stay on the standard formula. `standard-only` makes every story standard with a factor of 1.

## ACU priors

Expected ACUs per story at complexity `c` (1–5), before preset, phase multipliers, and the premier factor. Complexity 0 is 0.

| Phase | Expected ACUs |
| --- | --- |
| discovery, brainstorming | 1.2 + 0.6c |
| design | 1.5 + 0.8c |
| planning, docs | 0.8 + 0.4c |
| implementation | 2 + 1.5c |
| review | 1 + 0.7c |
| testing | 1.2 + 0.9c |
| automation | 1 + 0.7c |
| cicd | 1.3 + 0.8c |

Order of operations for a story's ACUs:

1. Prior × preset (aggressive 0.75, expected 1, conservative 1.35).
2. × test depth on testing and automation stories (smoke 0.6, standard 1, strict 1.6).
3. × deploy target on cicd stories (none 0, preview 1, production 1.5).
4. Low = 70% of expected and high = 160% of expected. Round each to one decimal.
5. × premier factor (3 or 1) on all three columns.

## Token model

Expected tokens per story at complexity `c` (1–5). Complexity 0 is 0 tokens.

| Class | Expected tokens |
| --- | --- |
| Prompt | 800 + 400c |
| Context | 2,000 + 3,000c |
| Tool results | 1,000 + 2,500c for implementation, testing, automation, cicd; half that for other phases |
| Model output | 1,500 + 3,500c for implementation and design; 1,000 + 2,000c otherwise |

Multipliers, applied in this order:

1. Repo context, on the context class only: greenfield 1, small 1.3, medium 1.8, large 2.5, unknown 2.
2. Prompt quality, on every class: vague 1.2, normal 1, specific 0.9. This is the skill's own prior. Official guidance says vague prompts raise usage but gives no number.
3. Test depth on testing and automation stories, and deploy target on cicd stories, on every class (the same values as the ACU table).
4. Spread: low 75% and high 150% of expected.
5. Premier: model output × 1.75, after the spread.
6. Round each class to the nearest thousand. A story's total is the sum of its rounded classes.

The preset scales ACUs, not tokens. It reaches tokens only through the contingency percentage.

## Project-level lines

Applied after summing the rounded story values, in this order. They change tokens and ACUs, never story points.

1. **VM allowance:** +5% of story ACUs, on each column. No tokens.
2. **Windows:** +9% of (story ACUs + VM allowance). macOS and Linux: no change. No tokens.
3. **Contingency** for failed attempts and prompt repair: aggressive 15%, expected 25%, conservative 40%. Vague prompt quality adds 15 points. Specific subtracts 5 points. The floor is 10%. It applies to the ACUs after lines 1–2 and to story tokens by class.
4. **Confidence:**
   - Specificity below 0.45: **low**. The high column of the token and ACU totals grows by an extra 25%, shown as its own line.
   - Specificity at or above 0.75, with a known stack (`assumptions.stack`) or an inspected repo (`assumptions.repoInspected` on a brownfield run): **high**.
   - Anything else: **medium**.

The final premier and standard ACUs split the final total in proportion to the story-level premier and standard ACUs, column by column. The pre-line premier and standard ACUs add up to the story ACU subtotal exactly.

## Top drivers

The script reprices the breakdown with each alternative value of repo size, machine, test depth, deploy target, preset, model policy, and prompt quality. It reports the three inputs whose best alternative moves expected ACUs the most (`topDrivers`).

## Unofficial rule of thumb

Describing one ACU as roughly a quarter hour of active Devin work is an informal heuristic. It is not documented by Cognition and is not an input to any of this math.
