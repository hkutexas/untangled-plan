#!/usr/bin/env node
// cycle-estimate pricer. Reads breakdown JSON on stdin (or a file path argument),
// writes priced JSON on stdout. No dependencies. Every figure is a planning estimate.
import { readFileSync } from 'node:fs';

const HEURISTIC_VERSION = '2026-12-09.5';
const PREMIER_ACU_FACTOR = 3;
const PREMIER_OUTPUT_TOKEN_FACTOR = 1.75;

const PHASES = ['discovery', 'brainstorming', 'design', 'planning', 'implementation', 'review', 'testing', 'automation', 'cicd', 'docs'];
const PHASE_LABELS = {
  discovery: 'Discovery', brainstorming: 'Brainstorming', design: 'Design', planning: 'Planning',
  implementation: 'Implementation', review: 'Review and rework', testing: 'Testing',
  automation: 'Automation', cicd: 'CI/CD and deployment', docs: 'Docs and handoff',
};
const POINTS = [0, 1, 2, 3, 5, 8];
const ACU_PRIORS = {
  discovery: [1.2, 0.6], brainstorming: [1.2, 0.6], design: [1.5, 0.8],
  planning: [0.8, 0.4], docs: [0.8, 0.4], implementation: [2, 1.5], review: [1, 0.7],
  testing: [1.2, 0.9], automation: [1, 0.7], cicd: [1.3, 0.8],
};
const TOOL_HEAVY = new Set(['implementation', 'testing', 'automation', 'cicd']);
const OUTPUT_HEAVY = new Set(['implementation', 'design']);
const ACU_SPREAD = { low: 0.7, high: 1.6 };
const TOKEN_SPREAD = { low: 0.75, high: 1.5 };
const REPO_CONTEXT = { greenfield: 1, small: 1.3, medium: 1.8, large: 2.5, unknown: 2 };
const QUALITY_TOKENS = { vague: 1.2, normal: 1, specific: 0.9 };
const TEST_DEPTH = { smoke: 0.6, standard: 1, strict: 1.6 };
const DEPLOY = { none: 0, preview: 1, production: 1.5 };
const PRESET = { aggressive: 0.75, expected: 1, conservative: 1.35 };
const CONTINGENCY = { aggressive: 0.15, expected: 0.25, conservative: 0.4 };
const QUALITY_CONTINGENCY = { vague: 0.15, normal: 0, specific: -0.05 };
const CONTINGENCY_FLOOR = 0.1;
const VM_ALLOWANCE = 0.05;
const WINDOWS_FACTOR = 0.09;
const LOW_CONFIDENCE_HIGH_WIDENING = 0.25;
const MACHINES = ['linux', 'macos', 'windows'];
const POLICIES = ['premier-on-design-and-complex', 'standard-only'];
const BANDS = ['XS', 'S', 'M', 'L', 'XL'];
const ACU_BANDS = [2, 5, 10, 20];
const ENTERPRISE_ACU_BANDS = ACU_BANDS.map((x) => x * 10);
const MESSAGE_BANDS = [2, 4, 8, 15];
const SESSION_ACU_CAP = 10;
const COLS = ['low', 'expected', 'high'];
const CLASSES = ['prompt', 'context', 'toolResults', 'modelOutput'];

const r1 = (x) => Math.round(x * 10 + 1e-9) / 10;
const r2 = (x) => Math.round(x * 100 + 1e-9) / 100;
const rk = (x) => Math.round(x / 1000 + 1e-9) * 1000;
const cols = (f) => Object.fromEntries(COLS.map((c) => [c, f(c)]));
const classes = (f) => Object.fromEntries(CLASSES.map((k) => [k, f(k)]));
const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const bandOf = (v, limits) => {
  const i = limits.findIndex((l) => v <= l);
  return BANDS[i === -1 ? BANDS.length - 1 : i];
};
const maxBand = (a, b) => BANDS[Math.max(BANDS.indexOf(a), BANDS.indexOf(b))];

