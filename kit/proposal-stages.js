// The staged build of a proposal (#1986, spec #1984, ADR 0004). Re-exported
// from @portrayal/kit/proposal.
//
// A device is added one BUILD STAGE at a time, and every stage ends in a
// STAGE REVIEW by a person. This module holds a proposal while it is built: the
// open stage, that stage's tools, its checks, its review and the action
// record. It has no browser, storage or model in it. A page or a command hands
// an agent the open stage's tools and passes each call through `call`.
//
//   import { loadStages, createStagedBuild, replayRecord } from '@portrayal/kit/proposal';
//   const stages = await loadStages({ bundleUrl: '/dist/proposal/' });
//   const build = createStagedBuild({ stages, device: {vendor, name, manufacturer, model} });
//
//   build.stage()     the open stage: {id, title, produces, instructions, tools,
//                     checks, review, state: 'open' | 'review', attempts}, or
//                     null once every stage is approved
//   build.tools()     the open stage's tools as an agent is given them:
//                     [{name, description, inputSchema}]. Empty while the stage
//                     waits for its review and once every stage is approved.
//   await build.call(name, args)
//                     {ok: true, result} or {ok: false, refused: '<why>'}. A
//                     refusal is a sentence the agent can read. Nothing an
//                     agent sends makes this throw.
//   await build.submit()
//                     runs the open stage's checks.
//                     {ok: true, passed: true, failures: [], review}       the review is open
//                     {ok: true, passed: false, failures, review: null, attemptsLeft}
//                     {ok: true, passed: false, failures, review}          the attempt limit
//                     was reached, so the review opens with the failures listed
//                     {ok: false, refused}                                 nothing to submit
//   await build.submit({files})
//                     the same, for a proposal edited by hand (#1993): `files`
//                     is the file set, with this build's device box in it, and
//                     it is the proposal from then on. The record gains
//                     {stage, type: 'edit', files} before the submission. A
//                     later tool call writes the whole file again.
//   await build.check({files})
//                     whether an approved stage's output changed, in `files`
//                     or, left out, in the build's own:
//                     {ok: true, passed, failures, approved}. It needs
//                     `outputs` (below), asks no lint and records nothing.
//   build.review()    the open stage review, or null:
//                     {stage, passed, failures, shows, attempts}
//   build.verdict({approved: true})  or  build.verdict({notes: 'what is wrong'})
//                     the person's answer to the open review. Notes send the
//                     stage back to open. An approval closes the stage and
//                     protects it: its tools are refused from then on. An
//                     approval is refused while the stage's checks fail.
//   build.files()     the proposal so far, a file set for lintProposal and
//                     renderProposal: [{box, path, text}]
//   build.record()    the action record: {format: 1, device, actions}, plain
//                     JSON. Each action is {stage, type: 'call', tool, args, ok,
//                     result | refused}, {stage, type: 'submit', passed,
//                     failures, review} or {stage, type: 'verdict', approved,
//                     notes?}, in the order they happened.
//   await replayRecord(record, {stages})
//                     a build rebuilt from a record with no model and no lint:
//                     calls are made again, submissions and verdicts are taken
//                     as recorded. It throws when a call no longer answers as
//                     the record says, so a record never replays into a
//                     different proposal quietly.
//
// THE STAGES ARE NOT WRITTEN HERE. `stages` is the build's
// `proposal/stages.json` (spec/tools/portrayal/proposal_stages.py), made from
// spec/schemas/build-stages.yaml and the modelling guide. This module
// implements each tool a stage names (TOOLS below) and each kind of check, and
// refuses a definition that names a tool it does not have.
//
// THE CHECKS ARE THE LIBRARY'S OWN LINT (ADR 0001). A check lists rule codes; a
// finding of one of them, error or warning, fails it. `lint` is
// `files => Promise<{problems}>`: lintProposal by default (give its options as
// `lintOptions`), or the caller's own, which is how a checkout runs the Python
// directly.
//
// A STAGE'S OUTPUT (#1993) is the keys of device.yaml its definition lists as
// `output`. `outputs` is `files => Promise<{<stage id>: {<key>: value} | null}>`,
// and this module does not read YAML, so the caller supplies it: a checkout
// gives `proposal_stages.py --outputs`. With it, a submission that passes
// records the stage's output (`review.output`, and `output` on the record's
// submit action) and an approval pins it for `check`. Without it nothing is
// pinned, which is enough where every edit is a tool call, because an approved
// stage's tool is refused.
// NOT DONE YET: `submit` of a later stage does not run `check` itself. Only one
// stage is defined; when a second is, its submission must fail on a changed
// output of an approved stage.
import { asFolder, besidePage, once, readJson } from './proposal-load.js';

