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
//   const build = createStagedBuild({ stages, host });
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
//   build.sources()   what the sources stage holds (#1992):
//                     {device, inLibrary, facts, gaps, figure, noFigure,
//                     unchecked, stops, notices}. `device` is null until set_device
//                     names it. `figure` is the source underlay: where it came
//                     from, its size, `use` ('measure' | 'count' | 'unsettled'),
//                     `status` and `state`. `unchecked` is the sentence that
//                     marks the front face "Not checked against a drawing", or
//                     null. `stops` is what ends the work before anything is
//                     drawn (a modular chassis), each {id, says}, for a page to
//                     tell the person. `notices` is what the person is told
//                     and may carry on past: the library already holds the
//                     device, so the library's is used in place of theirs
//                     (ADR 0002). The stage's review carries the notices, and
//                     approving it is the person's choice to carry on.
//   build.record()    the action record: {format: 2, device, actions}, plain
//                     JSON. `device` is what set_device last named, or null.
//                     Each action is {stage, type: 'call', tool, args, ok,
//                     result | refused, host?}, {stage, type: 'submit', passed,
//                     failures, review} or {stage, type: 'verdict', approved,
//                     notes?}, in the order they happened. `host` is what the
//                     host answered during the call.
//   await replayRecord(record, {stages})
//                     a build rebuilt from a record with no model, no lint and
//                     no host: calls are made again with the host's recorded
//                     answers, submissions and verdicts are taken as recorded.
//                     It throws when a call no longer answers as the record
//                     says, so a record never replays into a different
//                     proposal quietly.
//
// NOTHING ABOUT THE DEVICE IS GIVEN AT THE START (#1992). The first stage's
// tools name it and state each fact with the document and page it was read
// on. What was not found is a gap. The source underlay is part of the build:
// `choose_figure` starts it and the `underlay_*` tools work on it, so aligning
// the figure is gated and recorded like every other step.
//
// THE HOST is the page or the checkout the build runs in. `host` holds what
// this module cannot know, each an async function that may be left out:
//   known({vendor, name, manufacturer, model})  the library's entry for the
//                     device, {ref}, or null when it holds none
//   figure({document, page})   the rendered page's {width, height, dpi} in
//                     pixels, with anything else the host wants kept
//   list()            the documents: [{document, kind, pages}]
//   text({document, page})     {document, page, text}
//   look({document, page, box})   {image: {mediaType, data}, ...}: the page or
//                     a region of it, for the agent to see
// A tool whose host function is missing is refused with a sentence. A function
// that throws refuses the call with its message. What `list`, `text` and
// `look` return goes to the agent and is not kept in the record.
//
// THE STAGES ARE NOT WRITTEN HERE. `stages` is the build's
// `proposal/stages.json` (spec/tools/portrayal/proposal_stages.py), made from
// spec/schemas/build-stages.yaml and the modelling guide. This module
// implements each tool a stage names (TOOLS below) and each kind of check, and
// refuses a definition that names a tool it does not have.
//
// A CHECK IS OF ONE KIND. `facts`, `device` and `figure` ask what the sources
// stage holds: each named fact stated or a gap, a device that is named and
// fixed, a figure that is aligned, marked for counting, or absent.
// THE REST ARE THE LIBRARY'S OWN LINT (ADR 0001). A `lint` check lists rule
// codes; a finding of one of them, error or warning, fails it. `lint` is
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
// A later stage's `submit` runs `check` too, so a stage is not submitted over
// a changed output of an approved one.
import { asFolder, besidePage, once, readJson } from './proposal-load.js';
import { createUnderlay } from './proposal-underlay.js';

const NAME = /^[a-z0-9][a-z0-9.-]*$/;

/** The build's stages.json from its `proposal/` folder; cached per URL. */
export function loadStages({ bundleUrl } = {}) {
  const base = bundleUrl || besidePage('../dist/proposal/');
  if (!base) throw new TypeError('loadStages: give bundleUrl (the build\'s dist/proposal/ folder)');
  const url = new URL('stages.json', asFolder(base)).href;
  return once(`stages ${url}`, () => readJson(url, 'loadStages'));
}