function fail(errors) {
  process.stderr.write(JSON.stringify({ ok: false, errors }, null, 2) + '\n');
  process.exit(2);
}

function enumOr(errors, value, allowed, fallback, field) {
  if (value === undefined || value === null || value === '') return fallback;
  if (!allowed.includes(value)) errors.push(`assumptions.${field} must be one of ${allowed.join(', ')} (got ${JSON.stringify(value)})`);
  return value;
}

function normalize(input) {
  const errors = [];
  const warnings = [];
  if (!input || typeof input !== 'object' || Array.isArray(input)) fail(['input must be a JSON object']);
  const a = input.assumptions ?? {};
  const asm = {
    greenfield: a.greenfield === undefined ? true : Boolean(a.greenfield),
    repoSize: enumOr(errors, a.repoSize, ['small', 'medium', 'large', 'unknown'], 'unknown', 'repoSize'),
    repoInspected: Boolean(a.repoInspected),
    stack: typeof a.stack === 'string' && a.stack.trim() ? a.stack.trim() : null,
    machine: enumOr(errors, a.machine, MACHINES, 'linux', 'machine'),
    testDepth: enumOr(errors, a.testDepth, Object.keys(TEST_DEPTH), 'standard', 'testDepth'),
    deployTarget: enumOr(errors, a.deployTarget, Object.keys(DEPLOY), 'preview', 'deployTarget'),
    promptQuality: enumOr(errors, a.promptQuality, Object.keys(QUALITY_TOKENS), 'normal', 'promptQuality'),
    preset: enumOr(errors, a.preset, Object.keys(PRESET), 'expected', 'preset'),
    modelPolicy: enumOr(errors, a.modelPolicy, POLICIES, 'premier-on-design-and-complex', 'modelPolicy'),
    planView: enumOr(errors, a.planView, ['enterprise', 'self-serve'], 'enterprise', 'planView'),
    dollarsPerAcu: a.dollarsPerAcu === undefined || a.dollarsPerAcu === null || a.dollarsPerAcu === '' ? null : Number(a.dollarsPerAcu),
    phases: Array.isArray(a.phases) && a.phases.length ? [...a.phases] : [...PHASES],
  };
  if (asm.dollarsPerAcu !== null && !(asm.dollarsPerAcu > 0)) errors.push('assumptions.dollarsPerAcu must be a positive number or null');
  for (const p of asm.phases) if (!PHASES.includes(p)) errors.push(`assumptions.phases has unknown phase ${JSON.stringify(p)}; use ${PHASES.join(', ')}`);
  asm.phases = PHASES.filter((p) => asm.phases.includes(p));

  const specificity = input.specificity === undefined ? 0.5 : Number(input.specificity);
  if (!(specificity >= 0 && specificity <= 1)) errors.push('specificity must be a number from 0 to 1');

  if (Array.isArray(input.stories) && input.stories.length) {
    errors.push(`story with no epic: ${input.stories.map((s) => s?.id ?? JSON.stringify(s?.name)).join(', ')}; nest every story under an epic`);
  }
  if (!Array.isArray(input.epics) || !input.epics.length) errors.push('epics must be a non-empty array');

  const ids = new Set();
  const seeId = (id, where) => {
    if (typeof id !== 'string' || !id.trim()) return errors.push(`${where} needs a string id`);
    if (ids.has(id)) errors.push(`duplicate id ${id}`);
    ids.add(id);
  };
  const epics = (Array.isArray(input.epics) ? input.epics : []).map((e, ei) => {
    seeId(e?.id, `epic #${ei + 1}`);
    if (typeof e?.name !== 'string' || !e.name.trim()) errors.push(`epic ${e?.id ?? ei + 1} needs a name`);
    if (!Array.isArray(e?.stories) || !e.stories.length) errors.push(`story with no epic: epic ${e?.id ?? ei + 1} has no stories array; every epic needs at least one story`);
    const stories = (Array.isArray(e?.stories) ? e.stories : []).map((s, si) => {
      const where = `story ${s?.id ?? `#${si + 1}`} in epic ${e?.id}`;
      seeId(s?.id, where);
      if (typeof s?.name !== 'string' || !s.name.trim()) errors.push(`${where} needs a name`);
      if (!PHASES.includes(s?.phase)) errors.push(`${where} has unknown phase ${JSON.stringify(s?.phase)}`);
      else if (!asm.phases.includes(s.phase)) errors.push(`${where} uses phase ${s.phase}, which is not in assumptions.phases`);
      if (!Number.isInteger(s?.complexity) || s.complexity < 0 || s.complexity > 5) errors.push(`${where} complexity must be an integer from 0 to 5 (got ${JSON.stringify(s?.complexity)})`);
      for (const k of ['storyPoints', 'points', 'modelTier', 'tier', 'acus', 'tokens']) {
        if (s && typeof s === 'object' && k in s) warnings.push(`${where}: ignored input field "${k}"; the script assigns it`);
      }
      return { ...s, epicId: e?.id };
    });
    return { id: e?.id, name: e?.name, outcome: e?.outcome ?? '', stories };
  });
  const stories = epics.flatMap((e) => e.stories);
  for (const p of asm.phases) if (!stories.some((s) => s.phase === p)) errors.push(`missing phase ${p}: emit at least one story, or one complexity 0 story with a reason`);
  if (errors.length) fail(errors);

  return {
    title: input.title ?? 'Untitled project',
    summary: input.summary ?? '',
    unknowns: Array.isArray(input.unknowns) ? input.unknowns : [],
    specificity,
    asm,
    epics,
    stories,
    warnings,
  };
}