const NAME = /^[a-z0-9][a-z0-9.-]*$/;

/** The build's stages.json from its `proposal/` folder; cached per URL. */
export function loadStages({ bundleUrl } = {}) {
  const base = bundleUrl || besidePage('../dist/proposal/');
  if (!base) throw new TypeError('loadStages: give bundleUrl (the build\'s dist/proposal/ folder)');
  const url = new URL('stages.json', asFolder(base)).href;
  return once(`stages ${url}`, () => readJson(url, 'loadStages'));
}

// ---- the tools, by the name a stage gives them --------------------------------
// A tool takes the draft and its arguments, already checked against the tool's
// inputSchema, changes the draft and returns the result the agent reads.
// Positions and sizes an agent uses later come from these results.
const TOOLS = {
  set_panel(draft, a) {
    const chassis = { width: a.width, height: a.height, depth: a.depth };
    if (a.ru !== undefined) chassis.ru = a.ru;
    chassis.mount = a.mount ?? 'rack';
    draft.panel = { chassis, confidence: a.confidence ?? 'datasheet', source: a.source };
    return { chassis: { ...chassis }, front: { w: a.width, h: a.height } };
  },
};

// ---- the proposal as files ----------------------------------------------------
const q = s => JSON.stringify(String(s));   // a JSON string is a YAML double-quoted scalar

function deviceYaml(device, draft) {
  const { chassis, confidence, source } = draft.panel;
  const lines = [
    'format: 1',
    'kind: device',
    `name: ${device.name}`,
    'version: 0.1.0',
    'maturity: draft',
    `manufacturer: ${q(device.manufacturer)}`,
    `model: ${q(device.model)}`,
    `profile: ${device.profile}`,
    'provenance:',
    '  chassis:',
    `    confidence: ${confidence}`,
    `    note: ${q(source)}`,
    'chassis:',
    `  width: ${chassis.width}`,
    `  height: ${chassis.height}`,
    `  depth: ${chassis.depth}`,
  ];
  if (chassis.ru !== undefined) lines.push(`  ru: ${chassis.ru}`);
  if (chassis.mount !== 'rack') lines.push(`  mount: ${chassis.mount}`);
  lines.push('views:', '  front:', `    size: {w: ${chassis.width}, h: ${chassis.height}}`);
  return `${lines.join('\n')}\n`;
}

// ---- a tool's arguments against its inputSchema --------------------------------
// The part of JSON Schema the stage definitions use, answered in a sentence.
function badArgs(schema, args) {
  if (args === null || typeof args !== 'object' || Array.isArray(args)) return 'the arguments must be an object';
  const props = schema.properties || {};
  for (const k of schema.required || []) {
    if (args[k] === undefined) return `\`${k}\` is required${props[k]?.description ? `: ${props[k].description}` : ''}`;
  }
  for (const [k, v] of Object.entries(args)) {
    const p = Object.hasOwn(props, k) ? props[k] : undefined;
    if (!p) {
      if (schema.additionalProperties === false) return `there is no \`${k}\`; the arguments are ${Object.keys(props).join(', ')}`;
      continue;
    }
    if (p.type === 'number' && (typeof v !== 'number' || !Number.isFinite(v))) return `\`${k}\` must be a number, got ${JSON.stringify(v)}`;
    if (p.type === 'string' && typeof v !== 'string') return `\`${k}\` must be text, got ${JSON.stringify(v)}`;
    if (p.exclusiveMinimum !== undefined && !(v > p.exclusiveMinimum)) return `\`${k}\` must be more than ${p.exclusiveMinimum}, got ${v}`;
    if (p.minLength !== undefined && v.trim().length < p.minLength) return `\`${k}\` must not be empty`;
    if (p.enum && !p.enum.includes(v)) return `\`${k}\` must be one of ${p.enum.join(', ')}, got ${JSON.stringify(v)}`;
  }
  return null;
}