// ---- the tools, by the name a stage gives them --------------------------------
// A tool is {run, writes?, transient?}. `run(draft, args, ask)` takes the
// draft and its arguments, already checked against the tool's inputSchema,
// changes the draft and returns the result the agent reads, or `refuse(why)`.
// Positions and sizes an agent uses later come from these results.
//   writes     the tool writes the device file, so a hand edit is replaced
//   transient  the tool only reads a document for the agent. What it returns
//              (a page's text, an image) is not kept in the action record, and
//              a replay does not run it.
// `ask(what, args)` asks the HOST, the page or the checkout the build runs in,
// for something this module cannot know: see `host` at the top of this file.
const REFUSED = Symbol('refused');
const refuse = why => ({ [REFUSED]: why });

const UNCHECKED = 'Not checked against a drawing';
const COUNT_ONLY = 'it is seen from an angle, so it is used to count and order ports only and is never measured';

// What the figure may be used for. `measure`: scaled, proved, face-on by the
// orthographic check and placed. `count`: angled, by the agent's word or by
// the check. `unsettled`: chosen, and not yet either.
function figureUse(f) {
  if (f.view === 'angled') return 'count';
  const st = f.u.status();
  if (st.orthographic?.verdict === 'count') return 'count';
  return st.measurable && st.orthographic?.verdict === 'measure' && f.placed ? 'measure' : 'unsettled';
}

// What is still missing before an unsettled figure may be measured on.
function figureLacks(f) {
  const st = f.u.status();
  if (!st.measurable) return `The figure is not scaled yet: ${st.why}.`;
  if (!st.orthographic) return 'The figure has not been checked to be face-on: call underlay_orthographic with the panel\'s outline in the figure and the face\'s stated width and height.';
  return 'The figure is not placed yet: call underlay_set_origin with the pixel that is the face\'s top-left corner.';
}

const figureOf = f => ({ document: f.document, page: f.page, ...(f.figure ? { figure: f.figure } : {}), view: f.view, ...f.size });

function underlayTool(method) {
  return {
    run(draft, a) {
      const f = draft.figure;
      if (!f) return refuse('no figure is chosen for the front face. Choose one with choose_figure first');
      if (f.view === 'angled' && method !== 'status') return refuse(`this figure cannot be scaled or measured: ${COUNT_ONLY}`);
      const got = f.u[method](a);
      // an answer that is only a refusal reads as every other refusal does
      if (got.ok === false && Object.keys(got).length === 2) return refuse(got.error);
      if (method === 'setOrigin') f.placed = true;
      return method === 'status' ? { ...got, use: figureUse(f) } : got;
    },
  };
}

const reader = (what, pick) => ({ transient: true, run: async (draft, a, ask) => ask(what, pick(a)) });

const TOOLS = {
  list_sources: reader('list', () => ({})),
  read_page: reader('text', a => ({ document: a.document, page: a.page })),
  look_at_page: reader('look', a => ({ document: a.document, page: a.page, ...(a.box ? { box: a.box } : {}) })),

  set_device: {
    writes: true,
    async run(draft, a, ask) {
      const profile = a.profile ?? 'networking';
      for (const [k, v] of [['vendor', a.vendor], ['name', a.name], ['profile', profile]]) {
        if (!NAME.test(v)) return refuse(`\`${k}\` must be lower-case letters, digits and hyphens, got ${JSON.stringify(v)}`);
      }
      const device = { vendor: a.vendor, name: a.name, manufacturer: a.manufacturer, model: a.model, profile };
      const known = (await ask('known', { vendor: a.vendor, name: a.name, manufacturer: a.manufacturer, model: a.model })) ?? null;
      Object.assign(draft, { device, form: a.form, inLibrary: known,
        deviceSource: { document: a.document, page: a.page, ...(a.where ? { where: a.where } : {}) } });
      const stops = stopsOf(draft);
      const notices = noticesOf(draft);
      const say = stops.length ? `${stops.map(s => s.says).join(' ')} Tell the person now, before anything is drawn, and do not go on.`
        : notices.length ? `${notices.map(s => s.says).join(' ')} Tell the person now, before anything is drawn. They choose at this stage's review.` : null;
      return { device: { ...device }, form: a.form, inLibrary: copy(known), ...(say ? { say } : {}) };
    },
  },
  set_fact: {
    run(draft, a) {
      const fact = { fact: a.fact, value: a.value, document: a.document, page: a.page, ...(a.where ? { where: a.where } : {}) };
      delete draft.gaps[a.fact];
      draft.facts[a.fact] = fact;
      return { fact: { ...fact } };
    },
  },
  set_gap: {
    run(draft, a) {
      delete draft.facts[a.fact];
      draft.gaps[a.fact] = { fact: a.fact, note: a.note };
      return { gap: { ...draft.gaps[a.fact] } };
    },
  },
  choose_figure: {
    async run(draft, a, ask) {
      const size = await ask('figure', { document: a.document, page: a.page });
      let u;
      try { u = createUnderlay({ width: size?.width, height: size?.height }); } catch {
        return refuse(`the size of page ${a.page} of ${a.document} in pixels is not known here`);
      }
      draft.figure = { document: a.document, page: a.page, figure: a.figure, view: a.view, size: copy(size), u, placed: false };
      draft.noFigure = null;
      const out = { figure: figureOf(draft.figure), use: figureUse(draft.figure) };
      if (a.view === 'angled') out.say = `${UNCHECKED}: the figure is angled, and ${COUNT_ONLY}.`;
      return out;
    },
  },
  no_figure: {
    run(draft, a) {
      draft.figure = null;
      draft.noFigure = a.reason;
      return { figure: null, unchecked: `${UNCHECKED}: there is no face-on figure (${a.reason}).` };
    },
  },
  underlay_set_scale: underlayTool('setScale'),
  underlay_measure: underlayTool('measure'),
  underlay_orthographic: underlayTool('orthographic'),
  underlay_set_origin: underlayTool('setOrigin'),
  underlay_shift: underlayTool('shift'),
  underlay_rescale: underlayTool('rescale'),
  underlay_status: underlayTool('status'),

  set_panel: {
    writes: true,
    run(draft, a) {
      const chassis = { width: a.width, height: a.height, depth: a.depth };
      if (a.ru !== undefined) chassis.ru = a.ru;
      chassis.mount = a.mount ?? 'rack';
      draft.panel = { chassis, confidence: a.confidence ?? 'datasheet', source: a.source };
      return { chassis: { ...chassis }, front: { w: a.width, h: a.height } };
    },
  },
};

