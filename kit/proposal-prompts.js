// The two prompts of Add a device (#1952, spec #1946). Re-exported from
// @portrayal/kit/proposal.
//
//   import { loadPrompts, promptTwo } from '@portrayal/kit/proposal';
//   const prompts = await loadPrompts({ bundleUrl: '/dist/proposal/' });
//   prompts.one                         // prompt 1, the text to copy
//   const text = promptTwo(answer, prompts);   // prompt 2, from a parts answer
//
// PROMPT 1 is written by the build (spec/tools/portrayal/proposal_prompts.py)
// from the library and the modelling guide: `proposal/prompt-1.txt`, and the
// same text as `one` in `proposal/prompts.json`. It asks the assistant for a
// parts list in the format `partsCheck` reads.
//
// PROMPT 2 is assembled here from the parts answer (`partsCheck`, format 2) and
// the rules in `prompts.json` (`two`), which the build also takes from the
// modelling guide. It carries every reference of the answer and no other: each
// line's ref, both forms of a port line that did not say ganged or single, a
// pick list, and each new vendor component and shared candidate at major 1. A
// shared candidate (ADR 0003) is written as a vendor component, with the shared
// part or standard it stands in for named beside it; nothing is left out
// because the library lacks it. Then the device-writing rules, the port-block
// rule (a run of `blockMin` or more identical ports goes in a layout.yaml), the
// six-face rule and the reply rule: each file its own code block, after a
// heading line `### <box> box: <path>`, box one of lintProposal's boxes
// (device, layout, component, skin) and path where lintProposal reads it.
//
// promptTwo is synchronous and plain JavaScript. It throws TypeError on an
// answer that is not format 2 or prompts with no `two`.

import { asFolder, besidePage, once, readJson } from './proposal-load.js';

const CLOSING = 'Reply with the files only, each in its own code block under its heading line.';

/** The model or a part name as a library folder name. */
export function slugOf(s) {
  return String(s ?? '').trim().toLowerCase().replace(/[^a-z0-9.]+/g, '-').replace(/^-+|-+$/g, '');
}

function fill(template, values) {
  return template.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? `<${k}>`);
}

function plural(n, word) {
  return n === 1 ? word : `${word}s`;
}

// UNDER 8,000 CHARACTERS (#1946), however long the parts list (#1975 review):
// lines that say the same thing are one PARTS entry ("lines 4, 9 (...)"), a
// shared candidate's line does not repeat what the note above PARTS says, and
// past `HEADINGS_MAX` components to write their box headings are given once as
// a pattern.
export const PROMPT_MAX = 8000;
const HEADINGS_MAX = 4;

function what(l) {
  const bits = [];
  const n = l.count ?? null;
  if (l.kind === 'port') {
    bits.push(`${n ?? 'some'} ${l.standard || 'unknown'} ${plural(n ?? 2, 'port')}`);
    if (l.rows) bits.push(`${l.rows} ${plural(l.rows, 'row')}`);
    if (l.form) bits.push(l.form);
  } else {
    bits.push(`${n ?? 'some'} ${plural(n ?? 2, 'part')}${l.standard ? ` conforming to ${l.standard}` : ''}`);
  }
  if (l.face) bits.push(l.face);
  return `(${bits.join(', ')})`;
}

function mm(v) {
  return v == null ? null : `${v} mm`;
}

function pitchOf(f) {
  const bits = [mm(f.pitch) && `pitch ${mm(f.pitch)}`, mm(f.rowPitch) && `row pitch ${mm(f.rowPitch)}`].filter(Boolean);
  return bits.length ? ` (registry ${bits.join(', ')})` : '';
}

/** What PARTS says about a line, less its line number. */
function partLine(l) {
  const head = `${what(l)}: `;
  if (l.group === 'shared-candidate') {
    if (!l.ref) return `${head}unsure: ${l.reason}. Leave it out and list it under \`gaps:\`.`;
    const other = l.type === 'other'
      ? ` Its standard is not in the registry (new standard needed): write no \`conforms:\`, and its port type is \`other\`.` : '';
    return `${head}shared candidate ${l.ref}, in place of ${l.candidateFor}; write its contract.${other}`;
  }
  if (l.group === 'new-vendor-component') {
    return `${head}new vendor component ${l.ref}; write its contract.`;
  }
  if (l.choose === 'photo' && l.forms) {
    const { single, ganged } = l.forms;
    return `${head}ganged or single was not stated; decide from the photo. `
      + `Single (metal all round each port): ${single.ref}${pitchOf(single)}. `
      + `Ganged (touching in one block): ${ganged.ref}${pitchOf(ganged)}.`;
  }
  if (l.choose === 'pick') {
    const more = l.more ? ` The library has ${l.more} more; if none of these is the part, leave it out and list it under \`gaps:\`.` : '';
    return `${head}choose the one the photo shows: ${l.candidates.join(', ')}. (${l.reason}.)${more}`;
  }
  if (l.ref) {
    const f = l.forms && Object.values(l.forms).find((x) => x && x.ref === l.ref);
    return `${head}use ${l.ref}${f ? pitchOf(f) : ''}.`;
  }
  return `${head}unsure: ${l.reason}. Leave it out and list it under \`gaps:\`; a maintainer will settle it.`;
}

function checkAnswer(answer) {
  if (!answer || answer.format !== 2 || !Array.isArray(answer.lines)) {
    throw new TypeError('promptTwo: answer must be a parts answer (format 2) from partsCheck');
  }
}

/**
 * Prompt 2 for a parts answer. `prompts` is the build's prompts.json (or just
 * its `two`). Returns the text to copy into the assistant.
 */