function tierOf(s, asm) {
  if (s.complexity === 0 || asm.modelPolicy === 'standard-only') return 'standard';
  if (s.phase === 'design' || s.phase === 'brainstorming' || s.complexity >= 4) return 'premier';
  return 'standard';
}

function phaseMultiplier(phase, asm) {
  if (phase === 'testing' || phase === 'automation') return TEST_DEPTH[asm.testDepth];
  if (phase === 'cicd') return DEPLOY[asm.deployTarget];
  return 1;
}

function priceStory(s, asm) {
  const c = s.complexity;
  const tier = tierOf(s, asm);
  const acuFactor = tier === 'premier' ? PREMIER_ACU_FACTOR : 1;
  const outFactor = tier === 'premier' ? PREMIER_OUTPUT_TOKEN_FACTOR : 1;
  const pm = phaseMultiplier(s.phase, asm);
  const q = QUALITY_TOKENS[asm.promptQuality];
  const repo = REPO_CONTEXT[asm.greenfield ? 'greenfield' : asm.repoSize];

  const [base, slope] = ACU_PRIORS[s.phase];
  const rawAcu = c === 0 ? 0 : (base + slope * c) * PRESET[asm.preset] * pm;
  const standardAcus = { low: r1(rawAcu * ACU_SPREAD.low), expected: r1(rawAcu), high: r1(rawAcu * ACU_SPREAD.high) };
  const acus = cols((k) => r1(standardAcus[k] * acuFactor));

  const tool = (1000 + 2500 * c) * (TOOL_HEAVY.has(s.phase) ? 1 : 0.5);
  const out = OUTPUT_HEAVY.has(s.phase) ? 1500 + 3500 * c : 1000 + 2000 * c;
  const rawExpected = c === 0 ? classes(() => 0) : {
    prompt: (800 + 400 * c) * q * pm,
    context: (2000 + 3000 * c) * repo * q * pm,
    toolResults: tool * q * pm,
    modelOutput: out * q * pm,
  };
  const spread = { low: TOKEN_SPREAD.low, expected: 1, high: TOKEN_SPREAD.high };
  const rawTokens = cols((k) => classes((cl) => rawExpected[cl] * spread[k] * (cl === 'modelOutput' ? outFactor : 1)));
  const tokens = cols((k) => {
    const byClass = classes((cl) => rk(rawTokens[k][cl]));
    return { ...byClass, total: sum(CLASSES.map((cl) => byClass[cl])) };
  });

  return {
    id: s.id, epicId: s.epicId, name: s.name, phase: s.phase, phaseLabel: PHASE_LABELS[s.phase],
    complexity: c, storyPoints: POINTS[c], modelTier: tier,
    acceptance: s.acceptance ?? '', source: s.source ?? 'inferred',
    reason: c === 0 ? (s.reason ?? s.acceptance ?? '') : undefined,
    premierAcuFactor: acuFactor, premierOutputTokenFactor: outFactor,
    acus, standardFormulaAcus: standardAcus,
    tokens,
    unroundedExpectedModelOutputTokens: Math.round(rawTokens.expected.modelOutput * 100) / 100,
    session: null,
  };
}