// What stops the work before anything is drawn (spec #1984, story 14).
function stopsOf(draft) {
  if (draft.device && draft.form === 'modular') {
    return [{ id: 'modular', says: `${draft.device.manufacturer} ${draft.device.model} is a modular chassis. Add a device builds fixed devices only for now.` }];
  }
  return [];
}

// What the person is told before anything is drawn, and may carry on past
// (story 13). The library wins over a proposal with the same ref (ADR 0002),
// so a device it already holds is the person's choice, made at the stage review.
function noticesOf(draft) {
  if (!draft.device || !draft.inLibrary) return [];
  const ref = draft.inLibrary.ref ?? `${draft.device.vendor}/${draft.device.name}`;
  return [{ id: 'in-library', says: `${draft.device.manufacturer} ${draft.device.model} is already in the library, as ${ref}. The work can carry on, and the library's device is then used in place of this one.` }];
}

// Why the front face is not checked against a drawing, or null when it is
// (or when the figure is not settled yet).
function uncheckedOf(draft) {
  if (draft.noFigure) return `${UNCHECKED}: there is no face-on figure (${draft.noFigure}).`;
  if (draft.figure && figureUse(draft.figure) === 'count') {
    const o = draft.figure.u.status().orthographic;
    return `${UNCHECKED}: the figure ${draft.figure.view === 'angled' ? 'is angled' : `failed the face-on check (${o.message})`}, and ${COUNT_ONLY}.`;
  }
  return null;
}

// ---- the proposal as files ----------------------------------------------------
const q = s => JSON.stringify(String(s));   // a JSON string is a YAML double-quoted scalar