const copy = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function checkDefinitions(stages) {
  if (!stages || stages.format !== 1 || !Array.isArray(stages.stages) || !stages.stages.length) {
    throw new TypeError('createStagedBuild: stages must be the build\'s proposal/stages.json (format 1)');
  }
  for (const s of stages.stages) {
    for (const part of ['id', 'title', 'produces', 'instructions', 'tools', 'checks', 'review']) {
      if (!s[part] || (Array.isArray(s[part]) && !s[part].length)) throw new TypeError(`createStagedBuild: stage ${s.id ?? '?'} has no ${part}`);
    }
    for (const t of s.tools) {
      if (!Object.hasOwn(TOOLS, t.name)) throw new TypeError(`createStagedBuild: stage ${s.id} names the tool ${t.name}, which this kit does not have`);
    }
    for (const c of s.checks) {
      if (!Array.isArray(c.lint) || !c.lint.length) throw new TypeError(`createStagedBuild: check ${c.id} of stage ${s.id} is of no kind this kit runs`);
    }
  }
}

function checkDevice(device) {
  const d = device || {};
  for (const k of ['vendor', 'name']) {
    if (typeof d[k] !== 'string' || !NAME.test(d[k])) {
      throw new TypeError(`createStagedBuild: device.${k} must be lower-case letters, digits and hyphens, got ${JSON.stringify(d[k])}`);
    }
  }
  for (const k of ['manufacturer', 'model']) {
    if (typeof d[k] !== 'string' || !d[k].trim()) throw new TypeError(`createStagedBuild: device.${k} is required`);
  }
  const profile = d.profile ?? 'networking';
  if (typeof profile !== 'string' || !NAME.test(profile)) throw new TypeError(`createStagedBuild: device.profile ${JSON.stringify(profile)} is not a profile name`);
  return { vendor: d.vendor, name: d.name, manufacturer: d.manufacturer, model: d.model, profile };
}

