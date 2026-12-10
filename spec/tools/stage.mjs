#!/usr/bin/env node
// A build stage run from a checkout (#1986, spec #1984, ADR 0004).
//
// The modelling skill follows the same staged procedure as the Add a device
// page. This command is the kit's staged build (`createStagedBuild` in
// kit/proposal-stages.js) with two things a checkout supplies: the stage
// definitions read straight from spec/schemas/build-stages.yaml and the guide
// (`proposal_stages.py --json`, so no build is needed), and the library's lint
// run as Python on this checkout. The build's state is an action record in a
// JSON file, replayed on every call.
//
//   node spec/tools/stage.mjs definition
//   node spec/tools/stage.mjs start   --record r.json
//   node spec/tools/stage.mjs status  --record r.json
//   node spec/tools/stage.mjs call    --record r.json set_device '{"vendor": "acme", "name": "sw-48", "manufacturer": "Acme", "model": "SW-48", "form": "fixed", "document": "sw-48.pdf", "page": 1}'
//   node spec/tools/stage.mjs call    --record r.json --figure page-2.png choose_figure '{"document": "sw-48.pdf", "page": 2, "view": "face-on"}'
//   node spec/tools/stage.mjs call    --record r.json set_panel '{"width": 440, "height": 43.6, "depth": 300, "ru": 1, "source": "..."}'
//   node spec/tools/stage.mjs submit  --record r.json
//   node spec/tools/stage.mjs verdict --record r.json approve
//   node spec/tools/stage.mjs verdict --record r.json notes "the panel is 2 mm too wide"
//   node spec/tools/stage.mjs files   --record r.json [--out library]
//   node spec/tools/stage.mjs submit  --record r.json --from library
//   node spec/tools/stage.mjs check   --record r.json --from library
//   node spec/tools/stage.mjs review  --record r.json --out review.html
//   node spec/tools/stage.mjs reopen  --record r.json panel
//   node spec/tools/stage.mjs reopen  --record r.json part-body --part acme/psu-150w@1
//   node spec/tools/stage.mjs pins    --record r.json --out pins.json
//   node spec/tools/stage.mjs replay  --record zip/record.json --proposal zip [--out library]
//
// Every answer is one JSON document on stdout. `status` is the open stage with
// its instructions, tools, checks and review. `files --out` writes the proposal
// under that folder (`devices/<vendor>/<name>/device.yaml`). The exit status is
// 0 when the command ran, whatever the stage answered, and 2 when it could not.
//
// A FILE EDITED BY HAND (#1993). The procedure does not fix how an edit is
// made, so the skill may edit device.yaml instead of calling a tool.
// `submit --from <folder>` reads the device from that folder, where
// `files --out` put it, and submits it as the proposal. `check --from <folder>`
// compares the device there with what each approved stage's review showed. It
// exits 1, with the failures, when an approved stage's output changed.
//
// REOPENING (#1994). `reopen <stage>` opens an approved stage again. Only the
// person decides it: the skill runs it when they say so, never on its own.
// The stages after it stay approved. When the reopened stage is submitted,
// their checks run again, the review lists what they said (`review.later`),
// and an approval sends back only the ones that fail (`returned`).
//
// A PART THE LIBRARY LACKS (#1997) is built in a side run: `call build_component`
// in the components stage opens it, and `status`, `call`, `submit`, `review` and
// `verdict` then work on the part's own stages until the last one is approved.
// `status` lists the runs, each with the two files of its part. The skill may
// write those files by hand under `<folder>/components/` and hand them in with
// `submit --from <folder>`, as it does the device. `reopen <stage> --part <ref>`
// opens an approved stage of a built part again, on the person's word only.
//
// A PROPOSAL FROM THE ADD A DEVICE PAGE (#1998) arrives as a zip: the
// proposal's files laid out as the library lays them out, and `record.json`,
// the action record they were built by. `replay --record <zip>/record.json
// --proposal <zip>` builds the record again with no model, no lint and no
// document, and compares what it builds with the files in the zip, file by
// file. It exits 0 when they are the same and 1 when they are not, naming
// each file. With `--out <folder>` a proposal that is the same is written
// there. A record of another format is refused in words, exit 2.
//
// THE CHECK WITH NO RECORD (#1994). The record is the session's and is not
// committed, so `check` cannot run where the record is not. `pins --out` writes
// what each approved stage's review showed, as plain JSON with no path of this
// machine in it, and
//   python3 -m portrayal.proposal_stages --check pins.json --library library
// compares the device under that folder with it, exit 1 when an approved
// stage's output changed. It needs no Node, no record and no build.
//
// THE STAGE REVIEW (#1993). `review` writes a local page for the open stage
// review and changes nothing: the skill then stops and waits for the person's
// answer in the chat, and gives it with `verdict`. The page is what the Add a
// device page shows at the same review, made by the same code: `reviewContent`
// in the kit puts the library's own drawing of the proposal over the source
// underlay.
//
// WHAT THE CHECKOUT ANSWERS A TOOL. The staged build asks its host what it
// cannot know itself. Here: whether the library holds a device already (a
// device.yaml under library/devices), and the size of the figure in pixels,
// read from the PNG or JPEG named with `--figure` on the `choose_figure` call.
// The documents themselves are not held here: the skill reads them with its
// own tools, and the reading tools of the sources stage say so. For the
// components stage it answers the parts check (the kit's own, over the index
// in library/dist, so that stage needs a build) and the size of a library
// part with the opening it composes (`proposal_stages.py --component`).
//
// THE REAR, THE OTHER FOUR FACES AND THE AUDIT (#1996). The rear is built by
// the front's stages again, with a figure of its own: name it with `--figure`
// on the `choose_figure` call of the stage that opens the rear. `status` also
// answers `finished`: how the proposal is finished, what is missing, and
// whether it is a clean proposal. The audit's review page lists every port by
// name beside its source and puts each face beside its source over the same
// millimetres. It does not draw the 3D object: the page says how to see it.
//
// THE SOURCE UNDERLAY is part of the build: `choose_figure` starts it and the
// `underlay_*` tools of the sources stage scale, prove, check and place it, so
// every step is in the action record. The figure goes UNDER the model only
// once it may be measured; otherwise the page shows it beside the model and
// says the face is not checked against a drawing.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { agentRules, createStagedBuild, knownDevice, replayRecord } from '../../kit/proposal-stages.js';
import { reviewContent } from '../../kit/proposal-review.js';
import { checkParts } from '../../kit/proposal-parts.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');