function sumStories(list) {
  return {
    count: list.length,
    storyPoints: sum(list.map((s) => s.storyPoints)),
    premierStories: list.filter((s) => s.modelTier === 'premier').length,
    acus: cols((k) => r1(sum(list.map((s) => s.acus[k])))),
    premierAcus: cols((k) => r1(sum(list.filter((s) => s.modelTier === 'premier').map((s) => s.acus[k])))),
    standardAcus: cols((k) => r1(sum(list.filter((s) => s.modelTier !== 'premier').map((s) => s.acus[k])))),
    tokens: cols((k) => {
      const byClass = classes((cl) => sum(list.map((s) => s.tokens[k][cl])));
      return { ...byClass, total: sum(CLASSES.map((cl) => byClass[cl])) };
    }),
  };
}

function sessionBands(acuExpected, messages) {
  const msg = bandOf(messages, MESSAGE_BANDS);
  const std = bandOf(acuExpected, ACU_BANDS);
  const ent = bandOf(acuExpected, ENTERPRISE_ACU_BANDS);
  return {
    standard: { acuBand: std, messageBand: msg, band: maxBand(std, msg) },
    enterprise: { acuBand: ent, messageBand: msg, band: maxBand(ent, msg) },
  };
}

function packSessions(priced) {
  const groups = [];
  for (const phase of PHASES) {
    let cur = null;
    for (const s of priced.filter((x) => x.phase === phase && x.acus.expected > 0)) {
      if (cur && r1(cur.exp + s.acus.expected) > SESSION_ACU_CAP) { groups.push(cur); cur = null; }
      if (!cur) cur = { phase, stories: [], exp: 0 };
      cur.stories.push(s);
      cur.exp = r1(cur.exp + s.acus.expected);
    }
    if (cur) groups.push(cur);
  }
  return groups.map((g, i) => {
    const id = `S${i + 1}`;
    const st = g.stories;
    st.forEach((s) => { s.session = id; });
    const tiers = new Set(st.map((s) => s.modelTier));
    const tier = tiers.size > 1 ? 'Mixed' : tiers.has('premier') ? 'Premier' : 'Standard';
    const acus = cols((k) => r1(sum(st.map((s) => s.acus[k]))));
    const messages = 1 + st.length + st.filter((s) => s.complexity >= 4).length;
    const bands = sessionBands(acus.expected, messages);
    const flags = [];
    if (['L', 'XL'].includes(bands.standard.acuBand)) flags.push(`expected ACUs ${acus.expected} are in standard band ${bands.standard.acuBand}`);
    if (['L', 'XL'].includes(bands.standard.messageBand)) flags.push(`${st.length} stories need about ${messages} user messages, band ${bands.standard.messageBand}`);
    return {
      id,
      name: `${PHASE_LABELS[g.phase]}: ${st[0].name}${st.length > 1 ? ` (+${st.length - 1} more)` : ''}`,
      phase: g.phase, phaseLabel: PHASE_LABELS[g.phase], modelTier: tier,
      storyIds: st.map((s) => s.id), storyPoints: sum(st.map((s) => s.storyPoints)),
      expectedUserMessages: messages, acus,
      band: bands.standard.band, enterpriseBand: bands.enterprise.band, bands,
      warn: ['L', 'XL'].includes(bands.standard.band), flags,
      acceptance: st.map((s) => `${s.id}: ${s.acceptance}`),
      modelAdvice: tier === 'Premier' ? 'Select a frontier model.'
        : tier === 'Standard' ? 'Planning assumption: an efficient SWE model.'
          : 'Use Fusion: a frontier lead for the design and complex stories, the efficient sidekick for the routine stories.',
    };
  });
}