function make({ stages, device, lint, lintOptions, outputs } = {}) {
  checkDefinitions(stages);
  const dev = checkDevice(device);
  const defs = stages.stages;
  const limit = stages.attempts ?? 3;
  const owner = new Map(defs.flatMap(s => s.tools.map(t => [t.name, s])));
  const draft = { panel: null };
  const approved = new Set();
  const actions = [];
  let review = null;     // the open stage review
  let attempts = 0;      // failed submissions of the open stage since it last opened
  const pinned = new Map();   // an approved stage's output, as its review showed it
  let handed = null;     // the files of the last hand edit, until a tool writes again

  const open = () => defs.find(s => !approved.has(s.id)) ?? null;
  const named = s => `the ${s.id} stage`;

  function files() {
    if (handed) return copy(handed);
    if (!draft.panel) return [];
    return [{ box: 'device', path: `${dev.vendor}/${dev.name}/device.yaml`, text: deviceYaml(dev, draft) }];
  }

  function refusal(name, args) {
    const now = open();
    const s = owner.get(name);
    if (!s) {
      return now
        ? `There is no tool named ${name}. The open stage is ${named(now)}; its tools are: ${now.tools.map(t => t.name).join(', ')}.`
        : `There is no tool named ${name}, and every stage is approved.`;
    }
    if (approved.has(s.id)) return `${name} belongs to ${named(s)}, which is approved and protected, so it cannot be changed.`;
    if (s !== now) return `${name} belongs to ${named(s)}, which is not open yet. It opens once ${named(now)} is approved.`;
    if (review) return `${named(s)[0].toUpperCase()}${named(s).slice(1)} is waiting for its stage review. Wait for the verdict before changing it.`;
    const tool = s.tools.find(t => t.name === name);
    const bad = badArgs(tool.inputSchema, args);
    return bad ? `${name}: ${bad}.` : null;
  }

  async function call(name, args = {}) {
    const action = { stage: open()?.id ?? null, type: 'call', tool: String(name), args: copy(args) ?? null };
    const refused = refusal(String(name), args);
    if (refused) Object.assign(action, { ok: false, refused });
    else {
      Object.assign(action, { ok: true, result: TOOLS[name](draft, args) });
      handed = null;       // a tool writes the whole file again, from the draft
    }
    actions.push(action);
    return action.ok ? { ok: true, result: copy(action.result) } : { ok: false, refused };
  }

  async function failuresOf(stage) {
    const set = files();
    if (!set.length) {
      return stage.checks.map(c => ({ check: c.id, says: c.says, rule: null, severity: 'error', line: null,
        message: `Nothing has been built in ${named(stage)} yet. Its tools are: ${stage.tools.map(t => t.name).join(', ')}.` }));
    }
    const run = lint ?? (async f => (await import('./proposal.js')).lintProposal(f, lintOptions ?? {}));
    const { problems } = await run(set);
    return stage.checks.flatMap(c => problems.filter(p => c.lint.includes(p.rule)).map(p => ({
      check: c.id, says: c.says, rule: p.rule, severity: p.severity, line: p.line ?? null, message: p.message, hint: p.hint ?? null,
    })));
  }

  // One submission's outcome, from the checks or from a record being replayed.
  // `output` is the stage's output as the submitted files state it, where the
  // caller can read one (`outputs`): an approval pins it.
  function settle(stage, failures, output) {
    const passed = failures.length === 0;
    if (!passed) attempts += 1;
    if (passed || attempts >= limit) {
      review = { stage: stage.id, passed, failures: copy(failures), shows: copy(stage.review.shows), attempts };
      if (passed && output !== undefined) review.output = copy(output);
    }
    actions.push({ stage: stage.id, type: 'submit', passed, failures: copy(failures), review: !!review });
    if (review?.output !== undefined) actions.at(-1).output = copy(review.output);
    const out = { ok: true, passed, failures: copy(failures), review: copy(review) };
    if (!review) out.attemptsLeft = limit - attempts;
    return out;
  }

  function submitRefusal() {
    const now = open();
    if (!now) return 'Every stage is approved. There is nothing to submit.';
    if (review) return `${named(now)[0].toUpperCase()}${named(now).slice(1)} is already waiting for its stage review.`;
    return null;
  }

  // A FILE EDITED BY HAND. The procedure does not fix how an edit is made
  // (ADR 0004): a page calls tools, a skill may edit device.yaml. The edited
  // files come in with `submit` and are the proposal from then on.
  function handRefusal(set) {
    const path = `${dev.vendor}/${dev.name}/device.yaml`;
    const ok = Array.isArray(set) && set.every(f => f && typeof f.box === 'string' && typeof f.path === 'string' && typeof f.text === 'string');
    if (!ok) return 'The files of a hand edit are a list of {box, path, text}.';
    const devices = set.filter(f => f.box === 'device' || f.box === 'layout');
    if (devices.length !== 1 || devices[0].box !== 'device' || devices[0].path.replace(/^devices\//, '') !== path) {
      return `A hand edit hands in this build's one device, a device box at ${path}.`;
    }
    return null;
  }

  function adopt(set) {
    handed = set.map(f => ({ box: f.box, path: f.path.replace(/^devices\//, ''), text: f.text }));
    actions.push({ stage: open().id, type: 'edit', files: copy(handed) });
  }

  async function submit({ files: set } = {}) {
    const refused = submitRefusal() ?? (set === undefined ? null : handRefusal(set));
    if (refused) return { ok: false, refused };
    if (set !== undefined) adopt(set);
    const now = open();
    const failures = await failuresOf(now);
    const output = outputs && !failures.length ? (await outputs(files()))[now.id] ?? null : undefined;
    return settle(now, failures, output);
  }

  // THE PROTECTION OF AN APPROVED STAGE, FOR A FILE ANYONE CAN EDIT. A tool of
  // an approved stage is refused; a hand edit cannot be, so this compares. It
  // asks nothing of lint and writes nothing to the record.
  const APPROVED_SAYS = 'The output of an approved stage does not change unless the stage is reopened.';
  async function check({ files: set } = {}) {
    if (!outputs) throw new TypeError('createStagedBuild: check needs `outputs`, a function from a file set to each stage\'s output');
    if (set !== undefined) {
      const refused = handRefusal(set);
      if (refused) return { ok: false, refused };
    }
    const now = await outputs(set ?? files());
    const failures = [];
    const fail = (stage, message) => failures.push({ check: 'approved-output', says: APPROVED_SAYS, stage: stage.id,
      rule: null, severity: 'error', line: null, message, hint: null });
    for (const stage of defs.filter(s => approved.has(s.id))) {
      const was = pinned.get(stage.id);
      const is = now[stage.id];
      const head = `${named(stage)[0].toUpperCase()}${named(stage).slice(1)} is approved`;
      if (!was) fail(stage, `${head}, and its output was not recorded when it was, so a change to it cannot be seen.`);
      else if (!is) fail(stage, `${head}, and the device file can no longer be read to compare its output.`);
      else {
        for (const key of Object.keys(was)) {
          if (!same(was[key], is[key])) {
            fail(stage, `${head} and its ${key} changed from ${JSON.stringify(was[key])} to ${JSON.stringify(is[key] ?? null)}. Reopen ${named(stage)} to change it.`);
          }
        }
      }
    }
    return { ok: true, passed: !failures.length, failures, approved: [...approved] };
  }

  function verdict({ approved: yes, notes } = {}) {
    if (!review) return { ok: false, refused: 'No stage review is open, so there is nothing to give a verdict on.' };
    const stage = defs.find(s => s.id === review.stage);
    if (yes === true) {
      if (!review.passed) {
        return { ok: false, refused: `${named(stage)[0].toUpperCase()}${named(stage).slice(1)} cannot be approved while its checks fail. Say what to change instead.` };
      }
      approved.add(stage.id);
      if (review.output !== undefined) pinned.set(stage.id, review.output);
      review = null;
      attempts = 0;
      actions.push({ stage: stage.id, type: 'verdict', approved: true });
      return { ok: true, approved: true, next: open()?.id ?? null };
    }
    if (typeof notes !== 'string' || !notes.trim()) {
      return { ok: false, refused: 'A verdict is an approval or notes that say what is wrong.' };
    }
    review = null;
    attempts = 0;
    actions.push({ stage: stage.id, type: 'verdict', approved: false, notes });
    return { ok: true, approved: false, notes, stage: stage.id };
  }

  const api = {
    stage() {
      const now = open();
      return now ? { ...copy(now), state: review ? 'review' : 'open', attempts } : null;
    },
    tools() {
      const now = open();
      return now && !review ? copy(now.tools) : [];
    },
    call,
    submit,
    review: () => copy(review),
    verdict,
    check,
    files,
    record: () => ({ format: 1, device: { ...dev }, actions: copy(actions) }),
  };
  return { api, settle, submitRefusal, open, adopt, handRefusal };
}

/** A proposal being built in stages. See the top of this file. */
export function createStagedBuild(options) {
  return make(options).api;
}

/** The build a record gives, with no model and no lint. */
export async function replayRecord(record, { stages, lint, lintOptions, outputs } = {}) {
  if (!record || record.format !== 1 || !Array.isArray(record.actions)) {
    throw new TypeError('replayRecord: not an action record (format 1)');
  }
  const { api, settle, submitRefusal, open, adopt, handRefusal } = make({ stages, device: record.device, lint, lintOptions, outputs });
  const stop = (i, why) => { throw new Error(`replayRecord: action ${i + 1} of ${record.actions.length} does not replay: ${why}`); };
  for (const [i, a] of record.actions.entries()) {
    const at = open()?.id ?? null;
    if (a.type !== 'call' && a.stage !== at) stop(i, `it is recorded in the ${a.stage} stage and the open stage is ${at ?? 'none'}`);
    if (a.type === 'call') {
      const r = await api.call(a.tool, a.args);
      const was = a.ok ? { ok: true, result: a.result } : { ok: false, refused: a.refused };
      if (!same(r, was)) stop(i, `${a.tool} now answers ${JSON.stringify(r)}, and the record says ${JSON.stringify(was)}`);
    } else if (a.type === 'edit') {
      const refused = submitRefusal() ?? handRefusal(a.files);
      if (refused) stop(i, refused);
      adopt(a.files);
    } else if (a.type === 'submit') {
      const refused = submitRefusal();
      if (refused) stop(i, refused);
      const r = settle(open(), a.failures ?? [], a.output);
      if (r.passed !== a.passed || !!r.review !== !!a.review) stop(i, 'the submission does not end as recorded');
    } else if (a.type === 'verdict') {
      const r = api.verdict({ approved: a.approved, notes: a.notes });
      if (!r.ok) stop(i, r.refused);
    } else {
      stop(i, `there is no action of type ${JSON.stringify(a.type)}`);
    }
  }
  return api;
}