// This checkout's tools, whatever `portrayal` is installed elsewhere.
function python(args, input) {
  const env = { ...process.env, PYTHONPATH: join(ROOT, 'spec', 'tools') };
  const p = spawnSync(process.env.PYTHON || 'python3', args, { cwd: ROOT, env, input, encoding: 'utf8', maxBuffer: 64 << 20 });
  if (p.error) throw p.error;
  if (p.status !== 0) throw new Error(`python3 ${args.join(' ')} failed:\n${p.stderr || p.stdout}`);
  return JSON.parse(p.stdout);
}

/** The stage definitions, from this checkout's build-stages.yaml and guide. */
export function checkoutStages() {
  return python(['-m', 'portrayal.proposal_stages', '--json']);
}

/** `lint` for createStagedBuild: the library's lint on this checkout, the
 *  Python behind lintProposal, one process per check. */
export function checkoutLint() {
  return async files => python(['-m', 'portrayal.proposal', '--library', 'library', '--schemas', 'spec/schemas'], JSON.stringify(files));
}

/** `outputs` for createStagedBuild: each stage's output as a file set states
 *  it, read by this checkout's `proposal_stages.py`. */
export function checkoutOutputs() {
  return async files => python(['-m', 'portrayal.proposal_stages', '--outputs'], JSON.stringify(files));
}

/** `render` for reviewContent: the library's renderer on this checkout, the
 *  Python behind renderProposal. `options.without` names layers to leave out. */