function confidenceOf(specificity, asm) {
  const grounded = asm.stack !== null || (!asm.greenfield && asm.repoInspected);
  if (specificity < 0.45) return { level: 'low', reason: `specificity ${specificity} is below 0.45, so the high column of the token and ACU totals is widened by an extra 25%` };
  if (specificity >= 0.75 && grounded) return { level: 'high', reason: `specificity ${specificity} is at or above 0.75 with ${asm.stack ? `a known stack (${asm.stack})` : 'an inspected repo'}` };
  return {
    level: 'medium',
    reason: specificity >= 0.75 ? `specificity ${specificity} is high, but there is no known stack and no inspected repo` : `specificity ${specificity} is between 0.45 and 0.75`,
  };
}

function compute(n) {
  const { asm } = n;
  const priced = n.stories.map((s) => priceStory(s, asm));
  const sessions = packSessions(priced);
  const all = sumStories(priced);
  const confidence = confidenceOf(n.specificity, asm);

  const storyAcus = all.acus;
  const vm = cols((k) => r1(storyAcus[k] * VM_ALLOWANCE));
  const afterVm = cols((k) => r1(storyAcus[k] + vm[k]));
  const windows = cols((k) => (asm.machine === 'windows' ? r1(afterVm[k] * WINDOWS_FACTOR) : 0));
  const afterWindows = cols((k) => r1(afterVm[k] + windows[k]));
  const contPct = r2(Math.max(CONTINGENCY_FLOOR, CONTINGENCY[asm.preset] + QUALITY_CONTINGENCY[asm.promptQuality]));
  const contAcus = cols((k) => r1(afterWindows[k] * contPct));
  const contTokens = cols((k) => {
    const byClass = classes((cl) => rk(all.tokens[k][cl] * contPct));
    return { ...byClass, total: sum(CLASSES.map((cl) => byClass[cl])) };
  });
  const preWidenAcus = cols((k) => r1(afterWindows[k] + contAcus[k]));
  const preWidenTokens = cols((k) => all.tokens[k].total + contTokens[k].total);
  const lowConfidence = confidence.level === 'low';
  const widenAcus = { low: 0, expected: 0, high: lowConfidence ? r1(preWidenAcus.high * LOW_CONFIDENCE_HIGH_WIDENING) : 0 };
  const widenTokens = { low: 0, expected: 0, high: lowConfidence ? rk(preWidenTokens.high * LOW_CONFIDENCE_HIGH_WIDENING) : 0 };
  const totalAcus = cols((k) => r1(preWidenAcus[k] + widenAcus[k]));
  const totalTokens = cols((k) => preWidenTokens[k] + widenTokens[k]);

  const share = cols((k) => (storyAcus[k] > 0 ? all.premierAcus[k] / storyAcus[k] : 0));
  const finalPremier = cols((k) => r1(totalAcus[k] * share[k]));
  const finalStandard = cols((k) => r1(totalAcus[k] - finalPremier[k]));
  const premierPct = Math.round(share.expected * 100);

  const epics = n.epics.map((e) => {
    const st = priced.filter((s) => s.epicId === e.id);
    const t = sumStories(st);
    return {
      id: e.id, name: e.name, outcome: e.outcome, storyCount: t.count, storyPoints: t.storyPoints,
      premierStories: t.premierStories, tokens: cols((k) => t.tokens[k].total), acus: t.acus, stories: st,
    };
  });

  const phases = PHASES.map((p) => {
    const st = priced.filter((s) => s.phase === p);
    const t = sumStories(st);
    const included = asm.phases.includes(p);
    let status = 'priced';
    let reason = null;
    if (!included) { status = 'excluded'; reason = 'Not in the requested phases.'; }
    else if (st.every((s) => s.complexity === 0)) { status = 'skipped'; reason = st.map((s) => s.reason).filter(Boolean).join(' ') || 'Omitted.'; }
    else if (!st.some((s) => s.acus.expected > 0)) {
      status = 'zero-cost';
      reason = p === 'cicd' && asm.deployTarget === 'none' ? 'Deploy target is none, so CI/CD stories carry no ACUs or tokens.' : 'All stories price at zero.';
    }
    return {
      phase: p, label: PHASE_LABELS[p], included, status, reason,
      storyCount: t.count, storyPoints: t.storyPoints, premierStories: t.premierStories,
      expectedTokens: { ...classes((cl) => t.tokens.expected[cl]), total: t.tokens.expected.total },
      tokens: cols((k) => t.tokens[k].total), acus: t.acus,
    };
  });
  phases.push({
    phase: 'contingency', label: `Contingency (${Math.round(contPct * 100)}%)`, included: true, status: 'line',
    reason: 'Failed attempts and prompt repair.', storyCount: 0, storyPoints: 0, premierStories: 0,
    expectedTokens: { ...classes((cl) => contTokens.expected[cl]), total: contTokens.expected.total },
    tokens: cols((k) => contTokens[k].total), acus: contAcus,
  });

  const dollars = asm.dollarsPerAcu ? cols((k) => r2(totalAcus[k] * asm.dollarsPerAcu)) : null;
  const premierTokens = sumStories(priced.filter((s) => s.modelTier === 'premier')).tokens.expected.total;

  const checks = [];
  const mono = (label, o) => { if (!(o.low <= o.expected && o.expected <= o.high)) checks.push(`${label}: low <= expected <= high violated (${o.low}, ${o.expected}, ${o.high})`); };
  priced.forEach((s) => { mono(`${s.id} acus`, s.acus); mono(`${s.id} tokens`, cols((k) => s.tokens[k].total)); });
  mono('total acus', totalAcus); mono('total tokens', totalTokens); mono('premier acus', finalPremier); mono('standard acus', finalStandard);
  COLS.forEach((k) => { if (r1(all.premierAcus[k] + all.standardAcus[k]) !== storyAcus[k]) checks.push(`premier + standard != story ACUs (${k})`); });
  if (checks.length) fail(checks.map((c) => `internal check failed: ${c}`));

  const machineLabel = { linux: 'Linux', macos: 'macOS', windows: 'Windows' }[asm.machine];
  return {
    ok: true,
    heuristicVersion: HEURISTIC_VERSION,
    premierAcuFactor: PREMIER_ACU_FACTOR,
    premierOutputTokenFactor: PREMIER_OUTPUT_TOKEN_FACTOR,
    storyPointScale: { 0: 0, 1: 1, 2: 2, 3: 3, 4: 5, 5: 8 },
    disclaimer: 'Planning estimate only. Not a Cognition bill, not an official quote, and not a guaranteed ACU charge.',
    title: n.title,
    summary: n.summary,
    assumptions: {
      ...asm, specificity: n.specificity,
      repoContextMultiplier: REPO_CONTEXT[asm.greenfield ? 'greenfield' : asm.repoSize],
      promptQualityTokenMultiplier: QUALITY_TOKENS[asm.promptQuality],
      testDepthMultiplier: TEST_DEPTH[asm.testDepth], deployMultiplier: DEPLOY[asm.deployTarget],
      presetMultiplier: PRESET[asm.preset], contingencyPercent: Math.round(contPct * 100),
    },
    confidence,
    counts: { epics: epics.length, stories: priced.length, storyPoints: all.storyPoints, sessions: sessions.length, premierStories: all.premierStories },
    modelMix: { premierPercent: premierPct, standardPercent: 100 - premierPct, premierAcusExpected: finalPremier.expected, standardAcusExpected: finalStandard.expected },
    totals: {
      storyPoints: cols(() => all.storyPoints),
      tokens: totalTokens,
      acus: totalAcus,
      premierAcus: finalPremier,
      standardAcus: finalStandard,
      dollars,
    },
    storySubtotal: { tokens: cols((k) => all.tokens[k].total), acus: storyAcus, premierAcus: all.premierAcus, standardAcus: all.standardAcus },
    projectLines: [
      { line: 'VM allowance (+5% of story ACUs)', acus: vm, tokens: cols(() => 0), storyPoints: 0 },
      { line: asm.machine === 'windows' ? 'Windows machine (+9% of ACUs)' : `${machineLabel} machine (no change)`, acus: windows, tokens: cols(() => 0), storyPoints: 0 },
      { line: `Contingency (${Math.round(contPct * 100)}% of ACUs and tokens)`, acus: contAcus, tokens: cols((k) => contTokens[k].total), storyPoints: 0 },
      ...(lowConfidence ? [{ line: 'Low-confidence widening (+25% on the high column)', acus: widenAcus, tokens: widenTokens, storyPoints: 0 }] : []),
    ],
    views: {
      emphasized: asm.planView,
      enterprise: { acus: totalAcus, dollars, dollarsPerAcu: asm.dollarsPerAcu, note: 'Enterprise consumes ACUs against the order form.' },
      selfServe: {
        expectedStoryTokens: all.tokens.expected.total,
        premierStoryTokens: premierTokens,
        standardStoryTokens: all.tokens.expected.total - premierTokens,
        note: 'Self-serve consumes included quota, then on-demand credits. Premier models draw quota at a higher per-token rate.',
      },
    },
    epics,
    sessions,
    phases,
    inferredStories: priced.filter((s) => String(s.source).toLowerCase() === 'inferred').map((s) => s.id),
    unknowns: n.unknowns,
    warnings: n.warnings,
  };
}