export function promptTwo(answer, prompts) {
  checkAnswer(answer);
  const two = prompts?.two ?? prompts;
  if (!two || !Array.isArray(two.rules) || !two.boxPaths) {
    throw new TypeError('promptTwo: prompts must be the build\'s prompts.json (it needs two.rules and two.boxPaths)');
  }
  const ns = answer.vendor?.ns || null;
  const model = slugOf(answer.model) || null;
  const device = [answer.vendor?.name, answer.model].filter(Boolean).join(' ') || 'the device';
  const blockMin = two.blockMin ?? 8;
  const runs = answer.lines.filter((l) => l.kind === 'port' && (l.count ?? 0) >= blockMin);
  const deviceBox = runs.length ? 'layout' : 'device';
  const candidates = (answer.sharedCandidates || []).filter((c) => c.ref);

  const out = [];
  out.push(`Now write the files for ${device}. A web page checked your parts list against the Portrayal library; `
    + 'the references to use are below. What you write is a proposal: ' + two.proposal);
  if (answer.unknownVendors?.length) {
    out.push(`The vendor (${answer.unknownVendors.join(', ')}) is not in the library yet. Write the files anyway; a maintainer adds the vendor.`);
  }
  if (candidates.length) {
    out.push('The library lacks some shared parts this device needs (marked shared candidate). '
      + 'Write each as a component in the vendor namespace, at the reference given, never in std, common or generic. '
      + 'A maintainer may redraw it as a shared component after the proposal is submitted.');
  }
  // one entry per distinct statement, at its first line, naming every line
  const said = new Map();
  for (const l of answer.lines) {
    const t = partLine(l);
    if (!said.has(t)) said.set(t, []);
    said.get(t).push(l.n);
  }
  const entries = [...said].map(([t, ns]) => ({ ns, text: `- ${ns.length > 1 ? 'lines' : 'line'} ${ns.join(', ')} ${t}` }));
  const at = out.length + 2;     // where PARTS entries start, after '' and the heading
  out.push('', 'PARTS', ...entries.map((e) => e.text));
  const vendorParts = [...new Set([...(answer.newVendorComponents || []),
    ...candidates.map((c) => c.ref.split('@')[0])])];
  if (vendorParts.length) {
    out.push('', 'NEW VENDOR COMPONENTS',
      `Write each new vendor component ${candidates.length ? 'and shared candidate ' : ''}above as a contract (format, kind, name, version, class, size, provenance), version 1.0.0, in its own component box. `
      + 'A skin (an SVG in millimetres, viewBox the contract\'s size) is optional; without one the page draws its outline.');
  }

  out.push('', 'FILES TO WRITE');
  if (runs.length) {
    out.push(`${runs.map((l) => `Line ${l.n}`).join(', ')} ${runs.length === 1 ? 'is a run' : 'are runs'} of ${blockMin} or more identical ports: `
      + 'write a layout box with port blocks, not a device box.');
  }
  out.push(`### ${deviceBox} box: ${fill(two.boxPaths[deviceBox], { ns, model })}`);
  if (vendorParts.length > HEADINGS_MAX) {
    out.push(`For each new vendor component <ns>/<name>@1:`,
      `### component box: ${fill(two.boxPaths.component, {})}`,
      `### skin box: ${fill(two.boxPaths.skin, {})} (optional)`);
  } else {
    for (const k of vendorParts) {
      const [cns, name] = k.split('/');
      out.push(`### component box: ${fill(two.boxPaths.component, { ns: cns, name })}`);
      out.push(`### skin box: ${fill(two.boxPaths.skin, { ns: cns, name })} (optional)`);
    }
  }

  let example = -1;
  for (const r of two.rules) {
    out.push('', r.title, r.text);
    if (r.id !== 'port-block') continue;
    if (runs.length && r.example) example = out.push(r.example) - 1;
    if (!runs.length) out.push(`No line above is a run of ${blockMin}, so a device box is expected; if you find such a run, write a layout box instead.`);
  }
  out.push('', CLOSING);
  return capped(out, entries, at, example);
}

const joined = (lines) => lines.join('\n') + '\n';

/** The prompt under PROMPT_MAX: as it is; else without the port-block
 *  example; else with PARTS cut from the end, the cut lines named and the
 *  assistant told why (a list this long is rare). */
function capped(out, entries, at, example) {
  if (joined(out).length < PROMPT_MAX) return joined(out);
  if (example >= 0) out[example] = 'Write each block as the rule above says (an example is left out to keep this prompt short).';
  if (joined(out).length < PROMPT_MAX) return joined(out);
  for (let keep = entries.length - 1; keep >= 0; keep -= 1) {
    const cut = entries.slice(keep).flatMap((e) => e.ns);
    const note = `- lines ${cut.join(', ')}: not listed, to keep this prompt under ${PROMPT_MAX} characters. `
      + 'Leave them out and list them under `gaps:`; add them in a second round once these files are clean.';
    const lines = [...out.slice(0, at + keep), note, ...out.slice(at + entries.length)];
    if (joined(lines).length < PROMPT_MAX) return joined(lines);
  }
  return joined(out);
}

// ---- loading ----------------------------------------------------------------

/** The build's prompts.json from its `proposal/` folder; cached per URL.
 *  `bundleUrl` defaults to `../dist/proposal/` beside the page, as
 *  lintProposal's does. Resolves to {format, library, one, two}. */
export function loadPrompts({ bundleUrl } = {}) {
  const base = bundleUrl || besidePage('../dist/proposal/');
  if (!base) throw new TypeError('loadPrompts: give bundleUrl (the build\'s dist/proposal/ folder)');
  const url = new URL('prompts.json', asFolder(base)).href;
  return once(`prompts ${url}`, () => readJson(url, 'loadPrompts'));
}