// The device file. Before the panel stage it holds the device's name and
// nothing to draw; that form is only read for a stage's output, never linted
// and never handed out by `files()`.
function deviceYaml(device, draft) {
  const lines = [
    'format: 1',
    'kind: device',
    `name: ${device.name}`,
    'version: 0.1.0',
    'maturity: draft',
    `manufacturer: ${q(device.manufacturer)}`,
    `model: ${q(device.model)}`,
    `profile: ${device.profile}`,
  ];
  if (!draft.panel) return `${lines.join('\n')}\n`;
  const { chassis, confidence, source } = draft.panel;
  lines.push(
    'provenance:',
    '  chassis:',
    `    confidence: ${confidence}`,
    `    note: ${q(source)}`,
    'chassis:',
    `  width: ${chassis.width}`,
    `  height: ${chassis.height}`,
    `  depth: ${chassis.depth}`,
  );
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
    if (args[k] === undefined) return `\`${k}\` is required${props[k]?.description ? `: ${props[k].description.replace(/\.$/, '')}` : ''}`;
  }
  for (const [k, v] of Object.entries(args)) {
    const p = Object.hasOwn(props, k) ? props[k] : undefined;
    if (!p) {
      if (schema.additionalProperties === false) return `there is no \`${k}\`; the arguments are ${Object.keys(props).join(', ')}`;
      continue;
    }
    if (p.type === 'number' && (typeof v !== 'number' || !Number.isFinite(v))) return `\`${k}\` must be a number, got ${JSON.stringify(v)}`;
    if (p.type === 'integer' && !Number.isInteger(v)) return `\`${k}\` must be a whole number, got ${JSON.stringify(v)}`;
    if (p.type === 'array' && !Array.isArray(v)) return `\`${k}\` must be a list, got ${JSON.stringify(v)}`;
    if (p.type === 'object' && (v === null || typeof v !== 'object' || Array.isArray(v))) return `\`${k}\` must be an object, got ${JSON.stringify(v)}`;
    if (p.minimum !== undefined && !(v >= p.minimum)) return `\`${k}\` must be ${p.minimum} or more, got ${v}`;
    if (p.type === 'string' && typeof v !== 'string') return `\`${k}\` must be text, got ${JSON.stringify(v)}`;
    if (p.exclusiveMinimum !== undefined && !(v > p.exclusiveMinimum)) return `\`${k}\` must be more than ${p.exclusiveMinimum}, got ${v}`;
    if (p.minLength !== undefined && v.trim().length < p.minLength) return `\`${k}\` must not be empty`;
    if (p.enum && !p.enum.includes(v)) return `\`${k}\` must be one of ${p.enum.join(', ')}, got ${JSON.stringify(v)}`;
  }
  return null;
}

const copy = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const KINDS = ['lint', 'facts', 'device', 'figure'];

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
      if (KINDS.filter(k => Array.isArray(c[k]) && c[k].length).length !== 1) throw new TypeError(`createStagedBuild: check ${c.id} of stage ${s.id} is of no kind this kit runs`);
    }
  }
}

