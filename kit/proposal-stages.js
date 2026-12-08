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
//                     {stage, type: 'edit', files} before the submission. From
//                     then on a tool that writes the device file is refused,
//                     so the edit is never lost: the next change is made in
//                     the file too. A file handed in exactly as the tools
//                     wrote it is no edit.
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
//   build.reopen(id)  the person opens an approved stage again (#1994). It is
//                     theirs to do, as a verdict is, and no stage has a tool
//                     for it. {ok: true, reopened, closed, kept}: `closed` is
//                     the stage whose waiting review was closed, `kept` the
//                     approved stages after the reopened one. Those stay
//                     approved. When the reopened stage is submitted and
//                     passes, their checks run again and the review carries
//                     `later: [{stage, passed, failures}]`; an approval then
//                     answers `returned`, the ones that failed, and only they
//                     come back to review.
//   build.stages()    every stage of the device in order: [{id, title, state:
//                     'approved' | 'open' | 'review' | 'waiting' | 'paused'}].
//                     `paused` is the stage that waits for an open side run.
//   build.runs()      the side runs (below): [{part, run, group, for, marks,
//                     state: 'open' | 'left' | 'built', files, stages}]
//   build.part(ref)   a part built here, as its tools hold it, for reviewContent
//   build.pins()      {format: 1, device, approved: {<stage id>: output}}:
//                     what each approved stage's review showed, for a check
//                     that has no record
//   build.files()     the proposal so far, a file set for lintProposal and
//                     renderProposal: [{box, path, text}]. The device, and
//                     the contract and skin of each part built in a side run.
//   build.candidates()
//                     the shared candidates of the parts answer (ADR 0003):
//                     [{ref, for, newStandard, marks, built}]
//   build.pointable() what on the face a person can point at: each opening,
//                     legend and part, [{kind, id, face, box, says}]
//   build.ports()     every port of the built faces by name, for the audit
//                     (#1996): [{face, id, name, group, ref, source}], `source`
//                     the {document, page, where} cite_ports named, or null
//   build.finished()  how the proposal is finished: {maturity, missing,
//                     unchecked, clean, faces}. `maturity` is null until
//                     finish_proposal says it. `clean` is true once the audit
//                     passed at `modelled`: a clean proposal. `missing` is what
//                     a `draft` says is missing, each face left out first.
//                     `unchecked` is each built face that was not checked
//                     against a drawing, {face, says}. `faces` is what became
//                     of each of the six: built, stated, left-out or waiting.
//   build.sources()   what the sources stage holds (#1992):
//                     {device, inLibrary, facts, gaps, documents, figure, noFigure,
//                     unchecked, stops, notices}. `device` is null until set_device
//                     names it. `documents` is every document the build cites,
//                     [{document, kind, title, link?}]: `title` is what
//                     cite_document gave it, or the file's name. `figure` is the source underlay: where it came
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
//   build.record()    the action record: {format: 3, device, actions}, plain
//                     JSON. `device` is what set_device last named, or null.
//                     Each action is {stage, type: 'call', tool, args, ok,
//                     result | refused, host?}, {stage, type: 'submit', passed,
//                     failures, review, later?}, {stage, type: 'verdict',
//                     approved, notes?, returned?, built?}, {stage, type:
//                     'edit', files} or {stage, type: 'reopen', reopened}, in
//                     the order they happened. `host` is what the host answered
//                     during the call. An action made in a side run has `part`.
//   await replayRecord(record, {stages})
//                     a build rebuilt from a record with no model, no lint and
//                     no host: calls are made again with the host's recorded
//                     answers, submissions and verdicts are taken as recorded.
//                     It throws when a call no longer answers as the record
//                     says, so a record never replays into a different
//                     proposal quietly.
//
// A SIDE RUN (#1997) is a short run of stages inside a stage of the device. A
// part the library lacks, a new vendor component or a shared candidate of the
// parts answer, is built in one: `build_component({ref})` in the components
// stage opens it. While it is open, `stage()`, `tools()`, `call`, `submit`,
// `review()` and `verdict` work on the run's own stages (`stage().part` is the
// ref, `review().part` too), and a tool of the device is refused. Approving
// its last stage answers `built: {part, run}`, and the device's stage is open
// again with the part to place. The run's stages are `stages['side-runs']`.
// `reopen(id, {part})` reopens an approved stage of a built part; reopening a
// stage of the device while a run is open leaves the run as it stands, and
// `build_component` goes back into it. The part itself, its tools and the two
// files it becomes are in proposal-part.js.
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
//   parts({list})     the parts answer for a parts list (partsCheck)
//   component({ref})  a library part's {size: {w, h}, opening?}, or null. The
//                     opening is {at, size} for a part that composes one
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
// `ears`, `cutouts`, `legends` and `parts` ask what the tools built: ears that
// are stated, a face that has its openings or says it has none, legends that
// belong to an opening, parts the parts check answered and built. `part` asks
// the same of the part a side run builds: a body that is stated, a face that
// is drawn or says it is plain.
// THE REST ARE THE LIBRARY'S OWN LINT (ADR 0001). A `lint` check lists rule
// codes; a finding of one of them, error or warning, fails it (only an error,
// for a check that says `severity: error`). `lint` is
// `files => Promise<{problems}>`: lintProposal by default (give its options as
// `lintOptions`), or the caller's own, which is how a checkout runs the Python
// directly. A lint check with `unless: new-standard-needed` is not failed by
// a finding on the files of a part the parts check marked so: lint reads files
// and cannot see the mark, the stage can.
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
import { newPart, partFiles, partPaths, partSize, partTools } from './proposal-part.js';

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
//   writes     the tool writes the device file, so it is refused once the
//              file was edited by hand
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
      if (!f) return refuse(`no figure is chosen for the ${draft.face} face. Choose one with choose_figure first`);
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
  // A document's own title, and the address it came from when the person gave
  // one: what a citation names it by (#1998). The record and the proposal hold
  // the citation and never the document.
  cite_document: {
    run(draft, a) {
      if (a.link !== undefined && !/^https?:\/\/\S+$/.test(a.link)) return refuse(`\`link\` is the web address the document was obtained from, got ${JSON.stringify(a.link)}. Leave it out when the person gave none`);
      const cited = { document: a.document, kind: a.kind ?? 'guide', title: a.title, ...(a.link ? { link: a.link } : {}) };
      draft.documents[a.document] = cited;
      return { ...cited };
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
      delete draft.leftOut[draft.face];
      const out = { figure: figureOf(draft.figure), face: draft.face, use: figureUse(draft.figure) };
      if (a.view === 'angled') out.say = `${UNCHECKED}: the figure is angled, and ${COUNT_ONLY}.`;
      return out;
    },
  },
  no_figure: {
    run(draft, a) {
      draft.figure = null;
      draft.noFigure = a.reason;
      delete draft.leftOut[draft.face];
      return { figure: null, face: draft.face, unchecked: `${UNCHECKED}: there is no face-on figure (${a.reason}).` };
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

  set_ears: {
    writes: true,
    run(draft, a) {
      const lone = a.ears === 'none' && ['positions', 'h', 'y', 'color'].find(k => a[k] !== undefined);
      if (lone) return refuse(`a part with no ears has no \`${lone}\``);
      if (a.positions && (!a.positions.length || a.positions.some(p => p === null || typeof p !== 'object' || typeof p.name !== 'string'))) {
        return refuse('`positions` is a list of positions, each with the `name` the guide gives it');
      }
      const ears = { ears: a.ears, source: a.source };
      for (const k of ['h', 'y', 'color', 'positions']) if (a[k] !== undefined) ears[k] = copy(a[k]);
      const wrong = earsWrong(draft, ears);
      if (wrong) return refuse(wrong);
      draft.ears = ears;
      const span = ears.h !== undefined || ears.y !== undefined ? { span: { ...(ears.h !== undefined ? { h: ears.h } : {}), ...(ears.y !== undefined ? { y: ears.y } : {}) } } : {};
      return { ears: ears.ears, ...span, ...(ears.color ? { color: ears.color } : {}), ...(ears.positions ? { positions: copy(ears.positions) } : {}) };
    },
  },
  add_kit: {
    writes: true,
    run(draft, a) {
      const wrong = notRacked(draft);
      if (wrong) return refuse(wrong);
      if (draft.kits.some(k => k.ref === a.ref)) return refuse(`${a.ref} is listed already. A kit is listed once`);
      draft.kits.push({ ref: a.ref, supply: a.supply, ...(a.variant ? { variant: a.variant } : {}) });
      return { kits: copy(draft.kits) };
    },
  },
  remove_kit: {
    writes: true,
    run(draft, a) {
      if (!draft.kits.some(k => k.ref === a.ref)) return refuse(`${a.ref} is not listed. The kits listed are: ${draft.kits.map(k => k.ref).join(', ') || 'none'}`);
      draft.kits = draft.kits.filter(k => k.ref !== a.ref);
      return { kits: copy(draft.kits) };
    },
  },

  set_cutout: {
    writes: true,
    run(draft, a) {
      if (!SEGMENT.test(a.id)) return refuse(BAD_ID(a.id));
      const cut = cutoutOf(a.id, a.x, a.y, a);
      const at = draft.cutouts.findIndex(c => c.id === a.id);
      if (at < 0) draft.cutouts.push(cut); else draft.cutouts[at] = cut;
      draft.noCutouts = null;
      return { cutout: copy(cut), face: draft.face, box: boxOf([cut]), count: draft.cutouts.length };
    },
  },
  add_cutout_row: {
    writes: true,
    run(draft, a) {
      const row = Array.from({ length: a.count }, (_, i) => cutoutOf(`${a.prefix}${(a.first ?? 1) + i}`, a.x + i * a.pitch, a.y, a));
      const bad = row.find(c => !SEGMENT.test(c.id));
      if (bad) return refuse(BAD_ID(bad.id));
      for (const cut of row) {
        const at = draft.cutouts.findIndex(c => c.id === cut.id);
        if (at < 0) draft.cutouts.push(cut); else draft.cutouts[at] = cut;
      }
      draft.noCutouts = null;
      return { ids: row.map(c => c.id), face: draft.face, box: boxOf(row), count: draft.cutouts.length };
    },
  },
  move_cutouts: {
    writes: true,
    run(draft, a) {
      const lost = noCutout(draft, a.ids);
      if (lost) return refuse(lost);
      const moved = draft.cutouts.filter(c => a.ids.includes(c.id));
      for (const c of moved) c.at = [mm(c.at[0] + (a.dx ?? 0)), mm(c.at[1] + (a.dy ?? 0))];
      return { ids: moved.map(c => c.id), face: draft.face, box: boxOf(moved), count: draft.cutouts.length };
    },
  },
  remove_cutouts: {
    writes: true,
    run(draft, a) {
      const lost = noCutout(draft, a.ids);
      if (lost) return refuse(lost);
      const gone = draft.cutouts.filter(c => a.ids.includes(c.id)).map(c => c.id);
      draft.cutouts = draft.cutouts.filter(c => !a.ids.includes(c.id));
      return { ids: gone, face: draft.face, count: draft.cutouts.length };
    },
  },
  no_cutouts: {
    writes: true,
    run(draft, a) {
      const n = draft.cutouts.length;
      if (n) return refuse(`the ${draft.face} face has ${n} opening${n > 1 ? 's' : ''}: ${draft.cutouts.map(c => c.id).join(', ')}. Remove them with remove_cutouts first, if the face has none`);
      draft.noCutouts = a.reason;
      return { cutouts: 'none', face: draft.face, reason: a.reason, count: 0 };
    },
  },

  set_legend: {
    writes: true,
    run(draft, a) {
      const bad = badPrinting(a);
      if (bad) return refuse(bad);
      const legend = { id: a.id, at: [mm(a.x), mm(a.y)], text: a.text, ...printed(a), for: copy(a.for) };
      put(draft.legends, legend);
      return { legend: copy(legend), face: draft.face, box: inkBox(legend), count: draft.legends.length };
    },
  },
  add_legend_row: {
    writes: true,
    run(draft, a) {
      const row = Array.from({ length: a.count }, (_, i) => {
        const n = (a.first ?? 1) + i;
        return { id: `${a.prefix}${n}`, at: [mm(a.x + i * a.pitch), mm(a.y)], text: String(n), ...printed(a), for: `${a.owner}${n}` };
      });
      const bad = row.map(l => (SEGMENT.test(l.id) ? SEGMENT.test(l.for) ? null : BAD_OWNER(l.for) : BAD_PRINT_ID(l.id))).find(Boolean);
      if (bad) return refuse(bad);
      for (const l of row) put(draft.legends, l);
      return { ids: row.map(l => l.id), face: draft.face, box: around(row.map(inkBox)), count: draft.legends.length };
    },
  },
  set_mark: {
    writes: true,
    run(draft, a) {
      const bad = badPrinting(a);
      if (bad) return refuse(bad);
      const mark = { id: a.id, at: [mm(a.x), mm(a.y)], path: a.path,
        ...(a.width !== undefined ? { 'stroke-width': a.width } : {}), ...(a.filled ? { filled: true } : {}), for: copy(a.for) };
      put(draft.legends, mark);
      return { mark: copy(mark), face: draft.face, count: draft.legends.length };
    },
  },
  move_legends: {
    writes: true,
    run(draft, a) {
      const lost = noneOf(draft.legends, a.ids, 'legend or mark', 'The printing is');
      if (lost) return refuse(lost);
      const moved = draft.legends.filter(l => a.ids.includes(l.id));
      for (const l of moved) l.at = [mm(l.at[0] + (a.dx ?? 0)), mm(l.at[1] + (a.dy ?? 0))];
      const boxes = moved.filter(l => l.text !== undefined).map(inkBox);
      return { ids: moved.map(l => l.id), face: draft.face, ...(boxes.length ? { box: around(boxes) } : {}), count: draft.legends.length };
    },
  },
  remove_legends: {
    writes: true,
    run(draft, a) {
      const lost = noneOf(draft.legends, a.ids, 'legend or mark', 'The printing is');
      if (lost) return refuse(lost);
      const gone = draft.legends.filter(l => a.ids.includes(l.id)).map(l => l.id);
      draft.legends = draft.legends.filter(l => !a.ids.includes(l.id));
      return { ids: gone, face: draft.face, count: draft.legends.length };
    },
  },

  check_parts: {
    async run(draft, a, ask) {
      const answer = await ask('parts', { list: a.list });
      if (!answer || answer.format !== 2 || !Array.isArray(answer.lines)) return refuse('the parts check did not give a parts answer of format 2');
      draft.parts = copy(answer);
      // a part whose line is gone from the list does not come with the proposal any more
      // (a part either face's list names stays: the parts answer is kept for each face)
      const still = new Set(lackingAll(draft).map(c => c.ref));
      for (const ref of Object.keys(draft.runs)) if (!still.has(ref)) delete draft.runs[ref];
      const say = candidatesOf(draft).length ? { say: `${CANDIDATE_SAYS} Tell the person this once.` } : {};
      return { ...copy(answer), ...say };
    },
  },
  // the two tools that open and leave a side run change which stage is open, so
  // the build runs them itself (`control` in make)
  build_component: { control: true },
  drop_component: { control: true },
  set_group: {
    writes: true,
    run(draft, a) {
      if (!SEGMENT.test(a.id)) return refuse(`a group's id is lower-case letters, digits and hyphens, got ${JSON.stringify(a.id)}`);
      // a group belongs to the face that made it: the rear adds its own, and never rewrites the front's
      const made = draft.groupFace[a.id];
      if (made && made !== draft.face) return refuse(`the group ${a.id} was made for the ${made} face, which is approved. Parts of the ${draft.face} face may join it as it is; a group of their own takes another id`);
      draft.groupFace[a.id] = draft.face;
      const group = { term: a.term, role: a.role, 'index-origin': a.origin ?? 1,
        ...(a.mixed ? { mixed: a.mixed } : {}), ...(a.attrs ? { attrs: copy(a.attrs) } : {}), ...(a.description ? { description: a.description } : {}) };
      draft.groups[a.id] = group;
      return { group: { id: a.id, ...copy(group) }, groups: Object.keys(draft.groups) };
    },
  },
  place_component: {
    writes: true,
    async run(draft, a, ask) {
      if (!SEGMENT.test(a.id)) return refuse(`a part's id is lower-case letters, digits and hyphens, got ${JSON.stringify(a.id)}`);
      const wrong = notPlaceable(draft, a) ?? (a.for === undefined ? null : badOwner(a.for));
      if (wrong) return refuse(wrong);
      if ((a.x === undefined) !== (a.y === undefined)) return refuse('give both `x` and `y`, or neither to centre the part in its opening');
      // a part built here is sized by its own body; a library part by the host
      const known = builtSize(draft, a.ref) ?? (ask.can('component') ? await ask('component', { ref: a.ref }) : null);
      let at;
      if (a.x !== undefined) at = [mm(a.x), mm(a.y)];
      else {
        const cut = draft.cutouts.find(c => c.id === a.id);
        if (!cut) return refuse(`there is no cutout ${a.id} to centre the part in. Give \`x\` and \`y\`, or the id of an opening: ${draft.cutouts.map(c => c.id).join(', ') || 'there are none'}`);
        if (!known?.size) return refuse(`the size of ${a.ref} is not known here, so it cannot be centred. Give \`x\` and \`y\`, the part's top-left corner`);
        at = centred(cut, known, a.rotate);
      }
      const part = placementOf(a, at, a.number);
      put(draft.placements, part);
      if (known?.size) draft.sizes[a.id] = copy(known.size); else delete draft.sizes[a.id];
      return { component: copy(part), face: draft.face, ...partBox(draft, [part]), count: draft.placements.length };
    },
  },
  fill_cutouts: {
    writes: true,
    async run(draft, a, ask) {
      const lost = noCutout(draft, a.ids);
      const wrong = lost ?? notPlaceable(draft, a);
      if (wrong) return refuse(wrong);
      const known = builtSize(draft, a.ref) ?? await ask('component', { ref: a.ref });
      if (!known?.size) return refuse(`the size of ${a.ref} is not known here, so it cannot be centred. Place each one with place_component and its \`x\` and \`y\``);
      const parts = a.ids.map((id, i) => placementOf({ ...a, id }, centred(draft.cutouts.find(c => c.id === id), known, a.rotate),
        a.group ? (a.first ?? 1) + i : undefined));
      for (const part of parts) { put(draft.placements, part); draft.sizes[part.id] = copy(known.size); }
      return { ids: parts.map(x => x.id), ref: a.ref, face: draft.face, ...partBox(draft, parts), count: draft.placements.length };
    },
  },
  // THE OTHER FOUR FACES (#1996) are stated, not built: each takes its size
  // from the chassis and the sentence that says where it was looked for.
  state_face: {
    writes: true,
    run(draft, a) {
      delete draft.leftOut[a.face];
      draft.sides[a.face] = { empty: a.empty };
      return { face: a.face, size: sideSize(draft, a.face), empty: a.empty };
    },
  },
  // A FACE NO DOCUMENT SHOWS IS LEFT OUT, never copied or remembered. It is a
  // gap of the device, and the proposal is then a `draft`.
  leave_face_out: {
    writes: true,
    run(draft, a) {
      const rear = a.face === 'rear';
      if (rear && draft.building !== 'rear') return refuse(`this stage states the ${SIDES.slice(0, -1).join(', ')} and ${SIDES.at(-1)} faces. The rear face is left out in the stage that chooses its figure`);
      if (!rear && draft.building === 'rear') return refuse(`this stage builds the rear face. The ${a.face} face is stated or left out in the stage for the other four faces`);
      if (rear) {
        const n = draft.cutouts.length + draft.legends.length + seated(draft).length;
        if (n) return refuse(`the rear face has ${n} thing${n > 1 ? 's' : ''} built on it. Remove them first, if no document shows the rear`);
        Object.assign(draft, { figure: null, noFigure: null, noCutouts: null });
      } else delete draft.sides[a.face];
      draft.leftOut[a.face] = { what: `${a.face}-face`, scope: [a.face], reason: a.reason, note: a.note, wanted: a.wanted };
      return { face: a.face, leftOut: copy(draft.leftOut[a.face]),
        say: `The ${a.face} face is left out, so the proposal can only be finished at maturity \`draft\`.` };
    },
  },
  // THE AUDIT (#1996). Every port is named beside the document and page that
  // shows it, and the proposal says how it is finished.
  cite_ports: {
    run(draft, a) {
      const ports = portsOf(draft).filter(x => x.face === a.face);
      if (!a.ids.length || a.ids.some(id => typeof id !== 'string')) return refuse('`ids` is a list of the ids of ports, and it is empty or holds something else');
      const lost = a.ids.filter(id => !ports.some(x => x.id === id));
      if (lost.length) return refuse(`${lost.join(', ')} ${lost.length > 1 ? 'are not ports' : 'is not a port'} of the ${a.face} face. Its ports are: ${ports.map(x => x.id).join(', ') || 'none'}`);
      const source = { document: a.document, page: a.page, ...(a.where ? { where: a.where } : {}) };
      for (const id of a.ids) draft.cited[`${a.face}/${id}`] = source;
      return { face: a.face, ids: copy(a.ids), source: { ...source }, left: portsOf(draft).filter(x => !x.source).length };
    },
  },
  finish_proposal: {
    writes: true,
    run(draft, a) {
      const out = ['rear', ...SIDES].filter(f => draft.leftOut[f]);
      if (a.maturity === 'modelled' && out.length) {
        return refuse(`the ${out.join(', ')} face${out.length > 1 ? 's are' : ' is'} left out, so the proposal is not \`modelled\`. Finish it as \`draft\``);
      }
      if (a.maturity === 'draft' && !out.length && !a.missing) {
        return refuse('no face is left out, so a `draft` says what is missing: give `missing`. With nothing missing, finish it as `modelled`');
      }
      draft.finish = { maturity: a.maturity, ...(a.maturity === 'draft' && a.missing ? { missing: a.missing } : {}) };
      return finishOf(draft);
    },
  },
  // A BAY IS A SLOT A MODULE SLIDES INTO (#1996): a power supply, a fan tray.
  // It is written at the slot's measured place and size, with the library
  // modules it accepts and the one the device ships with, which is drawn in it.
  set_bay: {
    writes: true,
    run(draft, a) {
      if (!SEGMENT.test(a.id)) return refuse(`a bay's id is lower-case letters, digits and hyphens, got ${JSON.stringify(a.id)}`);
      if (!a.accepts.length) return refuse('`accepts` lists at least one module the slot takes');
      const wrong = a.accepts.map(ref => notPlaceable(draft, { ref })).find(Boolean);
      if (wrong) return refuse(wrong);
      if (a.default !== undefined && !a.accepts.includes(a.default)) return refuse(`\`default\` is the module the slot ships with, one of \`accepts\`: ${a.accepts.join(', ')}. Got ${JSON.stringify(a.default)}`);
      const bay = { id: a.id, at: [mm(a.x), mm(a.y)], size: { w: a.w, h: a.h }, accepts: copy(a.accepts),
        ...(a.group ? { group: a.group } : {}), ...(a.number !== undefined ? { 'rel-pos': a.number } : {}),
        ...(a.default ? { default: a.default } : {}) };
      put(draft.bays, bay);
      return { bay: copy(bay), face: draft.face, box: bayBox(bay), count: draft.bays.length };
    },
  },
  move_components: {
    writes: true,
    run(draft, a) {
      const lost = noneOf(seated(draft), a.ids, 'part', 'The parts placed are');
      if (lost) return refuse(lost);
      const moved = seated(draft).filter(x => a.ids.includes(x.id));
      for (const x of moved) x.at = [mm(x.at[0] + (a.dx ?? 0)), mm(x.at[1] + (a.dy ?? 0))];
      return { ids: moved.map(x => x.id), face: draft.face, ...partBox(draft, moved), count: seated(draft).length };
    },
  },
  remove_components: {
    writes: true,
    run(draft, a) {
      const lost = noneOf(seated(draft), a.ids, 'part', 'The parts placed are');
      if (lost) return refuse(lost);
      const gone = seated(draft).filter(x => a.ids.includes(x.id)).map(x => x.id);
      draft.placements = draft.placements.filter(x => !a.ids.includes(x.id));
      draft.bays = draft.bays.filter(x => !a.ids.includes(x.id));
      for (const id of gone) delete draft.sizes[id];
      return { ids: gone, face: draft.face, count: seated(draft).length };
    },
  },
};

// ---- the silkscreen -------------------------------------------------------------
// A legend or a mark as the device file writes it. A legend's `at` is its
// baseline, at the start, middle or end of the words.
const BAD_PRINT_ID = id => `a legend's id is lower-case letters, digits and hyphens, got ${JSON.stringify(id)}`;
const BAD_OWNER = id => `\`for\` is the id of an opening, a list of ids, or \`chassis\`, got ${JSON.stringify(id)}`;
const owners = v => (Array.isArray(v) ? v : [v]);
const badOwner = v => ((Array.isArray(v) ? v.length : typeof v === 'string') && owners(v).every(o => typeof o === 'string' && SEGMENT.test(o)) ? null : BAD_OWNER(v));
const badPrinting = a => (SEGMENT.test(a.id) ? badOwner(a.for) : BAD_PRINT_ID(a.id));
const printed = a => ({
  ...(a.size !== undefined ? { 'font-size': a.size } : {}),
  ...(a.anchor ? { anchor: a.anchor } : {}),
  ...(a.rotate ? { rotate: a.rotate } : {}),
  ...(a.color ? { fill: a.color } : {}),
});

function put(list, item) {
  const at = list.findIndex(x => x.id === item.id);
  if (at < 0) list.push(item); else list[at] = item;
}

function noneOf(list, ids, what, are) {
  if (!ids.length || ids.some(id => typeof id !== 'string')) return `\`ids\` is a list of ids, and it is empty or holds something else`;
  const lost = ids.filter(id => !list.some(x => x.id === id));
  return lost.length ? `there is no ${what} ${lost.join(', ')}. ${are}: ${list.map(x => x.id).join(', ') || 'none yet'}` : null;
}

// Where a legend's ink lies, by the glyph metrics the library's lint measures
// a mark with (manifest.text_extent): 0.6 em a letter, capitals 0.72 em above
// the baseline and 0.1 em below, 2.2 mm type and centred unless it says.
function inkBox(l) {
  const [x, y] = l.at;
  const fs = l['font-size'] ?? 2.2;
  const w = String(l.text).length * fs * 0.6, up = fs * 0.72, down = fs * 0.1;
  const anchor = l.anchor ?? 'middle';
  const lead = anchor === 'end' ? w : anchor === 'middle' ? w / 2 : 0;
  const turn = (((Math.trunc(l.rotate ?? 0) % 360) + 360) % 360);
  const [x0, y0, x1, y1] = turn === 90 ? [x - down, y - lead, x + up, y - lead + w]
    : turn === 270 ? [x - up, y + lead - w, x + down, y + lead]
      : turn === 180 ? [x - w + lead, y - down, x + lead, y + up]
        : [x - lead, y - up, x - lead + w, y + down];
  return { x: mm(x0), y: mm(y0), w: mm(x1 - x0), h: mm(y1 - y0) };
}

// The box that holds every box given.
function around(boxes) {
  const x = Math.min(...boxes.map(b => b.x)), y = Math.min(...boxes.map(b => b.y));
  return { x: mm(x), y: mm(y), w: mm(Math.max(...boxes.map(b => b.x + b.w)) - x), h: mm(Math.max(...boxes.map(b => b.y + b.h)) - y) };
}

// ---- the components ---------------------------------------------------------------
const REF = /^[a-z0-9-]+\/[a-z0-9-]+@\d+$/;
const CANDIDATE_SAYS = 'A shared candidate is a part the library does not hold yet, built here for this device and marked for a maintainer. '
  + 'It may be redrawn after the proposal is submitted, when the shared part is written and swapped in.';

// The shared candidates of the parts answer: {ref, for, newStandard, marks}.
function candidatesOf(draft) {
  const seen = new Set();
  return FACES.map(f => draft.faces[f].parts).filter(Boolean).flatMap(parts => (parts.sharedCandidates ?? [])
    .filter(c => c.ref && !seen.has(c.ref) && seen.add(c.ref)).map(c => ({ ref: c.ref, for: c.for, newStandard: !!c.newStandard,
      marks: parts.lines.find(l => l.ref === c.ref && l.group === 'shared-candidate')?.marks ?? [] })));
}

// Every ref the parts answer gives: a settled line's own, the form or forms of
// a port line, and the pick list of an unsure one.
function answered(draft) {
  const refs = new Set();
  for (const l of draft.parts?.lines ?? []) {
    for (const r of [l.ref, l.forms?.single?.ref, l.forms?.ganged?.ref, ...(l.candidates ?? [])]) if (r) refs.add(r);
  }
  return refs;
}

function notPlaceable(draft, a) {
  if (!REF.test(a.ref)) return `\`ref\` is namespace/name@major, as the parts check writes it, got ${JSON.stringify(a.ref)}`;
  if (!draft.parts) return 'the parts check has not run. Call check_parts with the parts list of this face first';
  if (!answered(draft).has(a.ref)) return `the parts check did not answer ${a.ref}. Add its line to the parts list and call check_parts again; the refs it answered are: ${[...answered(draft)].join(', ') || 'none'}`;
  return null;
}

const placementOf = (a, at, number) => ({ ref: a.ref, id: a.id, at, ...(a.rotate ? { rotate: a.rotate } : {}),
  ...(a.group ? { group: a.group } : {}), ...(number !== undefined ? { 'rel-pos': number } : {}),
  ...(a.for !== undefined ? { for: copy(a.for) } : {}), ...(a.attrs ? { attrs: copy(a.attrs) } : {}) });

// Where a part's top-left corner goes for it to sit centred in an opening.
// `known` is the host's {size: {w, h}, opening?: {at, size}}: a part that
// composes its opening (a cage under a lamp band) is centred by that opening,
// as the library's lint compares it. A turn pivots on the part's own centre.
function centred(cut, known, rotate = 0) {
  const { w, h } = known.size;
  const o = known.opening;
  const dx = o ? o.at[0] + o.size[0] / 2 - w / 2 : 0, dy = o ? o.at[1] + o.size[1] / 2 - h / 2 : 0;
  const t = (rotate * Math.PI) / 180;
  const cx = cut.at[0] + cut.size[0] / 2 - (dx * Math.cos(t) - dy * Math.sin(t));
  const cy = cut.at[1] + cut.size[1] / 2 - (dx * Math.sin(t) + dy * Math.cos(t));
  return [mm(cx - w / 2), mm(cy - h / 2)];
}

// Everything seated on the face being built: the placed parts, then the bays.
const seated = draft => [...draft.placements, ...draft.bays];
const bayBox = bay => ({ x: bay.at[0], y: bay.at[1], w: bay.size.w, h: bay.size.h });

// A placed part's box on the face: its own where its size is known (turned a
// quarter, its sides swap about its centre), else the opening of the same id.
function boxOfPart(draft, part) {
  if (part.accepts) return bayBox(part);
  const size = draft.sizes[part.id];
  if (size) {
    const quarter = Math.abs(Math.trunc(part.rotate ?? 0)) % 180 === 90;
    const [w, h] = quarter ? [size.h, size.w] : [size.w, size.h];
    return { x: mm(part.at[0] + (size.w - w) / 2), y: mm(part.at[1] + (size.h - h) / 2), w, h };
  }
  const cut = draft.cutouts.find(c => c.id === part.id);
  return cut ? boxOf([cut]) : null;
}
function partBox(draft, parts) {
  const boxes = parts.map(x => boxOfPart(draft, x)).filter(Boolean);
  return boxes.length ? { box: around(boxes) } : {};
}

// THE PARTS THE LIBRARY LACKS (#1997): the lines the parts check answered as a
// new vendor component or as a shared candidate. Each is built in a side run.
// The same over both built faces' parts answers.
function lackingAll(draft) {
  const was = draft.face;
  const out = FACES.flatMap(f => { draft.face = f; return lackingOf(draft); });
  draft.face = was;
  return out.filter((l, i) => out.findIndex(x => x.ref === l.ref) === i);
}
function lackingOf(draft) {
  const seen = new Set();
  return (draft.parts?.lines ?? []).filter(l => l.ref && (l.group === 'new-vendor-component' || l.group === 'shared-candidate')
    && !seen.has(l.ref) && seen.add(l.ref)).map(l => ({ ref: l.ref, group: l.group,
    for: l.group === 'shared-candidate' ? draft.parts.sharedCandidates?.find(c => c.ref === l.ref)?.for ?? l.candidateFor ?? null : null,
    marks: copy(l.marks ?? []) }));
}

// The size of a part this build has built, as a host answers for a library part.
const builtSize = (draft, ref) => (draft.runs[ref]?.done ? partSize(draft.runs[ref].part) : null);

// ---- the cutouts ----------------------------------------------------------------
// An id as the device schema takes one, and a millimetre to three places, so a
// row on a pitch does not write 60.250000000000004.
const SEGMENT = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const BAD_ID = id => `an opening's id is lower-case letters, digits and hyphens, got ${JSON.stringify(id)}`;
const mm = v => Math.round((v + Number.EPSILON) * 1000) / 1000 || 0;

const cutoutOf = (id, x, y, a) => ({ id, at: [mm(x), mm(y)], size: [a.w, a.h], shape: a.shape ?? 'rect', ...(a.rx !== undefined ? { rx: a.rx } : {}) });

// The box that holds the given cutouts, in the face's millimetres.
function boxOf(cuts) {
  const x = Math.min(...cuts.map(c => c.at[0])), y = Math.min(...cuts.map(c => c.at[1]));
  return { x, y, w: mm(Math.max(...cuts.map(c => c.at[0] + c.size[0])) - x), h: mm(Math.max(...cuts.map(c => c.at[1] + c.size[1])) - y) };
}

function noCutout(draft, ids) {
  if (!ids.length || ids.some(id => typeof id !== 'string')) return '`ids` is a list of the ids of openings, and it is empty or holds something else';
  const lost = ids.filter(id => !draft.cutouts.some(c => c.id === id));
  return lost.length ? `there is no cutout ${lost.join(', ')}. The cutouts are: ${draft.cutouts.map(c => c.id).join(', ') || 'none yet'}` : null;
}

// ---- the ears -----------------------------------------------------------------
// A face 480 mm wide or more already has its ears in it (ears.EAR_WIDE in the
// library's tools, which L43 reads).
const EAR_WIDE = 480;
const EARS_SAID = { 'built-in': 'Ears built into the face.', separate: 'Separate ears.', behind: 'Ears folded back behind the body.', none: 'No ears.' };

const notRacked = draft => (draft.panel.chassis.mount === 'rack' ? null
  : `this device mounts as \`${draft.panel.chassis.mount}\`, and only a rack device has ears and kits. There is nothing to state: submit the stage`);

// Why a statement about the ears cannot be true of this chassis, or null.
function earsWrong(draft, ears) {
  const wrong = notRacked(draft);
  if (wrong) return wrong;
  const width = draft.panel.chassis.width;
  if (ears.ears === 'built-in' && width < EAR_WIDE) {
    return `ears built into the face are the ends of a plate ${EAR_WIDE} mm wide or more, and this chassis is ${width} mm wide. Say \`separate\` for ears that are not part of the face`;
  }
  if (ears.ears === 'separate' && width >= EAR_WIDE) {
    return `a chassis ${width} mm wide is as wide as the rack, so its ears are in the face already. Say \`built-in\`, or \`behind\` for flanges folded back behind the body`;
  }
  return null;
}

// `chassis.ears` as the device file writes it, or undefined when nothing is written.
function earsValue(ears) {
  if (ears.ears === 'none') return { none: true };
  const out = {};
  for (const k of ['h', 'y', 'color']) if (ears[k] !== undefined) out[k] = ears[k];
  if (ears.ears === 'behind') out.behind = true;
  if (ears.positions) out.positions = ears.positions;
  if (ears.ears === 'behind' && Object.keys(out).length === 1) return 'behind';
  return Object.keys(out).length ? out : undefined;
}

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

// ---- the draft, and its two built faces -------------------------------------------
// The front and the rear are built by the same tools (#1996): a stage says
// which face it builds, and a tool writes the face of the stage that is open.
// So what a tool reads as `draft.cutouts` is the cutouts of `draft.face`, the
// face being built; `draft.faces.rear.cutouts` names a face outright.
const FACES = ['front', 'rear'];
const newFace = () => ({ figure: null, noFigure: null, cutouts: [], noCutouts: null, legends: [], parts: null, placements: [], bays: [], sizes: {} });
function newDraft() {
  const draft = { device: null, form: null, inLibrary: null, deviceSource: null, facts: {}, gaps: {}, documents: {}, panel: null, ears: null, kits: [],
    groups: {}, groupFace: {}, runs: {}, sides: {}, leftOut: {}, cited: {}, finish: null, face: 'front', building: 'front', faces: Object.fromEntries(FACES.map(f => [f, newFace()])) };
  for (const key of Object.keys(newFace())) {
    Object.defineProperty(draft, key, { get() { return this.faces[this.face][key]; }, set(v) { this.faces[this.face][key] = v; } });
  }
  return draft;
}
// The four faces that are stated and not built, in the order a device writes
// them, and each one's size from the chassis.
const SIDES = ['top', 'bottom', 'left', 'right'];
const sideSize = (draft, side) => {
  const { width, height, depth } = draft.panel.chassis;
  return side === 'top' || side === 'bottom' ? { w: width, h: depth } : { w: depth, h: height };
};
// EVERY PORT BY NAME: a part placed on a built face, in a group that carries
// traffic or manages the unit. Its name is the group's word and its number,
// as the panel prints it; a supply or a fan in a bay is not a port.
const PORT_ROLES = ['traffic', 'fabric', 'management', 'stack-control'];
function portsOf(draft) {
  return FACES.flatMap(face => draft.faces[face].placements
    .filter(x => PORT_ROLES.includes(draft.groups[x.group]?.role))
    .map(x => ({ face, id: x.id, name: `${draft.groups[x.group].term}${x['rel-pos'] !== undefined ? ` ${x['rel-pos']}` : ''}`,
      group: x.group, ref: x.ref, source: copy(draft.cited[`${face}/${x.id}`]) ?? null })));
}

// Why each built face is not checked against a drawing: [{face, says}].
function uncheckedFaces(draft) {
  const was = draft.face;
  const out = FACES.filter(f => !draft.leftOut[f]).map(face => { draft.face = face; return { face, says: uncheckedOf(draft) }; }).filter(x => x.says);
  draft.face = was;
  return out;
}

// How the proposal is finished, as finish_proposal left it: its maturity, what
// is missing (each face left out, then what the agent said), and the faces
// that were not checked against a drawing.
function finishOf(draft) {
  const gone = ['rear', ...SIDES].filter(f => draft.leftOut[f]).map(f => `The ${f} face is left out: ${draft.leftOut[f].note} Wanted: ${draft.leftOut[f].wanted}`);
  return { maturity: draft.finish?.maturity ?? null, missing: [...gone, ...(draft.finish?.missing ? [draft.finish.missing] : [])],
    unchecked: uncheckedFaces(draft) };
}
// The face a stage builds.
const faceOf = stage => (FACES.includes(stage?.face) ? stage.face : 'front');

// ---- the proposal as files ----------------------------------------------------
const q = s => JSON.stringify(String(s));   // a JSON string is a YAML double-quoted scalar

// A value on one line, as YAML flow: `{name: flush, at: 0, default: true}`.
const BARE = /^[A-Za-z][A-Za-z0-9_./@-]*$/;
const WORD = /^(true|false|null|yes|no|on|off|y|n)$/i;
function flow(v) {
  if (Array.isArray(v)) return `[${v.map(flow).join(', ')}]`;
  if (v && typeof v === 'object') return `{${Object.entries(v).filter(([, x]) => x !== undefined).map(([k, x]) => `${k}: ${flow(x)}`).join(', ')}}`;
  if (typeof v === 'string') return BARE.test(v) && !WORD.test(v) ? v : q(v);
  return String(v);
}

// A face other than the front is written once its stages have begun: it has a
// figure, or the statement that it has none, or something built on it.
const begun = face => !!(face.figure || face.noFigure || face.cutouts.length || face.noCutouts || face.legends.length || face.placements.length || face.bays.length);

// ---- what the documents said, as the device file keeps it (#1998) ------------------
// The facts are stated as the documents print them, so each goes where the
// device format takes it as stated, and nowhere it would have to be guessed
// into. Every one of them, with its document and page, is the provenance of
// the facts; the rest is below.
const FACT_NAMES = { 'part-numbers': 'Part numbers', width: 'Width', height: 'Height', depth: 'Depth', 'rack-units': 'Rack units',
  power: 'Power', weight: 'Weight', airflow: 'Airflow' };
const GAP_WORDS = { 'part-numbers': 'part numbers', width: 'width', height: 'height', depth: 'depth', 'rack-units': 'height in rack units',
  power: 'power', weight: 'weight', airflow: 'airflow' };
/** A citation in words: the document, the page, then the place on the page.
 *  The one wording of it: the device file, a stage review and the page's
 *  submission all call this. `name` marks the document's file name up for a
 *  reader that wants it marked (Markdown's backticks, say). */
export const citedAt = (x, name = String) => `${name(x.document)}, page ${x.page}${x.where ? `, ${x.where}` : ''}`;
const endStop = s => (/[.!?]$/.test(s) ? s : `${s}.`);

// The part numbers a document lists, one key each: a part number is one run of
// letters, digits and its own punctuation. Anything else in the statement (a
// description, a sentence) is left to the provenance, which has it whole.
const PART_NUMBER = /^[A-Za-z0-9][A-Za-z0-9._/+#=-]*$/;
function partNumbers(fact) {
  if (!fact) return [];
  return [...new Set(fact.value.split(/\s*(?:[,;\n]|\band\b|\bor\b)\s*/).map(x => x.trim()).filter(x => PART_NUMBER.test(x) && /\d/.test(x)))];
}
// A weight the document gives in kilograms is the chassis's own figure.
const kilograms = fact => { const m = /(\d+(?:\.\d+)?)\s*kg\b/i.exec(fact?.value ?? ''); return m ? +m[1] : null; };
// An airflow the document gives as one direction is the chassis's own word. A
// device sold in both directions is two configurations, which nothing here
// writes, so its statement stays a note.
function airflowWord(fact) {
  const v = (fact?.value ?? '').toLowerCase().replace(/[\s-]+/g, ' ');
  const f2b = /\b(front|port side) to (back|rear)\b|\bport side intake\b/.test(v), b2f = /\b(back|rear) to (front|port side)\b|\bport side exhaust\b/.test(v);
  return f2b === b2f ? null : f2b ? 'front-to-back' : 'back-to-front';
}

// The documents the build cites, in the order they were first cited, each by
// its title: the datasheet, and the rest as references.
function documentsOf(draft) {
  const named = [draft.deviceSource, ...Object.values(draft.facts), ...FACES.map(f => draft.faces[f].figure && figureOf(draft.faces[f].figure)),
    ...Object.values(draft.cited)].filter(Boolean).map(x => x.document);
  const all = [...new Set([...named, ...Object.keys(draft.documents)])].map(document => ({ document, kind: 'guide', title: document, ...draft.documents[document] }));
  const datasheet = all.find(d => d.kind === 'datasheet') ?? null;
  return { all, datasheet, references: all.filter(d => d !== datasheet) };
}
const reference = d => ({ title: d.title, ...(d.link ? { url: d.link } : {}) });

// How a built face was checked against its figure, for the file: the figure
// and the marks its scale was fitted and proved on, or why it was not checked.
function faceSource(draft, name) {
  const was = draft.face;
  draft.face = name;
  const f = draft.figure, unchecked = uncheckedOf(draft);
  draft.face = was;
  if (unchecked) return unchecked;
  if (!f) return null;
  const st = f.u.status(), at = figureOf(f);
  const from = `${at.figure ? `${at.figure}, ` : ''}${at.document}, page ${at.page}`;
  if (!st.pxPerMm || !st.proof?.ok) return null;
  return `Drawn over ${from}, at ${st.pxPerMm} px/mm. The scale is proved on a feature of ${st.proof.mm} mm that was not used to fit it, which measures ${st.proof.measured} mm.`;
}

// The ports the audit cited, as one sentence a face.
function portSources(draft) {
  const by = new Map();
  for (const [key, src] of Object.entries(draft.cited)) {
    const [face, id] = key.split('/');
    const where = `${face}\u0000${citedAt(src)}`;
    by.set(where, [...(by.get(where) ?? []), id]);
  }
  return [...by].map(([where, ids]) => { const [face, at] = where.split('\u0000'); return `${face[0].toUpperCase()}${face.slice(1)} ${ids.join(', ')}: ${at}.`; }).join(' ');
}

// The lines of the file that hold what the documents said: the keys before
// `provenance:`, the provenance entries, the attrs, the chassis keys and the gaps.
function factLines(draft) {
  const facts = draft.facts;
  const top = [], end = [];
  const numbers = partNumbers(facts['part-numbers']);
  if (numbers.length) top.push('part-numbers:', ...numbers.map(n => `  ${q(n)}: ${q(`${facts['part-numbers'].document}, page ${facts['part-numbers'].page}`)}`));
  // the documents are the last keys of a device, as lint's L90 orders them
  const { datasheet, references } = documentsOf(draft);
  if (datasheet) end.push(`datasheet: ${flow(reference(datasheet))}`);
  if (references.length) end.push('references:', ...references.map(d => `- ${flow(reference(d))}`));
  const provenance = [];
  const stated = Object.keys(FACT_NAMES).filter(k => facts[k]).map(k => `${FACT_NAMES[k]}: ${facts[k].value} (${citedAt(facts[k])}).`);
  if (stated.length) provenance.push('  facts:', '    confidence: datasheet', `    note: ${q(stated.join(' '))}`);
  for (const f of FACES) {
    const says = faceSource(draft, f);
    if (says && (f === 'front' || !draft.leftOut[f])) provenance.push(`  ${f}-face:`, `    note: ${q(says)}`);
  }
  const ports = portSources(draft);
  if (ports) provenance.push('  port-sources:', `    note: ${q(ports)}`);
  const sections = {};
  const kg = kilograms(facts.weight), air = airflowWord(facts.airflow);
  if (facts.weight && kg === null) (sections.physical ??= {})['weight-note'] = facts.weight.value;
  if (facts.power) (sections.power ??= {})['power-note'] = facts.power.value;
  if (facts.airflow && !air) (sections.thermal ??= {})['airflow-note'] = facts.airflow.value;
  const attrs = Object.keys(sections).length ? ['attrs:', ...Object.entries(sections).flatMap(([name, keys]) =>
    [`  ${name}:`, ...Object.entries(keys).map(([k, v]) => `    ${k}: ${q(v)}`)])] : [];
  const chassis = [...(kg !== null ? [`  weight-kg: ${kg}`] : []), ...(air ? [`  airflow: ${air}`] : [])];
  const gaps = Object.values(draft.gaps).map(g => ({ what: g.fact, reason: 'vendor-silent', note: endStop(g.note), wanted: `A document that states the ${GAP_WORDS[g.fact] ?? g.fact}.` }));
  return { top, end, provenance, attrs, chassis, gaps };
}

// The device file. Before the panel stage it holds the device's name and
// nothing to draw; that form is only read for a stage's output, never linted
// and never handed out by `files()`.
function deviceYaml(device, draft) {
  const said = factLines(draft);
  const lines = [
    'format: 1',
    'kind: device',
    `name: ${device.name}`,
    'version: 0.1.0',
    `maturity: ${draft.finish?.maturity ?? 'draft'}`,
    `manufacturer: ${q(device.manufacturer)}`,
    `model: ${q(device.model)}`,
    `profile: ${device.profile}`,
    ...said.top,
  ];
  if (!draft.panel) return `${[...lines, ...said.end].join('\n')}\n`;
  const { chassis, confidence, source } = draft.panel;
  const gaps = [...['rear', ...SIDES].filter(x => draft.leftOut[x]).map(x => draft.leftOut[x]), ...said.gaps];
  lines.push(
    'provenance:',
    '  chassis:',
    `    confidence: ${confidence}`,
    `    note: ${q(source)}`,
    ...said.provenance,
    ...(draft.ears ? ['  ears:', `    note: ${q(`${EARS_SAID[draft.ears.ears]} ${draft.ears.source}`)}`] : []),
    ...FACES.flatMap(f => (draft.faces[f].noCutouts && !draft.faces[f].cutouts.length
      ? [`  ${f === 'front' ? '' : `${f}-`}cutouts:`, `    note: ${q(`No opening in the ${f} face. ${draft.faces[f].noCutouts}`)}`] : [])),
    ...said.attrs,
    'chassis:',
    `  width: ${chassis.width}`,
    `  height: ${chassis.height}`,
    `  depth: ${chassis.depth}`,
    ...said.chassis,
  );
  if (chassis.ru !== undefined) lines.push(`  ru: ${chassis.ru}`);
  if (chassis.mount !== 'rack') lines.push(`  mount: ${chassis.mount}`);
  const ears = draft.ears && earsValue(draft.ears);
  if (typeof ears === 'string') lines.push(`  ears: ${ears}`);
  else if (ears) {
    lines.push('  ears:');
    for (const [k, v] of Object.entries(ears)) {
      if (k === 'positions') lines.push('    positions:', ...v.map(p => `    - ${flow(p)}`));
      else lines.push(`    ${k}: ${flow(v)}`);
    }
  }
  if (draft.kits.length) lines.push('  kits:', ...draft.kits.map(k => `  - ${flow(k)}`));
  // a face no document shows is a gap of the device, with what would close it; so is a fact no document states
  if (gaps.length) lines.push('gaps:', ...gaps.map(g => `- ${flow(g)}`));
  const groups = Object.entries(draft.groups);
  if (groups.length) lines.push('groups:', ...groups.map(([id, g]) => `  ${id}: ${flow(g)}`));
  // a face is written in manufacturing order: the metal, the printing, then the parts
  lines.push('views:');
  for (const f of FACES.filter(x => x === 'front' || (begun(draft.faces[x]) && !draft.leftOut[x]))) {
    const face = draft.faces[f];
    lines.push(`  ${f}:`, `    size: {w: ${chassis.width}, h: ${chassis.height}}`);
    if (face.cutouts.length) lines.push('    panel:', '      cutouts:', ...face.cutouts.map(c => `      - ${flow(c)}`));
    if (face.legends.length) lines.push('    silkscreen:', ...face.legends.map(l => `    - ${flow(l)}`));
    if (face.placements.length || face.bays.length) lines.push('    components:');
    if (face.bays.length) lines.push('      bays:', ...face.bays.map(x => `      - ${flow(x)}`));
    if (face.placements.length) lines.push('      placements:', ...face.placements.map(x => `      - ${flow(x)}`));
  }
  for (const f of SIDES.filter(x => draft.sides[x])) {
    lines.push(`  ${f}:`, `    size: ${flow(sideSize(draft, f))}`, `    empty: ${q(draft.sides[f].empty)}`);
  }
  return `${[...lines, ...said.end].join('\n')}\n`;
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
    if (p.minLength !== undefined && v.trim().length < p.minLength) {
      return p.minLength > 1 ? `\`${k}\` must be ${p.minLength} characters or more, got ${v.trim().length}` : `\`${k}\` must not be empty`;
    }
    if (p.enum && !p.enum.includes(v)) return `\`${k}\` must be one of ${p.enum.join(', ')}, got ${JSON.stringify(v)}`;
  }
  return null;
}

const copy = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const KINDS = ['lint', 'facts', 'device', 'figure', 'ears', 'cutouts', 'legends', 'parts', 'part', 'faces', 'ports', 'proposal'];

Object.assign(TOOLS, partTools({ refuse, copy, mm, SEGMENT, put, noneOf, around, inkBox }));

function checkDefinitions(stages) {
  if (!stages || stages.format !== 1 || !Array.isArray(stages.stages) || !stages.stages.length) {
    throw new TypeError('createStagedBuild: stages must be the build\'s proposal/stages.json (format 1)');
  }
  const sides = stages['side-runs'] ?? [];
  for (const r of sides) {
    if (!r.id || !Array.isArray(r.stages) || !r.stages.length) throw new TypeError(`createStagedBuild: side run ${r.id ?? '?'} has no stages`);
    if (!TOOLS[r.opens]?.control || !stages.stages.some(s => s.tools.some(t => t.name === r.opens))) {
      throw new TypeError(`createStagedBuild: side run ${r.id} is opened by ${r.opens}, which no stage of the device offers`);
    }
  }
  for (const s of [...stages.stages, ...sides.flatMap(r => r.stages)]) {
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
  const sides = stages['side-runs'] ?? [];
  const limit = stages.attempts ?? 3;
  const lists = name => s => s.tools.some(t => t.name === name);
  // `runs` is the side runs, by the ref of the part each builds: {part, def,
  // approved, pinned, attempts, done}. `side` is the ref of the one that is open.
  const draft = newDraft();
  // THE DEVICE'S STAGES AND A SIDE RUN'S ARE ONE KIND OF THING: a list of
  // stages, which of them are approved, and what each approval pinned. `scope`
  // is the list the work is in now, the open side run's or the device's.
  const main = { defs, approved: new Set(), pinned: new Map(), attempts: 0 };
  const approved = main.approved, pinned = main.pinned;
  let side = null;
  const scope = () => (side ? draft.runs[side] : main);
  const actions = [];
  let review = null;     // the open stage review
  let handed = null;     // the files edited by hand: the device, a part's contract or skin

  // A REAR NO DOCUMENT SHOWS HAS NOTHING TO BUILD. The stage that chooses its
  // figure is where that is said; the rear's other stages are then passed over.
  const leftOut = s => s.face === 'rear' && !!draft.leftOut.rear && !lists('leave_face_out')(s);
  const open = () => { const sc = scope(); return sc.defs.find(s => !sc.approved.has(s.id) && !leftOut(s)) ?? null; };
  // The stage of the device that is open, whether or not a side run is: the
  // face it builds is the face a tool writes, and a part built in a side run
  // is built for that face's parts answer.
  const building = () => defs.find(s => !approved.has(s.id) && !leftOut(s)) ?? null;
  const faceFor = stage => faceOf(defs.includes(stage) ? stage : building());
  const named = s => `the ${s.id} stage`;
  const Named = s => `${named(s)[0].toUpperCase()}${named(s).slice(1)}`;
  const path = () => `${draft.device.vendor}/${draft.device.name}/device.yaml`;
  // an action made while a side run is open says which part it was made on
  const log = a => { actions.push(side ? { ...a, part: side } : a); return actions.at(-1); };
  const key = f => `${f.box} ${f.path}`;
  const handedDevice = () => !!handed?.some(f => f.box === 'device');
  const toolDevice = () => ({ box: 'device', path: path(), text: deviceYaml(draft.device, draft) });

  // The proposal: the device, and the contract and skin of each part built
  // here. A file edited by hand stands in place of the one the tools write.
  function files() {
    const hand = handed ? copy(handed) : [];
    const base = [...(handedDevice() ? hand.filter(f => f.box === 'device') : draft.panel ? [toolDevice()] : []), ...hand.filter(f => f.box !== 'device')];
    if (!base.length) return [];
    const has = new Set(base.map(key));
    return [...base, ...ownParts().filter(f => !has.has(key(f)))];
  }
  // the parts built here that come with the proposal, each a contract and a skin
  const ownParts = () => Object.keys(draft.runs).sort().flatMap(ref => partFiles(draft.runs[ref].part, { flow, q }));
  const pathsOf = ref => { const at = partPaths(ref); return [at.contract, at.skin]; };
  const handedPart = ref => handed?.find(f => f.box !== 'device' && pathsOf(ref).includes(f.path)) ?? null;
  // The files a stage's output is read from: the proposal, or before anything
  // is drawn the device file with only its name in it.
  function stated() {
    const set = files();
    if (set.length || !draft.device) return set;
    return [{ box: 'device', path: path(), text: deviceYaml(draft.device, draft) }];
  }

  // What one face has for a source: its figure, or why it has none.
  function sourceOf(name) {
    draft.face = name;
    const f = draft.figure;
    const out = { figure: f ? { ...figureOf(f), use: figureUse(f), status: f.u.status(), state: f.u.state() } : null,
      noFigure: draft.noFigure, unchecked: uncheckedOf(draft), leftOut: copy(draft.leftOut[name]) ?? null };
    draft.face = faceFor(open());
    return out;
  }

  function sources() {
    draft.face = 'front';
    const f = draft.figure;
    return {
      device: draft.device ? { ...draft.device, form: draft.form, source: { ...draft.deviceSource } } : null,
      inLibrary: copy(draft.inLibrary),
      facts: Object.values(draft.facts).map(x => ({ ...x })),
      gaps: Object.values(draft.gaps).map(x => ({ ...x })),
      documents: documentsOf(draft).all,
      figure: f ? { ...figureOf(f), use: figureUse(f), status: f.u.status(), state: f.u.state() } : null,
      noFigure: draft.noFigure,
      unchecked: uncheckedOf(draft),
      stops: stopsOf(draft),
      notices: noticesOf(draft),
      faces: Object.fromEntries(FACES.map(name => [name, sourceOf(name)])),
    };
  }

  // The shared candidates of the parts answer, and whether each is built.
  const candidates = () => candidatesOf(draft).map(c => ({ ...c, built: !!draft.runs[c.ref]?.done }));

  // ---- the side runs (#1997) ------------------------------------------------------
  // The stage of the device a side run is inside: the open one when it offers
  // the tool that opens the run (the front's components stage, or the rear's,
  // #1996), else the first stage that does.
  const hostOf = def => (building() && lists(def.opens)(building()) ? building() : defs.find(s => s.id === def.stage) ?? defs.find(lists(def.opens)));
  const stateIn = (sc, s, now) => (sc.approved.has(s.id) ? 'approved' : s !== now ? 'waiting' : review ? 'review' : 'open');
  function runs() {
    return Object.values(draft.runs).map(r => {
      const now = r.part.ref === side ? open() : null;
      return { part: r.part.ref, run: r.def.id, group: r.part.group, for: r.part.for, marks: copy(r.part.marks),
        state: r.done ? 'built' : r.part.ref === side ? 'open' : 'left', files: pathsOf(r.part.ref),
        stages: r.defs.map(s => ({ id: s.id, title: s.title, state: stateIn(r, s, now) })) };
    });
  }

  // The tools that open and leave a side run. They change which stage is
  // open, which no tool of a stage can, so they are the build's own.
  const control = {
    build_component(a) {
      if (!REF.test(a.ref)) return refuse(`\`ref\` is namespace/name@major, as the parts check writes it, got ${JSON.stringify(a.ref)}`);
      if (!draft.parts) return refuse('the parts check has not run. Call check_parts with the parts list of this face first');
      const line = lackingOf(draft).find(l => l.ref === a.ref);
      if (!line) {
        return refuse(`the parts check did not answer ${a.ref} as a part the library lacks. The parts it answered so are: ${lackingOf(draft).map(l => l.ref).join(', ') || 'none'}`);
      }
      const def = sides.find(r => r.opens === 'build_component');
      const run = draft.runs[a.ref] ??= { part: newPart({ ...line, profile: draft.device.profile }), def, defs: def.stages, approved: new Set(), pinned: new Map(), attempts: 0, done: false };
      if (run.done) return refuse(`${a.ref} is built, and its stages are approved. Place it with place_component. Only the person reopens a stage of a part`);
      Object.assign(run.part, { group: line.group, for: line.for, marks: line.marks });
      side = a.ref;
      const candidate = line.group === 'shared-candidate';
      return { part: a.ref, group: line.group, ...(candidate ? { for: line.for, marks: copy(line.marks) } : {}), run: def.id, stage: open().id, files: pathsOf(a.ref),
        say: `The side run for ${a.ref} is open, at ${named(open())}. ${Named(hostOf(def))} waits until the part's last stage is approved.${candidate ? ` ${CANDIDATE_SAYS} Tell the person this once.` : ''}` };
    },
    drop_component(a) {
      const ref = side;
      const def = draft.runs[ref].def;
      delete draft.runs[ref];
      if (handed) handed = handed.filter(f => f.box === 'device' || !pathsOf(ref).includes(f.path));
      if (handed && !handed.length) handed = null;
      side = null;
      return { dropped: ref, reason: a.reason, stage: open()?.id ?? null,
        say: `Nothing of ${ref} stays in the proposal, and ${named(hostOf(def))} is open again. A part placed under that ref has to be removed, or built after all.` };
    },
  };

  function refusal(name, args) {
    const now = open();
    const sc = scope();
    const holders = [...defs, ...sides.flatMap(r => r.stages)].filter(lists(name));
    if (!holders.length) {
      return now
        ? `There is no tool named ${name}. The open stage is ${named(now)}; its tools are: ${now.tools.map(t => t.name).join(', ')}.`
        : `There is no tool named ${name}, and every stage is approved.`;
    }
    const mine = holders.filter(s => sc.defs.includes(s));
    if (!mine.length) {
      // a tool of the device while a part is built, or a tool of a side run while none is open
      // a tool both faces have is spoken of by the stage of the face being built
      const waits = holders.includes(building()) ? building() : holders.filter(s => faceOf(s) === faceOf(building())).at(-1) ?? holders.at(-1);
      if (side) return `${name} belongs to ${named(waits)}, which waits while the part ${side} is built. It opens again once the part's stages are approved.`;
      const def = sides.find(r => r.stages.includes(holders[0]));
      return `${name} belongs to ${named(holders[0])} of a side run, which builds a part the library lacks. Start one with ${def.opens}, in ${named(hostOf(def))}.`;
    }
    if (!now || !mine.includes(now)) {
      // a tool both faces have is spoken of by the stage of the face being built
      const faced = now && mine.filter(s => (s.face ?? 'front') === (now.face ?? 'front')).find(s => sc.approved.has(s.id));
      if (faced) return `${name} belongs to ${named(faced)}, which is approved and protected, so it cannot be changed.`;
      const later = mine.find(s => !sc.approved.has(s.id) && !leftOut(s));
      const out = mine.find(leftOut);
      if (!later && out) return `${name} belongs to ${named(out)}, which is left out: no document shows the rear face.`;
      if (!later) return `${name} belongs to ${named(mine.at(-1))}, which is approved and protected, so it cannot be changed.`;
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
    const action = { stage: open()?.id ?? null, type: 'call', tool: name, args: copy(args) ?? null, ...(side ? { part: side } : {}) };
    let refused = refusal(name, args);
    // A HAND EDIT IS NEVER DROPPED. A tool that writes the device file writes
    // the whole of it from the tools' own draft, which knows nothing of an
    // edit made in the file. So after one, such a tool is refused, and the
    // change is made where the edit was: in the file. The same holds for a
    // part's contract and skin, and the tools that write them.
    if (!refused && handedDevice() && TOOLS[name].writes) {
      refused = `${name}: device.yaml was edited by hand, and this tool would write the whole file again from the tools' own figures and lose that edit. Make this change in the file, and submit the file.`;
    }
    if (!refused && TOOLS[name].part && handedPart(side)) {
      refused = `${name}: ${handedPart(side).path} was edited by hand, and this tool would write the part's files again from the tools' own figures and lose that edit. Make this change in the file, and submit the file.`;
    }
    let result;
    if (!refused) {
      const tool = TOOLS[name];
      draft.face = faceFor(open());
      draft.building = building()?.face ?? 'front';
      const answers = {};
      const ask = async (what, a) => {
        if (asked) return copy(asked[what]) ?? null;
        if (typeof host[what] !== 'function') throw new Error(NO_HOST[what]);
        return (answers[what] = copy(await host[what](a)) ?? null);
      };
      ask.can = what => !!asked || typeof host[what] === 'function';
      try {
        result = tool.control ? await control[name](args) : await tool.run(draft, args, ask, side ? draft.runs[side].part : null);
        if (result?.[REFUSED]) refused = `${name}: ${result[REFUSED]}.`;
      } catch (e) {
        refused = `${name}: ${String(e?.message ?? e).replace(/\.$/, '')}.`;
      }
      if (!refused) {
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
    if (c.ears) {
      // a file edited by hand is lint's to read; a device that is not racked has no ears to state
      if (handedDevice() || !draft.panel || draft.panel.chassis.mount !== 'rack') return [];
      if (!draft.ears) return [failure(c, 'Whether the ears are built into the face or separate is not stated: call set_ears.')];
      const wrong = earsWrong(draft, draft.ears);
      return wrong ? [failure(c, `${wrong[0].toUpperCase()}${wrong.slice(1)}.`)] : [];
    }
    if (c.cutouts) {
      // A FACE LEFT EMPTY IS NOT A FACE WITH NO OPENING. With nothing built the
      // stage used to pass, and only the review's count showed it. A face that
      // really has none says so, with its reason; a hand-edited file is lint's to read.
      if (handedDevice() || draft.cutouts.length || draft.noCutouts) return [];
      return [failure(c, `The ${draft.face} face has no opening yet. Add each one with set_cutout or add_cutout_row, or, for a face with no opening in its metal, say so with no_cutouts and the reason.`)];
    }
    if (c.faces) {
      if (handedDevice()) return [];
      return c.faces.filter(f => !draft.sides[f] && !draft.leftOut[f]).map(f => failure(c,
        `The ${f} face is neither stated nor left out. State it with state_face, or leave it out with leave_face_out and what is missing.`));
    }
    if (c.ports) {
      // each face's ports that no call named a source for, in one sentence a face
      if (handedDevice()) return [];
      return FACES.map(f => [f, portsOf(draft).filter(x => x.face === f && !x.source)]).filter(([, lost]) => lost.length).map(([f, lost]) => failure(c,
        `${lost.length} port${lost.length > 1 ? 's' : ''} of the ${f} face ${lost.length > 1 ? 'are' : 'is'} not named beside a source: ${lost.map(x => x.id).join(', ')}. Cite each with cite_ports and the document and page that shows it.`));
    }
    if (c.proposal) {
      // how a hand-edited file is finished is written in the file, and lint reads it
      if (handedDevice() || !c.proposal.includes('finished')) return [];
      if (!draft.finish) return [failure(c, 'The proposal does not say how it is finished: call finish_proposal.')];
      const out = ['rear', ...SIDES].filter(f => draft.leftOut[f]);
      if (draft.finish.maturity === 'modelled' && out.length) {
        return [failure(c, `The ${out.join(', ')} face${out.length > 1 ? 's are' : ' is'} left out, so the proposal is not \`modelled\`: finish it as \`draft\` with finish_proposal.`)];
      }
      return [];
    }
    if (c.legends) {
      // every legend belongs to an opening of this face, or to the whole unit; a file edited by hand is lint's to read
      if (handedDevice()) return [];
      const there = new Set(['chassis', ...draft.cutouts.map(x => x.id), ...seated(draft).map(x => x.id)]);
      return draft.legends.flatMap(l => owners(l.for).filter(o => !there.has(o)).map(o => failure(c,
        `${l.text !== undefined ? 'Legend' : 'Mark'} ${l.id} is for ${o}, and the ${draft.face} face has no opening of that name. Its openings are: ${draft.cutouts.map(x => x.id).join(', ') || 'none'}.`)));
    }
    if (c.parts) {
      if (handedDevice()) return [];
      const out = [];
      if (seated(draft).length && !draft.parts) out.push(failure(c, 'The parts check has not run: call check_parts with the parts list of this face.'));
      const ok = answered(draft);
      // a part the library lacks is built in its side run before it is placed
      const lacking = new Map(lackingOf(draft).map(l => [l.ref, l]));
      const said = new Set();
      // a bay is held to the same: each module it takes is one the parts check answered, and is built
      const takes = draft.bays.flatMap(b => b.accepts.map(ref => ({ id: b.id, ref, takes: true })));
      for (const x of draft.parts ? [...draft.placements, ...takes] : []) {
        if (said.has(x.ref)) continue;
        const run = draft.runs[x.ref];
        const places = x.takes ? 'takes' : 'places';
        const what = lacking.get(x.ref)?.group === 'shared-candidate' ? 'the shared candidate' : 'the new vendor component';
        if (!ok.has(x.ref)) out.push(failure(c, `${x.id} ${places} ${x.ref}, which the parts check did not answer. Add its line to the parts list and call check_parts again.`));
        else if (lacking.has(x.ref) && !run) out.push(failure(c, `${x.id} ${places} ${what} ${x.ref}, which is not built yet: build it in its side run, which build_component starts.`));
        else if (lacking.has(x.ref) && !run.done) out.push(failure(c, `${x.id} ${places} ${what} ${x.ref}, whose side run is not finished: go back into it with build_component.`));
        else continue;
        said.add(x.ref);
      }
      return out;
    }
    if (c.part) {
      // the part the open side run builds; a file of it edited by hand is lint's to read
      const part = draft.runs[side]?.part;
      if (!part) return [];
      const at = partPaths(part.ref);
      const hand = p => !!handed?.some(f => f.path === p);
      if (c.part.includes('stated') && !part.body && !hand(at.contract)) {
        return [failure(c, `The part ${part.ref} has no body yet: state its class, its size and the source of the size with set_part_body.`)];
      }
      if (c.part.includes('drawn') && !part.shapes.length && !part.texts.length && !part.plain && !hand(at.skin)) {
        return [failure(c, `Nothing is drawn on the face of ${part.ref} yet. Draw it with draw_part_shape and print_part_text, or, for a face that is a plain plate, say so with plain_part_face and the reason.`)];
      }
      return [];
    }
    const f = draft.figure;
    const outcome = draft.leftOut[draft.face] ? 'left-out' : draft.noFigure ? 'none' : !f ? null : { measure: 'aligned', count: 'counted' }[figureUse(f)] ?? null;
    if (outcome && c.figure.includes(outcome)) return [];
    if (outcome) return [failure(c, `${uncheckedOf(draft)} This stage needs a figure that is ${c.figure.join(' or ')}.`)];
    return [failure(c, f ? figureLacks(f)
      : `No figure is chosen for the ${draft.face} face. Choose one with choose_figure, or say there is none with no_figure.`)];
  }

  // What lint says of the proposal as it stands, asked once for one submission
  // however many stages are read from it.
  function linting() {
    let asked = null;
    const run = lint ?? (async f => (await import('./proposal.js')).lintProposal(f, lintOptions ?? {}));
    return () => (asked ??= run(files()));
  }

  const libraryPath = p => String(p.path ?? '').replace(/^components\//, '');

  async function failuresOf(stage, asked = linting()) {
    draft.face = faceFor(stage);
    const out = stage.checks.filter(c => !c.lint).flatMap(held);
    // a check that the proposal is clean reads every error lint finds, of any rule
    const whole = c => !!c.proposal?.includes('clean');
    const linted = stage.checks.filter(c => c.lint || whole(c));
    if (!linted.length) return out;
    // a stage of a side run reads only the files of the part it builds
    const own = scope().defs.includes(stage) && side ? new Set(pathsOf(side)) : null;
    if (own ? !files().some(f => own.has(f.path)) : !files().length) {
      return own ? out : [...out, ...linted.map(c => failure(c,
        `Nothing has been built in ${named(stage)} yet. Its tools are: ${stage.tools.map(t => t.name).join(', ')}.`))];
    }
    const { problems } = await asked();
    draft.face = faceFor(stage);
    // a finding the check is excused for: one on the files of a part the parts check marked
    const marked = new Set(candidatesOf(draft).filter(x => x.newStandard).flatMap(x => pathsOf(x.ref)));
    const excused = (c, p) => c.unless === 'new-standard-needed' && marked.has(libraryPath(p));
    const fails = (c, p) => (whole(c) ? p.severity === 'error' : c.lint.includes(p.rule) && (c.severity !== 'error' || p.severity === 'error') && !excused(c, p))
      && (!own || own.has(libraryPath(p)));
    return [...out, ...linted.flatMap(c => problems.filter(p => fails(c, p)).map(p => ({
      check: c.id, says: c.says, rule: p.rule, severity: p.severity, line: p.line ?? null, message: p.message, hint: p.hint ?? null,
    })))];
  }

  // One submission's outcome, from the checks or from a record being replayed.
  // `output` is the stage's output as the submitted files state it, where the
  // caller can read one (`outputs`): an approval pins it.
  // `later` is what the approved stages after this one answered when their
  // checks were run again on the same files: [{stage, passed, failures}].
  function settle(stage, failures, output, later) {
    const sc = scope();
    const passed = failures.length === 0;
    if (!passed) sc.attempts += 1;
    if (passed || sc.attempts >= limit) {
      review = { stage: stage.id, ...(side ? {} : { face: faceOf(stage) }), passed, failures: copy(failures), shows: copy(stage.review.shows), attempts: sc.attempts };
      // a review of a side run's stage says which part it is of
      if (side) Object.assign(review, { part: side, run: sc.def.id });
      if (passed && output !== undefined) review.output = copy(output);
      // what the person chooses by approving: told in the review of the stage that names the device
      const notices = stage.tools.some(t => t.name === 'set_device') ? noticesOf(draft) : [];
      if (notices.length) review.notices = notices;
      // the stage that places the parts lists the shared candidates, and says once what one is
      if (stage.tools.some(t => t.name === 'build_component') && candidates().length) {
        review.candidates = candidates();
        review.notices = [...(review.notices ?? []), { id: 'shared-candidate', says: CANDIDATE_SAYS }];
      }
      if (passed && later?.length) review.later = copy(later);
      // the audit shows every port by name, and how the proposal is finished
      if (lists('finish_proposal')(stage)) Object.assign(review, { ports: portsOf(draft), finished: finished() });
    }
    const action = log({ stage: stage.id, type: 'submit', passed, failures: copy(failures), review: !!review });
    if (review?.output !== undefined) action.output = copy(review.output);
    if (review?.later) action.later = copy(review.later);
    const out = { ok: true, passed, failures: copy(failures), review: copy(review) };
    if (!review) out.attemptsLeft = limit - sc.attempts;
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

  // A file handed in exactly as the tools wrote it is no edit, and the tools
  // go on writing it. One that differs is kept, and stays the hand's from then
  // on: the tools' own figures no longer describe it.
  function adopt(set) {
    const given = set.map(f => ({ box: f.box, path: f.path.replace(/^(devices|components)\//, ''), text: f.text }));
    log({ stage: open().id, type: 'edit', files: copy(given) });
    const tools = new Map(ownParts().map(f => [key(f), f.text]));
    const was = new Set((handed ?? []).map(key));
    const kept = given.filter(f => was.has(key(f)) || (f.box === 'device'
      ? !draft.panel || f.text !== toolDevice().text : tools.get(key(f)) !== f.text));
    handed = kept.length ? kept : null;
  }

  // THE FILES A STAGE OF A SIDE RUN OWNS, as the proposal holds them now: what
  // its approval pins. The kit writes these files itself, so it reads them
  // with no help from the caller.
  function partOutput(ref, stage, set = files()) {
    const { folder } = partPaths(ref);
    return Object.fromEntries(stage.output.map(name => [name, set.find(f => f.path === `${folder}/${name}`)?.text ?? null]));
  }
  // An approved stage of a part whose file changed without the stage being
  // reopened. The stages after the open one in the open run are left out:
  // they are checked again by the submission itself.
  function partChanges(set) {
    const failures = [];
    for (const r of Object.values(draft.runs)) {
      const ref = r.part.ref;
      const now = ref === side ? r.defs.indexOf(open()) : r.defs.length;
      for (const stage of r.defs.slice(0, now < 0 ? r.defs.length : now).filter(s => r.approved.has(s.id) && r.pinned.has(s.id))) {
        const was = r.pinned.get(stage.id), is = partOutput(ref, stage, set);
        for (const name of Object.keys(was)) {
          if (was[name] !== is[name]) {
            failures.push({ check: 'approved-output', says: APPROVED_SAYS, stage: stage.id, part: ref, rule: null, severity: 'error', line: null,
              message: `${Named(stage)} of ${ref} is approved and its ${name} changed. The person reopens ${named(stage)} of the part to change it.`, hint: null });
          }
        }
      }
    }
    return failures;
  }

  async function submit({ files: set } = {}) {
    const refused = submitRefusal() ?? (set === undefined ? null : handRefusal(set));
    if (refused) return { ok: false, refused };
    if (set !== undefined) adopt(set);
    const now = open();
    const sc = scope();
    const asked = linting();
    const failures = await failuresOf(now, asked);
    // a stage is not submitted over a changed output of an approved one
    if (outputs && approved.size) failures.push(...(await check()).failures);
    else failures.push(...partChanges(files()));
    const output = failures.length ? undefined
      : side ? partOutput(side, now)
        : outputs ? (await outputs(stated()))[now.id] ?? null : undefined;
    // A STAGE THAT WAS REOPENED HAS APPROVED STAGES AFTER IT. They are kept, and
    // their checks are run again on what this stage now leaves them. The review
    // shows the answers, and an approval sends back only the ones that fail.
    const later = [];
    if (!failures.length) {
      for (const s of sc.defs.slice(sc.defs.indexOf(now) + 1).filter(x => sc.approved.has(x.id))) {
        const found = await failuresOf(s, asked);
        later.push({ stage: s.id, passed: !found.length, failures: found });
      }
    }
    return settle(now, failures, output, later);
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
    // and the files of each part built here, against what its stages' reviews showed
    failures.push(...partChanges(set ? set.map(f => ({ ...f, path: f.path.replace(/^(devices|components)\//, '') })) : files()));
    return { ok: true, passed: !failures.length, failures, approved: defs.filter(s => approved.has(s.id)).map(s => s.id) };
  }

  function verdict({ approved: yes, notes } = {}) {
    if (!review) return { ok: false, refused: 'No stage review is open, so there is nothing to give a verdict on.' };
    const sc = scope();
    const stage = sc.defs.find(s => s.id === review.stage);
    if (yes === true) {
      if (!review.passed) {
        return { ok: false, refused: `${Named(stage)} cannot be approved while its checks fail. Say what to change instead.` };
      }
      sc.approved.add(stage.id);
      if (review.output !== undefined) sc.pinned.set(stage.id, review.output);
      // a later stage whose checks now fail comes back to review; the rest stay approved
      const returned = (review.later ?? []).filter(l => !l.passed).map(l => l.stage);
      for (const id of returned) { sc.approved.delete(id); sc.pinned.delete(id); }
      // a stage of a part that was kept is pinned again, to what this approval leaves it
      if (side) for (const s of sc.defs.filter(x => x !== stage && sc.approved.has(x.id))) sc.pinned.set(s.id, partOutput(side, s));
      review = null;
      sc.attempts = 0;
      const action = log({ stage: stage.id, type: 'verdict', approved: true, ...(returned.length ? { returned } : {}) });
      // THE LAST STAGE OF A SIDE RUN: the part is built, and the work is back in
      // the stage that opened the run
      let built = null;
      if (side && !open()) {
        sc.done = true;
        built = { part: side, run: sc.def.id };
        action.built = side;
        side = null;
      }
      return { ok: true, approved: true, next: open()?.id ?? null, ...(returned.length ? { returned } : {}), ...(built ? { built } : {}) };
    }
    if (typeof notes !== 'string' || !notes.trim()) {
      return { ok: false, refused: 'A verdict is an approval or notes that say what is wrong.' };
    }
    review = null;
    sc.attempts = 0;
    log({ stage: stage.id, type: 'verdict', approved: false, notes });
    return { ok: true, approved: false, notes, stage: stage.id };
  }

  // REOPENING AN APPROVED STAGE. It is the person's to do, as a verdict is: an
  // agent has no tool for it. The stage opens again with its tools, and its
  // output is no longer pinned. A review that was waiting on a later stage is
  // closed, and that stage is submitted again in its turn. The stages after it
  // that were approved stay approved.
  // A STAGE OF A PART is reopened by its id and the part's ref. That goes back
  // into the part's side run, so the stage that opens the run has to be the
  // open one. Reopening a stage of the device while a part is being built
  // leaves the run as it stands, and build_component goes back into it.
  function reopen(id, { part } = {}) {
    const all = [...defs, ...sides.flatMap(r => r.stages)];
    const stage = all.find(s => s.id === String(id));
    if (!stage) return { ok: false, refused: `There is no stage named ${id}. The stages are: ${defs.map(s => s.id).join(', ')}.` };
    const at = open()?.id ?? null;
    const closed = review?.stage ?? null;
    if (defs.includes(stage)) {
      if (!approved.has(stage.id)) return { ok: false, refused: `${Named(stage)} is not approved, so there is nothing to reopen.` };
      const left = side;
      log({ stage: at, type: 'reopen', reopened: stage.id });
      approved.delete(stage.id);
      pinned.delete(stage.id);
      review = null;
      main.attempts = 0;
      side = null;
      const kept = defs.slice(defs.indexOf(stage) + 1).filter(s => approved.has(s.id)).map(s => s.id);
      return { ok: true, reopened: stage.id, closed, kept, ...(left ? { left } : {}) };
    }
    const having = Object.values(draft.runs).filter(r => r.defs.includes(stage) && r.approved.has(stage.id)).map(r => r.part.ref);
    const ref = part ?? (having.includes(side) ? side : having.length === 1 ? having[0] : null);
    const run = ref ? draft.runs[ref] : null;
    if (!run || !run.approved.has(stage.id)) {
      return { ok: false, refused: part || !having.length
        ? `${Named(stage)} of ${part ?? 'a part'} is not approved, so there is nothing to reopen.`
        : `${Named(stage)} is approved for more than one part. Say which: ${having.join(', ')}.` };
    }
    const hostStage = hostOf(run.def);
    if (side !== ref && (side || building() !== hostStage)) {
      return { ok: false, refused: side ? `The part ${side} is being built. Finish or drop it before a stage of ${ref} is reopened.`
        : `A part is changed while ${named(hostStage)} is open, and it is not. Reopen ${named(hostStage)} first.` };
    }
    actions.push({ stage: at, type: 'reopen', reopened: stage.id, part: ref });
    side = ref;
    run.approved.delete(stage.id);
    run.pinned.delete(stage.id);
    run.done = false;
    run.attempts = 0;
    review = null;
    const kept = run.defs.slice(run.defs.indexOf(stage) + 1).filter(s => run.approved.has(s.id)).map(s => s.id);
    return { ok: true, reopened: stage.id, part: ref, closed, kept };
  }

  // HOW THE PROPOSAL IS FINISHED. `clean` is true once the stage that finishes
  // it has passed its checks at maturity `modelled`: a clean proposal lints
  // with no error there and has all six faces. `faces` says what became of each.
  function finished() {
    const audit = defs.find(lists('finish_proposal'));
    const passedAudit = !!audit && (approved.has(audit.id) || (review?.stage === audit.id && review.passed));
    const side = f => (draft.leftOut[f] ? 'left-out' : draft.sides[f] ? 'stated' : 'waiting');
    return { ...finishOf(draft), clean: passedAudit && draft.finish?.maturity === 'modelled',
      faces: { front: draft.panel ? 'built' : 'waiting', rear: draft.leftOut.rear ? 'left-out' : begun(draft.faces.rear) ? 'built' : 'waiting',
        ...Object.fromEntries(SIDES.map(f => [f, side(f)])) } };
  }

  // WHAT ON THE FACE A PERSON CAN POINT AT (spec #1984, story 33): each
  // opening, legend and part the tools made, with its box in the face's
  // millimetres for a page to lay a hit area over, and `says`, the name and
  // figures the agent already knows it by. In drawing order: a part lies over
  // its opening, so it comes after it. A mark that is a path has no box here.
  function pointable() {
    const at = x => `at ${x.at[0]}, ${x.at[1]}`;
    const marked = new Set(candidatesOf(draft).map(c => c.ref));
    const out = FACES.flatMap(face => {
      draft.face = face;
      return [
        ...draft.cutouts.map(c => ({ kind: 'cutout', id: c.id, face, box: boxOf([c]),
          says: `the opening ${c.id}, ${c.size[0]} x ${c.size[1]} mm ${at(c)}` })),
        ...draft.legends.filter(l => l.text !== undefined).map(l => ({ kind: 'legend', id: l.id, face, box: inkBox(l),
          says: `the legend ${l.id}, ${JSON.stringify(l.text)}, ${at(l)}` })),
        ...draft.placements.map(x => ({ kind: 'component', id: x.id, face, box: boxOfPart(draft, x),
          says: `the part ${x.id}, ${x.ref}${marked.has(x.ref) ? ', a shared candidate' : ''}, ${at(x)}` })).filter(x => x.box),
        ...draft.bays.map(b => ({ kind: 'bay', id: b.id, face, box: bayBox(b),
          says: `the bay ${b.id}, ${b.size.w} x ${b.size.h} mm ${at(b)}${b.default ? `, with ${b.default} in it` : ', empty'}` })),
      ];
    });
    draft.face = faceFor(open());
    return out;
  }

  const api = {
    pointable,
    stages() {
      const now = building();
      // the stage that opened a side run waits for it: `paused`. A rear's stage is `left-out` when no document shows the rear
      return defs.map(s => ({ id: s.id, title: s.title,
        state: side && s === now ? 'paused' : leftOut(s) && !approved.has(s.id) ? 'left-out' : stateIn(main, s, now) }));
    },
    runs,
    reopen,
    // What each approved stage's review showed, for a check that has no record
    // (`proposal_stages.py --check`). Plain JSON, with nothing of the machine in it.
    pins() {
      return {
        format: 1,
        device: draft.device ? `${draft.device.vendor}/${draft.device.name}` : null,
        approved: Object.fromEntries(defs.filter(s => approved.has(s.id) && pinned.has(s.id)).map(s => [s.id, copy(pinned.get(s.id))])),
      };
    },
    stage() {
      const now = open();
      return now ? { ...copy(now), state: review ? 'review' : 'open', attempts: scope().attempts, ...(side ? { part: side, run: scope().def.id } : {}) } : null;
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
    candidates,
    ports: () => portsOf(draft),
    finished,
    // a part being built or built here, as its tools hold it, for a review to list
    part: ref => copy(draft.runs[ref ?? side]?.part ?? null),
    record: () => ({ format: RECORD_FORMAT, device: draft.device ? { ...draft.device } : null, actions: copy(actions) }),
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

/** THE FORMAT OF AN ACTION RECORD. It goes up whenever a recorded call would
 *  build a different proposal than it did: a record is replayed to get the
 *  same files back, so one from another version is refused, in words, and is
 *  never replayed into something else. 3 is #1998: the facts, the gaps and the
 *  citations are written into the device file. */
// ---- facts a page and a checkout both ask of the kit --------------------------------
const folded = v => String(v ?? '').trim().toLowerCase();

/** The library's entry for a device, `{ref}`, or null. `devices` is every
 *  device the library holds, `[{ns, name, manufacturer, model}]`: the build's
 *  devices.json on a page, the device files in a checkout. A device is held
 *  when its folder is, or when one of the same maker and model is under any
 *  folder, whatever case it is written in. A host's `known` answers with
 *  this, so the page and a checkout stop at the same devices (ADR 0002). */
export function knownDevice(devices, { vendor, name, manufacturer, model } = {}) {
  const same = d => folded(manufacturer) && folded(model) && folded(d.manufacturer) === folded(manufacturer) && folded(d.model) === folded(model);
  const d = devices.find(x => x.ns === vendor && x.name === name) ?? devices.find(same);
  return d ? { ref: `${d.ns}/${d.name}` } : null;
}

/** What every agent connection tells its AI (ADR 0004), from the stages
 *  document: `{rules: [{id, says}], rear}`. `rear` is the sentence a stage
 *  that builds the rear adds, and '' for any other stage or none. The rules
 *  are stated once, beside the stage definitions; a connection adds only how
 *  its own AI loops and answers. */
export function agentRules(stages, stage = null) {
  const agent = stages?.agent;
  if (!Array.isArray(agent?.rules) || typeof agent.rear !== 'string') {
    throw new TypeError('agentRules: this stages document has no `agent` rules; it was written by an earlier build. Build it again');
  }
  return { rules: agent.rules.map(r => ({ ...r })), rear: stage?.face === 'rear' ? agent.rear : '' };
}


export const RECORD_FORMAT = 3;

/** Why `record` is not replayed here, as a sentence, or null when it is one
 *  this version reads. For a page or a command that is handed a record. */
export function recordRefusal(record) {
  if (record && record.format === RECORD_FORMAT && Array.isArray(record.actions)) return null;
  const f = record?.format;
  const why = !Number.isInteger(f) ? ''
    : f === 1 ? ' (it is format 1, from before the device was named by a tool)'
      : f < RECORD_FORMAT ? ` (it is format ${f}, which an earlier version of the staged build wrote: replayed now it would not rebuild the same proposal, so it is not replayed. Build the device again, or replay it with the version that made it)`
        : f > RECORD_FORMAT ? ` (it is format ${f}, which a later version of the staged build wrote: update this one to replay it)` : '';
  return `not an action record of format ${RECORD_FORMAT}${why}`;
}

/** A proposal being built in stages. See the top of this file. */
export function createStagedBuild(options) {
  return make(options).api;
}

/** The build a record gives, with no model, no lint and no host. */
export async function replayRecord(record, { stages, lint, lintOptions, outputs, host } = {}) {
  if (!record || record.format !== RECORD_FORMAT || !Array.isArray(record.actions)) {
    throw new TypeError(`replayRecord: ${recordRefusal(record)}`);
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
      const r = settle(open(), a.failures ?? [], a.output, a.later);
      if (r.passed !== a.passed || !!r.review !== !!a.review) stop(i, 'the submission does not end as recorded');
    } else if (a.type === 'verdict') {
      const r = api.verdict({ approved: a.approved, notes: a.notes });
      if (!r.ok) stop(i, r.refused);
    } else if (a.type === 'reopen') {
      const r = api.reopen(a.reopened, a.part ? { part: a.part } : undefined);
      if (!r.ok) stop(i, r.refused);
    } else {
      stop(i, `there is no action of type ${JSON.stringify(a.type)}`);
    }
  }
  return api;
}