const ALTERNATIVES = {
  repo: ['greenfield', 'small', 'medium', 'large', 'unknown'],
  machine: MACHINES,
  testDepth: Object.keys(TEST_DEPTH),
  deployTarget: Object.keys(DEPLOY),
  preset: Object.keys(PRESET),
  modelPolicy: POLICIES,
  promptQuality: Object.keys(QUALITY_TOKENS),
};

function topDrivers(n, base) {
  const current = { ...n.asm, repo: n.asm.greenfield ? 'greenfield' : n.asm.repoSize };
  const rows = Object.entries(ALTERNATIVES).map(([input, values]) => {
    let best = null;
    for (const v of values.filter((x) => x !== current[input])) {
      const asm = input === 'repo'
        ? { ...n.asm, greenfield: v === 'greenfield', repoSize: v === 'greenfield' ? n.asm.repoSize : v }
        : { ...n.asm, [input]: v };
      const alt = compute({ ...n, asm });
      const delta = r1(alt.totals.acus.expected - base.acus.expected);
      const tokenDelta = alt.totals.tokens.expected - base.tokens.expected;
      const size = Math.abs(delta) * 1e9 + Math.abs(tokenDelta);
      if (!best || size > best.size) best = { input, current: current[input], alternative: v, expectedAcus: alt.totals.acus.expected, deltaAcus: delta, deltaTokens: tokenDelta, size };
    }
    return best;
  }).filter((r) => r && (r.deltaAcus !== 0 || r.deltaTokens !== 0));
  return rows.sort((x, y) => y.size - x.size).slice(0, 3).map(({ size, ...r }) => r);
}

const raw = process.argv[2] ? readFileSync(process.argv[2], 'utf8') : readFileSync(0, 'utf8');
let input;
try { input = JSON.parse(raw); } catch (e) { fail([`input is not valid JSON: ${e.message}`]); }
const normalized = normalize(input);
const result = compute(normalized);
result.topDrivers = topDrivers(normalized, result.totals);
process.stdout.write(JSON.stringify(result, null, 2) + '\n');