function make({ stages, lint, lintOptions, outputs, host = {} } = {}) {
  checkDefinitions(stages);
  const defs = stages.stages;
  const limit = stages.attempts ?? 3;
  const lists = name => s => s.tools.some(t => t.name === name);
  const draft = { device: null, form: null, inLibrary: null, deviceSource: null, facts: {}, gaps: {}, figure: null, noFigure: null, panel: null };
  const approved = new Set();
  const actions = [];
  let review = null;     // the open stage review
  let attempts = 0;      // failed submissions of the open stage since it last opened
  const pinned = new Map();   // an approved stage's output, as its review showed it
  let handed = null;     // the files of the last hand edit, until a tool writes the file again

  const open = () => defs.find(s => !approved.has(s.id)) ?? null;
  const named = s => `the ${s.id} stage`;
  const Named = s => `${named(s)[0].toUpperCase()}${named(s).slice(1)}`;
  const path = () => `${draft.device.vendor}/${draft.device.name}/device.yaml`;

  function files() {
    if (handed) return copy(handed);
    if (!draft.panel) return [];
    return [{ box: 'device', path: path(), text: deviceYaml(draft.device, draft) }];
  }
  // The files a stage's output is read from: the proposal, or before anything
  // is drawn the device file with only its name in it.
  function stated() {
    const set = files();
    if (set.length || !draft.device) return set;
    return [{ box: 'device', path: path(), text: deviceYaml(draft.device, draft) }];
  }

  function sources() {
    const f = draft.figure;
    return {
      device: draft.device ? { ...draft.device, form: draft.form, source: { ...draft.deviceSource } } : null,
      inLibrary: copy(draft.inLibrary),
      facts: Object.values(draft.facts).map(x => ({ ...x })),
      gaps: Object.values(draft.gaps).map(x => ({ ...x })),
      figure: f ? { ...figureOf(f), use: figureUse(f), status: f.u.status(), state: f.u.state() } : null,
      noFigure: draft.noFigure,
      unchecked: uncheckedOf(draft),
      stops: stopsOf(draft),
      notices: noticesOf(draft),
    };
  }

  function refusal(name, args) {
    const now = open();
    const holders = defs.filter(lists(name));
    if (!holders.length) {
      return now
        ? `There is no tool named ${name}. The open stage is ${named(now)}; its tools are: ${now.tools.map(t => t.name).join(', ')}.`
        : `There is no tool named ${name}, and every stage is approved.`;
    }
    if (!now || !holders.includes(now)) {
      const later = holders.find(s => !approved.has(s.id));
      if (!later) return `${name} belongs to ${named(holders.at(-1))}, which is approved and protected, so it cannot be changed.`;
      return `${name} belongs to ${named(later)}, which is not open yet. It opens once ${named(now)} is approved.`;
    }
    if (review) return `${Named(now)} is waiting for its stage review. Wait for the verdict before changing it.`;
    const tool = now.tools.find(t => t.name === name);
    const bad = badArgs(tool.inputSchema, args);
    return bad ? `${name}: ${bad}.` : null;
  }

  // `asked` is what the host answered when this call was first made, for a
  // record being replayed: then nobody is asked again.
  async function call(name, args = {}, asked) {
    name = String(name);
    const action = { stage: open()?.id ?? null, type: 'call', tool: name, args: copy(args) ?? null };
    let refused = refusal(name, args);
    let result;
    if (!refused) {
      const tool = TOOLS[name];
      const answers = {};
      const ask = async (what, a) => {
        if (asked) return copy(asked[what]);
        if (typeof host[what] !== 'function') throw new Error(NO_HOST[what]);
        return (answers[what] = copy(await host[what](a)) ?? null);
      };
      try {
        result = await tool.run(draft, args, ask);
        if (result?.[REFUSED]) refused = `${name}: ${result[REFUSED]}.`;
      } catch (e) {
        refused = `${name}: ${String(e?.message ?? e).replace(/\.$/, '')}.`;
      }
      if (!refused) {
        if (tool.writes) handed = null;      // the tool writes the whole file again, from the draft
        if (!tool.transient && Object.keys(asked ?? answers).length) action.host = copy(asked ?? answers);
      }
    }
    if (refused) Object.assign(action, { ok: false, refused });
    else Object.assign(action, { ok: true, result: TOOLS[name].transient ? unkept(result) : copy(result) });
    actions.push(action);
    return action.ok ? { ok: true, result: copy(result) } : { ok: false, refused };
  }

  const failure = (c, message, more) => ({ check: c.id, says: c.says, rule: null, severity: 'error', line: null, message, hint: null, ...more });

  // The checks that ask nothing of lint: what the sources stage holds.
  function held(c) {
    if (c.facts) {
      return c.facts.filter(name => !draft.facts[name] && !draft.gaps[name]).map(name => failure(c,
        `\`${name}\` is neither stated nor listed as a gap. State it with set_fact and its document and page, or list it with set_gap.`));
    }
    if (c.device) {
      if (!draft.device) return [failure(c, 'The device is not named yet: call set_device.')];
      const wanted = { modular: 'fixed' };
      return stopsOf(draft).filter(s => c.device.includes(wanted[s.id])).map(s => failure(c,
        `${s.says} Tell the person, and do not go on.`));
    }
    const f = draft.figure;
    const outcome = draft.noFigure ? 'none' : !f ? null : { measure: 'aligned', count: 'counted' }[figureUse(f)] ?? null;
    if (outcome && c.figure.includes(outcome)) return [];
    if (outcome) return [failure(c, `${uncheckedOf(draft)} This stage needs a figure that is ${c.figure.join(' or ')}.`)];
    return [failure(c, f ? figureLacks(f)
      : 'No figure is chosen for the front face. Choose one with choose_figure, or say there is none with no_figure.')];
  }

  async function failuresOf(stage) {
    const out = stage.checks.filter(c => !c.lint).flatMap(held);
    const linted = stage.checks.filter(c => c.lint);
    if (!linted.length) return out;
    const set = files();
    if (!set.length) {
      return [...out, ...linted.map(c => failure(c,
        `Nothing has been built in ${named(stage)} yet. Its tools are: ${stage.tools.map(t => t.name).join(', ')}.`))];
    }
    const run = lint ?? (async f => (await import('./proposal.js')).lintProposal(f, lintOptions ?? {}));
    const { problems } = await run(set);
    return [...out, ...linted.flatMap(c => problems.filter(p => c.lint.includes(p.rule)).map(p => ({
      check: c.id, says: c.says, rule: p.rule, severity: p.severity, line: p.line ?? null, message: p.message, hint: p.hint ?? null,
    })))];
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
      // what the person chooses by approving: told in the review of the stage that names the device
      const notices = stage.tools.some(t => t.name === 'set_device') ? noticesOf(draft) : [];
      if (notices.length) review.notices = notices;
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
    if (review) return `${Named(now)} is already waiting for its stage review.`;
    return null;
  }

  // A FILE EDITED BY HAND. The procedure does not fix how an edit is made
  // (ADR 0004): a page calls tools, a skill may edit device.yaml. The edited
  // files come in with `submit` and are the proposal from then on.
  function handRefusal(set) {
    const ok = Array.isArray(set) && set.every(f => f && typeof f.box === 'string' && typeof f.path === 'string' && typeof f.text === 'string');
    if (!ok) return 'The files of a hand edit are a list of {box, path, text}.';
    if (!draft.device) return 'The device is not named yet, so there is no file to hand in: call set_device first.';
    const devices = set.filter(f => f.box === 'device' || f.box === 'layout');
    if (devices.length !== 1 || devices[0].box !== 'device' || devices[0].path.replace(/^devices\//, '') !== path()) {
      return `A hand edit hands in this build's one device, a device box at ${path()}.`;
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
    // a stage is not submitted over a changed output of an approved one
    if (outputs && approved.size) failures.push(...(await check()).failures);
    const output = outputs && !failures.length ? (await outputs(stated()))[now.id] ?? null : undefined;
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
    const now = await outputs(set ?? stated());
    const failures = [];
    const fail = (stage, message) => failures.push({ check: 'approved-output', says: APPROVED_SAYS, stage: stage.id,
      rule: null, severity: 'error', line: null, message, hint: null });
    for (const stage of defs.filter(s => approved.has(s.id))) {
      const was = pinned.get(stage.id);
      const is = now[stage.id];
      const head = `${Named(stage)} is approved`;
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
        return { ok: false, refused: `${Named(stage)} cannot be approved while its checks fail. Say what to change instead.` };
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
    call: (name, args) => call(name, args),
    submit,
    review: () => copy(review),
    verdict,
    check,
    files,
    sources,
    record: () => ({ format: 2, device: draft.device ? { ...draft.device } : null, actions: copy(actions) }),
  };
  return { api, call, settle, submitRefusal, open, adopt, handRefusal, keep: a => actions.push(copy(a)) };
}

// What the host cannot do here, said to the agent.
const NO_HOST = {
  list: 'the documents are not held here. Read them with your own tools',
  text: 'the documents are not held here. Read the page with your own tools',
  look: 'the documents are not held here. Look at the page with your own tools',
  figure: 'the size of the figure in pixels is not known here. Give the rendered page or image the figure is on',
  known: 'whether the library holds this device cannot be looked up here',
};

// What a reading tool returned, as the record keeps it: that it was read, and
// how much came back, never the page's words or its picture.
function unkept(result) {
  if (result === null || typeof result !== 'object' || Array.isArray(result)) return { kept: false };
  const { text, image, ...rest } = result;
  return { ...copy(rest), ...(typeof text === 'string' ? { characters: text.length } : {}), kept: false };
}

/** A proposal being built in stages. See the top of this file. */
export function createStagedBuild(options) {
  return make(options).api;
}

/** The build a record gives, with no model, no lint and no host. */
export async function replayRecord(record, { stages, lint, lintOptions, outputs, host } = {}) {
  if (!record || record.format !== 2 || !Array.isArray(record.actions)) {
    throw new TypeError(`replayRecord: not an action record of format 2${record?.format === 1 ? ' (it is format 1, from before the device was named by a tool)' : ''}`);
  }
  const { api, call, settle, submitRefusal, open, adopt, handRefusal, keep } = make({ stages, lint, lintOptions, outputs, host });
  const stop = (i, why) => { throw new Error(`replayRecord: action ${i + 1} of ${record.actions.length} does not replay: ${why}`); };
  for (const [i, a] of record.actions.entries()) {
    const at = open()?.id ?? null;
    if (a.stage !== at) stop(i, `it is recorded in the ${a.stage} stage and the open stage is ${at ?? 'none'}`);
    if (a.type === 'call') {
      // a refused call changed nothing, and a reading tool only read: both are
      // kept as they were recorded
      if (!a.ok || TOOLS[a.tool]?.transient) { keep(a); continue; }
      const r = await call(a.tool, a.args, a.host ?? {});
      const was = { ok: true, result: a.result };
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