export function checkoutRender() {
  return async (files, { config, without = [] } = {}) => python(
    ['-m', 'portrayal.proposal_render', '--library', 'library', '--schemas', 'spec/schemas',
      ...(config ? ['--config', config] : []), ...without.flatMap(w => ['--without', w])],
    JSON.stringify(files));
}

// ---- what the checkout answers a tool -------------------------------------------
// The width and height of a PNG or a JPEG, from its header.
function pixelSize(path) {
  const b = readFileSync(path);
  if (b.length > 24 && b.readUInt32BE(0) === 0x89504e47) return { width: b.readUInt32BE(16), height: b.readUInt32BE(20) };
  if (b.length > 4 && b[0] === 0xff && b[1] === 0xd8) {
    for (let i = 2; i + 9 < b.length;) {
      if (b[i] !== 0xff) break;
      const marker = b[i + 1];
      // a start-of-frame segment holds the size; the others are skipped by their length
      if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
        return { width: b.readUInt16BE(i + 7), height: b.readUInt16BE(i + 5) };
      }
      i += 2 + b.readUInt16BE(i + 2);
    }
  }
  throw new Error(`${path} is not a PNG or a JPEG; render the page to one first (pdftoppm -r 600 -png)`);
}

/** Every device this checkout's library holds, `[{ns, name, manufacturer,
 *  model}]`, as the build's devices.json lists them for a page. Read from the
 *  device files, so it needs no build: `manufacturer:` and `model:` are plain
 *  top-level lines of a device.yaml. */
export function libraryDevices(root = join(ROOT, 'library', 'devices')) {
  const line = (text, key) => {
    const m = text.match(new RegExp(`^${key}:[ \\t]*(.*?)[ \\t]*$`, 'm'));
    if (!m) return undefined;
    const v = m[1].replace(/\s+#.*$/, '');
    const q = v.match(/^(['"])(.*)\1$/);
    return q ? (q[1] === "'" ? q[2].replace(/''/g, "'") : q[2]) : v;
  };
  const out = [];
  const folders = at => (existsSync(at) ? readdirSync(at, { withFileTypes: true }).filter(e => e.isDirectory()).map(e => e.name) : []);
  for (const ns of folders(root)) {
    for (const name of folders(join(root, ns))) {
      const at = join(root, ns, name, 'device.yaml');
      if (!existsSync(at)) continue;
      const text = readFileSync(at, 'utf8');
      out.push({ ns, name, manufacturer: line(text, 'manufacturer'), model: line(text, 'model') });
    }
  }
  return out;
}

/** `host` for createStagedBuild: what this checkout answers the tools.
 *  `figure` is the path of the rendered page or image the next
 *  `choose_figure` is about. */
export function checkoutHost({ figure } = {}) {
  const host = {
    // the kit's own match, as the page asks it: the folder, or the same maker and model under any folder
    known: async device => knownDevice(libraryDevices(), device),
    // a library part's size and the opening it composes, read from its contract
    component: async ({ ref }) => python(['-m', 'portrayal.proposal_stages', '--component', ref]),
    // the kit's parts check, over the index this checkout's build published
    parts: async ({ list }) => {
      const dist = join(ROOT, 'library', 'dist');
      const read = name => {
        if (!existsSync(join(dist, name))) throw new Error('the parts check reads the library\'s published index, and this checkout has no build. Run ./build.sh, then call it again');
        return JSON.parse(readFileSync(join(dist, name), 'utf8'));
      };
      return checkParts(list, { components: read('components.json').components, vendors: read('vendors.json'), standards: read('standards.json') });
    },
  };
  if (figure) host.figure = async () => ({ ...pixelSize(figure), dpi: null, file: resolve(figure) });
  return host;
}

// ---- the local review page ------------------------------------------------------
const esc = v => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** The page a stage review is read on: `content` is reviewContent's answer,
 *  `stage` the open stage, `device` the record's. One file that loads nothing
 *  but the figure, and sends nothing. */
export function reviewPage(content, { stage, device, part = null }) {
  const table = rows => `<table>${rows.map(r => `<tr>${r.map((c, i) => (i ? `<td>${esc(c ?? '')}</td>` : `<th>${esc(c)}</th>`)).join('')}</tr>`).join('')}</table>`;
  const shows = content.shows.map(s => {
    const parts = [];
    if (s.undrawn) parts.push('<p class="note">This page does not draw this yet.</p>');
    for (const stop of s.stops ?? []) parts.push(`<p class="failed">${esc(stop)}</p>`);
    for (const notice of s.notices ?? []) parts.push(`<p class="note" data-notice>${esc(notice)} Approving this stage is your choice to carry on.</p>`);
    if (s.note && !s.three) parts.push(`<p class="note">${esc(s.note)}</p>`);
    if (s.picture) {
      parts.push(`<div class="picture">${s.picture}</div>`);
      if (s.figure === 'under' && s.picture.includes('class="stage-model"')) {
        parts.push('<p class="fade"><label>Figure only <input type="range" min="0" max="100" value="60" data-fade> model only</label> <button type="button" data-flip>Flip</button></p>');
      }
    }
    if (s.beside?.href) parts.push(`<p>The figure, beside the model:</p><img class="beside" alt="the source figure" src="${esc(s.beside.href)}">`);
    if (s.facts) parts.push(table(s.facts.map(f => [f.name, f.value, f.source])));
    if (s.gaps?.length) parts.push(`<h3>Not found in the documents</h3>${table(s.gaps.map(g => [g.name, g.note]))}`);
    if (s.figures?.length) parts.push(table(s.figures.map(f => [f.name, f.value])));
    // the audit (#1996): every port by name beside its source, and each face beside its source
    if (s.ports) {
      parts.push(s.ports.length
        ? `<table data-ports="${s.ports.length}"><tr><th>Port</th><th>Id</th><th>Face</th><th>Part</th><th>Source</th></tr>${s.ports.map(p =>
          `<tr><th>${esc(p.name)}</th><td>${esc(p.id)}</td><td>${esc(p.face)}</td><td>${esc(p.part)}</td><td${p.source ? '' : ' class="failed"'}>${esc(p.source ?? 'no source named')}</td></tr>`).join('')}</table>`
        : '<p class="note">The built faces hold no port.</p>');
    }
    for (const f of s.faces ?? []) {
      parts.push(`<h3>The ${esc(f.face)} face</h3>${f.note ? `<p class="note">${esc(f.note)}</p>` : ''}
<div class="pair" data-face="${esc(f.face)}" data-figure="${esc(f.figure)}"><figure><figcaption>The model</figcaption><div class="picture">${f.model}</div></figure>${
  f.source ? `<figure><figcaption>The source, over the same millimetres</figcaption><div class="picture">${f.source}</div></figure>`
    : f.beside?.href ? `<figure><figcaption>The source, not to scale</figcaption><img class="beside" alt="the source figure" src="${esc(f.beside.href)}"></figure>` : ''}</div>`);
    }
    if (s.three) {
      parts.push(`<p class="note" data-three>${s.note ? `${esc(s.note)} ` : ''}This page does not draw the 3D object. Write the proposal out with <code>stage.mjs files --out library</code>, build it with <code>./build.sh --device ${esc(s.three.device)}</code>, and open it in the viewer.</p>`);
    }
    return `<section data-shows="${esc(s.id)}"><h2>${esc(s.says)}</h2>\n${parts.join('\n')}</section>`;
  }).join('\n');
  const checks = content.passed
    ? '<p class="passed">The checks of this stage passed.</p>'
    : `<p class="failed">The checks of this stage still fail after ${esc(content.attempts)} attempts, so it cannot be approved:</p>
<ul>${content.failures.map(f => `<li>${f.rule ? `<b>${esc(f.rule)}</b> ` : ''}${esc(f.message)}</li>`).join('')}</ul>`;
  const again = !content.later?.length ? '' : `<p class="${content.later.every(l => l.passed) ? 'passed' : 'failed'}" data-later>The stages after this one were kept, and their checks were run again: ${
    content.later.map(l => `the ${esc(l.stage)} stage ${l.passed ? 'passes' : 'fails'}`).join(', ')}.${
    content.later.some(l => !l.passed) ? ' Approving this stage sends the failing ones back to review:' : ''}</p>${
    content.later.filter(l => !l.passed).map(l => `<ul>${l.failures.map(f => `<li>${esc(l.stage)}: ${f.rule ? `<b>${esc(f.rule)}</b> ` : ''}${esc(f.message)}</li>`).join('')}</ul>`).join('')}`;
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file: data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Stage review: ${esc(stage.title)}</title>
<style>
:root { --bg: #f6f7f8; --ink: #1b1f23; --soft: #59636e; --line: #d0d7de; --warn: #9a3412; --grid: #0b5cad; }
@media (prefers-color-scheme: dark) { :root { --bg: #15181c; --ink: #e6e9ec; --soft: #9aa4af; --line: #343b43; --warn: #fdba74; } }
body { margin: 0; padding: 16px; background: var(--bg); color: var(--ink); font: 15px/1.5 system-ui, sans-serif; }
main { max-width: 1400px; margin: 0 auto; }
h1 { font-size: 1.4rem; margin: 0 0 4px; } h2 { font-size: 1rem; margin: 28px 0 8px; }
.device, .answer { color: var(--soft); } .note, .failed { color: var(--warn); }
.picture { border: 1px solid var(--line); background: #fff; overflow-x: auto; }
.picture > svg { display: block; width: 100%; min-width: 900px; height: auto; }
.picture > svg.part-picture { min-width: 0; max-width: 720px; max-height: 70vh; margin: 12px auto; }
.source-underlay line { stroke: var(--grid); stroke-width: 0.08; opacity: 0.45; } .source-underlay line.major { stroke-width: 0.16; opacity: 0.8; }
.source-underlay text { font: 2.4px sans-serif; fill: var(--grid); }
.stage-model { opacity: 0.6; }
.face-outline { fill: none; stroke: #c2410c; stroke-width: 0.3; }
h3 { font-size: 0.95rem; margin: 16px 0 6px; }
img.beside { max-width: 100%; border: 1px solid var(--line); }
.pair { display: grid; gap: 12px; } .pair figure { margin: 0; } .pair figcaption { color: var(--soft); margin-bottom: 4px; }
.pair .stage-model { opacity: 1; }
code { font: 13px ui-monospace, monospace; }
table { border-collapse: collapse; } th, td { text-align: left; padding: 3px 14px 3px 0; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-weight: 600; white-space: nowrap; }
</style>
</head>
<body>
<main>
<h1>Stage review: ${esc(stage.title)}</h1>
<p class="device">${device ? `${esc(device.manufacturer)} ${esc(device.model)} (${esc(device.vendor)}/${esc(device.name)})` : 'The device is not named yet.'}</p>
${part ? `<p class="device" data-part="${esc(part)}">A part the library lacks, built for this device: ${esc(part)}. It is shown alone here, and over the source figure once it is placed.</p>` : ''}
${checks}
${again}
${(content.notices ?? []).filter(n => n.id === 'shared-candidate').map(n => `<p class="note" data-notice="${esc(n.id)}">${esc(n.says)}</p>`).join('\n')}
${shows}
<h2>Your answer</h2>
<p class="answer">Answer in the chat: approve this stage, or say what is wrong in plain words, with rough sizes
("the panel is about 2 mm too wide"). Nothing on this page sends an answer, and the work waits until you give one.</p>
</main>
<script>
for (const range of document.querySelectorAll('[data-fade]')) {
  const model = range.closest('section').querySelector('.stage-model');
  const set = v => { range.value = v; model.style.opacity = v / 100; };
  range.addEventListener('input', () => set(range.value));
  range.closest('section').querySelector('[data-flip]').addEventListener('click', () => set(range.value > 50 ? 0 : 100));
}
</script>
</body>
</html>
`;
}

function options(argv) {
  const o = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) o[argv[i].slice(2)] = argv[++i];
    else o._.push(argv[i]);
  }
  return o;
}

const VERBS = ['definition', 'start', 'status', 'call', 'submit', 'verdict', 'reopen', 'files', 'check', 'pins', 'review', 'replay'];

async function main(argv) {
  const [verb, ...rest] = argv;
  const o = options(rest);
  if (!VERBS.includes(verb)) throw new Error(`no command ${JSON.stringify(verb)}: ${VERBS.join(', ')}`);
  const stages = checkoutStages();
  if (verb === 'definition') return stages;
  if (!o.record) throw new Error('give --record <file>, the action record this build is kept in');
  const lint = checkoutLint();
  const outputs = checkoutOutputs();
  const host = checkoutHost({ figure: o.figure });
  let build;
  if (verb === 'start') {
    if (existsSync(o.record)) throw new Error(`${o.record} already holds a build; start a new one in another file`);
    build = createStagedBuild({ stages, lint, outputs, host });
  } else {
    build = await replayRecord(JSON.parse(readFileSync(o.record, 'utf8')), { stages, lint, outputs, host });
  }
  // the device as it stands under `--from`, as a file set
  const handed = () => {
    const named = build.record().device;
    if (!named) throw new Error('the device is not named yet, so there is no file to read: call set_device first');
    const { vendor, name } = named;
    const path = `${vendor}/${name}/device.yaml`;
    const at = join(o.from, 'devices', path);
    if (!existsSync(at)) throw new Error(`there is no device.yaml at ${at}; \`files --out\` writes it there`);
    // The contract and skin of a part built in a side run travel with the
    // device, and may be written or edited there too: each is read where it
    // is, and one the folder does not hold stays as the tools have it.
    const had = new Map(build.files().filter(f => f.box !== 'device').map(f => [f.path, f]));
    const own = build.runs().flatMap(r => r.files).map(p => {
      const there = join(o.from, 'components', p);
      const box = p.endsWith('.svg') ? 'skin' : 'component';
      return existsSync(there) ? { box, path: p, text: readFileSync(there, 'utf8') } : had.get(p) ?? null;
    }).filter(Boolean);
    return [{ box: 'device', path, text: readFileSync(at, 'utf8') }, ...own];
  };
  const save = () => writeFileSync(o.record, `${JSON.stringify(build.record(), null, 1)}\n`);
  // where a file of the proposal lies under a library folder
  const placed = f => `${f.box === 'device' || f.box === 'layout' ? 'devices' : 'components'}/${f.path}`;
  const write = (files, out) => {
    for (const f of files) {
      const to = join(out, placed(f));
      mkdirSync(dirname(to), { recursive: true });
      writeFileSync(to, f.text);
    }
  };
  switch (verb) {
    case 'start': save(); return { stage: build.stage() };
    case 'status': {
      // the rules every connection gives its AI, and the rear's sentence in a rear stage: the page's AI is told the same
      const { rules, rear } = agentRules(stages, build.stage());
      return { stage: build.stage(), review: build.review(), stages: build.stages(), runs: build.runs(), finished: build.finished(),
        rules: [...rules.map(r => r.says), ...(rear ? [rear] : [])] };
    }
    case 'call': {
      const r = await build.call(o._[0], JSON.parse(o._[1] ?? '{}'));
      save();
      return r;
    }
    case 'submit': {
      const r = await build.submit(o.from ? { files: handed() } : undefined);
      save();
      return r;
    }
    case 'review': {
      const review = build.review();
      if (!review) throw new Error('no stage review is open; `submit` opens one when the stage\'s checks pass');
      if (!o.out) throw new Error('give --out <file>, the page to write');
      const sources = build.sources();
      // each built face has a figure of its own: the page links the file the call named
      const hrefs = Object.fromEntries(Object.entries(sources.faces).filter(([, f]) => f.figure?.file).map(([face, f]) => [face, pathToFileURL(f.figure.file).href]));
      const content = await reviewContent({ review, files: build.files(), render: checkoutRender(), sources, hrefs, part: build.part(review.part) });
      mkdirSync(dirname(resolve(o.out)), { recursive: true });
      writeFileSync(o.out, reviewPage(content, { stage: build.stage(), device: build.record().device, part: review.part }));
      return {
        page: o.out, stage: content.stage, ...(review.part ? { part: review.part } : {}), passed: content.passed, failures: content.failures,
        shows: content.shows.map(({ id, figure, note, undrawn }) => ({ id, figure, note, undrawn })),
        next: 'Show the person this page, then stop and wait for their answer in the chat. Give it with `verdict`: approve, or notes that say what is wrong.',
      };
    }
    case 'check': {
      if (!o.from) throw new Error('give --from <folder>, the library folder the device was edited in');
      return build.check({ files: handed() });
    }
    case 'verdict': {
      const r = o._[0] === 'approve' ? build.verdict({ approved: true }) : build.verdict({ notes: o._.slice(1).join(' ') });
      save();
      return r;
    }
    case 'reopen': {
      if (!o._[0]) throw new Error(`give the stage to reopen: ${build.stages().filter(s => s.state === 'approved').map(s => s.id).join(', ') || 'none is approved yet'}`);
      const r = build.reopen(o._[0], o.part ? { part: o.part } : undefined);
      save();
      return r;
    }
    case 'pins': {
      const pins = build.pins();
      if (o.out) {
        mkdirSync(dirname(resolve(o.out)), { recursive: true });
        writeFileSync(o.out, `${JSON.stringify(pins, null, 1)}\n`);
      }
      return pins;
    }
    case 'files': {
      const files = build.files();
      if (o.out) write(files, o.out);
      return { files };
    }
    case 'replay': {
      // The record was replayed above, with no model, no lint and no host. What
      // it builds is compared with the files the proposal came with.
      if (!o.proposal) throw new Error('give --proposal <folder>, the unzipped proposal the record came with');
      const built = new Map(build.files().map(f => [placed(f), f.text]));
      const came = [];
      const walk = dir => {
        if (!existsSync(join(o.proposal, dir))) return;
        for (const e of readdirSync(join(o.proposal, dir), { withFileTypes: true })) {
          if (e.isDirectory()) walk(`${dir}/${e.name}`); else came.push(`${dir}/${e.name}`);
        }
      };
      walk('devices');
      walk('components');
      const differs = [
        ...[...built].filter(([path, text]) => !came.includes(path) || readFileSync(join(o.proposal, path), 'utf8') !== text)
          .map(([path]) => ({ path, why: came.includes(path) ? 'the record builds a different file' : 'the proposal does not hold this file, which the record builds' })),
        ...came.filter(path => !built.has(path)).sort().map(path => ({ path, why: 'the record does not build this file' })),
      ];
      const same = !differs.length;
      if (same && o.out) write(build.files(), o.out);
      return {
        same, differs, files: [...built.keys()], stage: build.stage()?.id ?? null, finished: build.finished(),
        next: same
          ? `The record rebuilds the proposal it came with${o.out ? `, and it is written under ${o.out}` : ''}. Go on with the Submit steps: the lock, the exports, the changelog, the tests, preflight and the sign-off.`
          : 'Do not take these files as they are: they are not what the record builds. Ask the contributor for the zip the page made, or build from the record with `files --out`.',
      };
    }
    default: throw new Error(`no command ${JSON.stringify(verb)}`);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main(process.argv.slice(2)).then(
    out => {
      console.log(JSON.stringify(out, null, 1));
      if (process.argv[2] === 'check' && out.passed !== true) process.exitCode = 1;
      if (process.argv[2] === 'replay' && out.same !== true) process.exitCode = 1;
    },
    e => { console.error(`stage: ${e.message}`); process.exit(2); },
  );
}
