// The parts check (#1951, spec #1946; #1985, spec #1984): a parts list sorted
// into four groups against the published library, with no Python. Re-exported
// from @portrayal/kit/proposal.
//
// NOTHING IN THE LIST STOPS A PROPOSAL (ADR 0003). A shared part the library
// lacks, or a port whose standard the registry lacks, is a SHARED CANDIDATE: a
// vendor component built with the proposal and marked for a maintainer, who
// later writes the shared component and swaps it in.
//
//   import { partsCheck } from '@portrayal/kit/proposal';
//   const answer = await partsCheck(text, { distUrl: '/dist/' });
//
// THE PARTS LIST is plain text, one part per line, the format prompt 1 asks an
// assistant for. Header lines name the device; every other line is a port or a
// part, its fields separated by `|`:
//
//   vendor: cisco
//   model: N9K-C93180YC-FX3
//   - port: sfp | count: 48 | rows: 2 | form: ganged | face: front
//   - port: qsfp28 | count: 6 | rows: 1 | face: front
//   - part: cisco/nxa-pac-1100w | count: 2 | face: rear
//   - part: cisco/nxa-fan-30cfm | count: 6 | face: rear
//
// A port line names a STANDARD, a key of the standards registry (`rj45`, `sfp`,
// `qsfp28`), and says `form: ganged` or `form: single` (a bare `ganged` or
// `single` field reads the same). A part line names a component, `ns/name`, or
// `ns/name@major`, or a bare name; `conforms: <standard>` may stand in for or
// add to the name. `reason: <words>` on a line is carried as its `note` and
// changes nothing else. Code fences, `#` comments, blank lines, bullets (`-`, `*`,
// `1.`) and backticks are ignored; any other line is returned in `unread`.
//
// THE PARTS ANSWER (`format: 2`) is plain JSON, so the page can show it and
// prompt 2 (#1952) can carry it. It is returned frozen, every level of it:
//
//   {
//     format: 2,
//     vendor: { name, ns, known } | null,   // the `vendor:` header, resolved
//     model: string | null,
//     lines: [{
//       n, text,                    // line number (1-based) and text as pasted
//       kind: 'port' | 'part',
//       group: 'in-library' | 'new-vendor-component' | 'shared-candidate' | 'unsure',
//       ref: 'ns/name@N' | null,    // the exact reference to write; null until settled.
//                                   // A shared candidate's is in the vendor namespace
//       marks: [],                  // 'shared candidate', then 'new standard needed'
//                                   // when its standard is not in the registry
//       candidateFor: string | null,// the shared part ('common/fan-120mm') or the
//                                   // standard a shared candidate stands in for
//       type: 'other' | null,       // 'other': the port type of a line whose standard
//                                   // is not in the registry, until a maintainer adds it
//       note: string | null,        // the line's own `reason:` field, as written
//       standard: string | null,    // the standard the line names or its part conforms to
//       count, rows, face,          // as the line states them, or null
//       form: 'ganged' | 'single' | null,   // ports: the form stated, or null
//       forms: { single?: Form, ganged?: Form } | null,
//                                   // ports: the form(s) to use, Form = {ref, standard,
//                                   //   pitch, rowPitch} (pitch/rowPitch in mm, or null)
//       choose: 'photo' | 'pick' | null,
//                                   // 'photo': both forms, choose from the photo;
//                                   // 'pick': choose one of `candidates`
//       candidates: ['ns/name@N', ...],     // a short pick list (at most 8)
//       more: number,               // candidates left off the pick list
//       reason: string,             // one line saying why the line landed here
//     }],
//     counts: { 'in-library', 'new-vendor-component', 'shared-candidate', 'unsure' },
//     newVendorComponents: ['ns/name', ...],
//     sharedCandidates: [{ ref, for, newStandard, lines: [n, ...] }],
//                                   // one per candidate: what a maintainer builds and swaps
//     newStandards: [string, ...],  // marked 'new standard needed'
//     unknownVendors: [string, ...],// flagged
//     unread: [{ n, text }],        // lines that are neither a header, a port nor a part
//   }
//
// THE MARKS ARE SET BY RULE, here and nowhere else. No field of a parts list
// sets or clears one (a line's `reason:` is carried as `note` only), and the
// answer is frozen, so a caller cannot take a mark off the answer it holds.
//
// MATCHING is on standard (`conforms:`), namespace and name only; never on a
// description or a photo. A line resolves to `in-library` only when exactly one
// reference fits; several are `unsure` with a pick list, never a guess.

import { besidePage, once, readJson } from './proposal-load.js';

export const GROUPS = ['in-library', 'new-vendor-component', 'shared-candidate', 'unsure'];
export const MARK_SHARED_CANDIDATE = 'shared candidate';
export const MARK_NEW_STANDARD = 'new standard needed';
export const SHARED_NAMESPACES = ['std', 'common', 'generic'];
const SHARED = new Set(SHARED_NAMESPACES);
const PICK = 8;

// ---- the parts list ---------------------------------------------------------

const BULLET = /^\s*(?:[-*+•]|\d+[.)])\s+/;

function cleanLine(raw) {
  return raw.replace(/`/g, '').replace(BULLET, '').trim();
}

function field(s) {
  const m = /^([A-Za-z][A-Za-z -]*?)\s*[:=]\s*(.*)$/.exec(s.trim());
  return m ? [m[1].trim().toLowerCase().replace(/\s+/g, '-'), m[2].trim()] : [null, s.trim()];
}

function int(v) {
  const m = /^\d+/.exec(String(v ?? '').trim());
  return m ? Number(m[0]) : null;
}

/** Read a parts list. Returns {vendor, model, lines: [{n, text, kind, subject,
 *  fields}], unread: [{n, text}]}. Never throws on content. */
export function parsePartsList(text) {
  if (typeof text !== 'string') throw new TypeError('partsCheck: the parts list must be text');
  const out = { vendor: null, model: null, lines: [], unread: [] };
  text.split(/\r?\n/).forEach((raw, i) => {
    const n = i + 1;
    const s = cleanLine(raw);
    if (!s || s.startsWith('#') || s.startsWith('```') || s.startsWith('~~~')) return;
    const parts = s.split('|').map((p) => p.trim()).filter(Boolean);
    const [key, value] = field(parts[0]);
    if (parts.length === 1 && (key === 'vendor' || key === 'manufacturer')) { out.vendor = value || null; return; }
    if (parts.length === 1 && (key === 'model' || key === 'device')) { out.model = value || null; return; }
    if (key !== 'port' && key !== 'part' || !value) { out.unread.push({ n, text: raw.trim() }); return; }
    const fields = {};
    for (const p of parts.slice(1)) {
      const [k, v] = field(p);
      if (k) fields[k] = v;
      else if (/^(ganged|single)$/i.test(v)) fields.form = v;
    }
    out.lines.push({ n, text: raw.trim(), kind: key, subject: value, fields });
  });
  return out;
}

// ---- the library ------------------------------------------------------------

function majorNum(m) {
  return Number(String(m).replace(/^v/, ''));
}

/** Index a library {components, vendors, standards} once for many checks. The
 *  three are the build's components.json `components` list (or any list of its
 *  entries: #1955 splits the file by namespace and concatenates), vendors.json
 *  and standards.json, each as published. */
export function indexLibrary(library) {
  if (!library || !Array.isArray(library.components)) {
    throw new TypeError('partsCheck: library needs components (the entries of components.json)');
  }
  const byRef = new Map();      // 'ns/name' -> [entry], highest major first
  const byConforms = new Map(); // standard -> ['ns/name']
  for (const e of library.components) {
    const key = `${e.ns}/${e.name}`;
    if (!byRef.has(key)) byRef.set(key, []);
    byRef.get(key).push(e);
    if (e.conforms) {
      if (!byConforms.has(e.conforms)) byConforms.set(e.conforms, new Set());
      byConforms.get(e.conforms).add(key);
    }
  }
  for (const list of byRef.values()) list.sort((a, b) => majorNum(b.major) - majorNum(a.major));
  const vendors = library.vendors?.vendors ?? library.vendors ?? {};
  const standards = library.standards?.standards ?? library.standards ?? {};
  return { byRef, byConforms, vendors, standards, namespaces: new Set(library.components.map((e) => e.ns)) };
}

const INDEXED = new WeakMap();
function indexed(library) {
  if (!INDEXED.has(library)) INDEXED.set(library, indexLibrary(library));
  return INDEXED.get(library);
}

/** The ref a `ns/name` resolves to: its highest major still current, else its
 *  highest major. */
function current(lib, key) {
  const list = lib.byRef.get(key);
  if (!list) return null;
  const e = list.find((x) => !x['superseded-by']) || list[0];
  return `${key}@${majorNum(e.major)}`;
}

function splitRef(s) {
  const m = /^([a-z0-9][a-z0-9-]*)\/([a-z0-9][a-z0-9._-]*)(?:@v?(\d+))?$/i.exec(s.trim());
  return m ? { ns: m[1].toLowerCase(), name: m[2].toLowerCase(), major: m[3] ? Number(m[3]) : null } : null;
}

function byCode(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function sortRefs(refs) {
  // shared parts first, then by reference, so a pick list reads the same each time
  return [...new Set(refs)].sort((a, b) =>
    (SHARED.has(b.split('/')[0]) - SHARED.has(a.split('/')[0])) || byCode(a, b));
}

const compact = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
const slug = (s) => s.trim().toLowerCase().replace(/[^a-z0-9.]+/g, '-').replace(/^-+|-+$/g, '');

/** Names near `name`: one starts with the other, the shorter of at least four
 *  characters. Not a fuzzy search: matching stays on standard, namespace and
 *  name, and this only catches a name written short or long. */
function near(a, b) {
  const [x, y] = [compact(a), compact(b)];
  const [s, l] = x.length <= y.length ? [x, y] : [y, x];
  return s.length >= 4 && s !== l && l.startsWith(s);
}

// ---- the check --------------------------------------------------------------

function blank(l) {
  const f = l.fields;
  const form = /^ganged$/i.test(f.form || '') ? 'ganged' : /^single$/i.test(f.form || '') ? 'single' : null;
  return {
    n: l.n, text: l.text, kind: l.kind, group: 'unsure', ref: null,
    marks: [], candidateFor: null, type: null, note: f.reason || null,
    standard: null, count: int(f.count ?? f.qty ?? f.quantity), rows: int(f.rows), face: f.face || null,
    form: l.kind === 'port' ? form : null, forms: null, choose: null, candidates: [], more: 0, reason: '',
  };
}

function inLibrary(r, ref, reason) {
  return Object.assign(r, { group: 'in-library', ref, reason });
}

function pick(r, refs, reason) {
  const all = sortRefs(refs);
  return Object.assign(r, { group: 'unsure', ref: null, choose: 'pick',
    candidates: all.slice(0, PICK), more: Math.max(0, all.length - PICK), reason });
}

/** A shared candidate (ADR 0003): the vendor component `key` (`ns/name`), built
 *  with the proposal in place of `standsFor`, a shared part or a standard the
 *  library lacks. `newStandard` is the standard when the registry lacks it: the
 *  line is then typed `other` and marked for one. With no vendor to name it
 *  under (`key` null) the mark stands and the ref waits for the vendor: line. */
function candidate(r, key, standsFor, reason, newStandard = null) {
  if (newStandard) r.standard = newStandard;
  return Object.assign(r, {
    group: 'shared-candidate', ref: key ? `${key}@1` : null, candidateFor: standsFor,
    marks: newStandard ? [MARK_SHARED_CANDIDATE, MARK_NEW_STANDARD] : [MARK_SHARED_CANDIDATE],
    type: newStandard ? 'other' : null, _standard: newStandard,
    reason: key ? `${reason}: build it with the proposal as ${key}, a shared candidate a maintainer may redraw`
      : `${reason}: a shared candidate, but no vendor names it; give the vendor: line`,
  });
}

function newVendor(r, key, reason) {
  return Object.assign(r, { group: 'new-vendor-component', ref: `${key}@1`, _vendor: key, reason });
}

function isStandard(lib, k) {
  return k in lib.standards || lib.byConforms.has(k);
}

/** The standard keys a written standard can mean: itself; else the one key it
 *  matches with case and punctuation ignored (`RJ-45`, `SFP+`); else the keys
 *  it begins (`qsfp` -> qsfp28, qsfp56), leaving out ganged forms and the
 *  pluggable side (`-module`, `-plug`) a port line does not mean. */
function standardsFor(lib, written, { port = false, ganged = false } = {}) {
  const s = slug(written);
  if (isStandard(lib, s) || ganged && isStandard(lib, `${s}-ganged`)) return [s];
  const keys = [...new Set([...Object.keys(lib.standards), ...lib.byConforms.keys()])];
  const same = keys.filter((k) => compact(k) === compact(s));
  if (same.length === 1) return same;
  const c = compact(s);
  return keys.filter((k) => c.length >= 3 && compact(k).startsWith(c) && compact(k) !== c
    && !(port && /-(ganged|module|plug|cord)$/.test(k))).sort(byCode);
}

/** The refs conforming to a standard, current majors only. */
function conforming(lib, standard) {
  return [...(lib.byConforms.get(standard) || [])].map((k) => current(lib, k));
}

function formOf(lib, standard) {
  const refs = conforming(lib, standard);
  if (refs.length !== 1) return null;
  const s = lib.standards[standard] || {};
  return { ref: refs[0], standard, pitch: s.pitch ?? null, rowPitch: s['row-pitch'] ?? null };
}

function checkPort(lib, l, r, vendorNs) {
  const keys = standardsFor(lib, l.subject, { port: true, ganged: r.form === 'ganged' });
  if (keys.length > 1) {
    const refs = keys.flatMap((k) => conforming(lib, r.form === 'ganged' ? `${k}-ganged` : k));
    return pick(r, refs, `${l.subject} is not a standard key; it could be ${keys.join(', ')}`);
  }
  if (keys.length === 0) {
    const std = slug(l.subject);
    const name = r.form === 'ganged' ? `${std}-ganged` : std;
    return candidate(r, vendorNs && `${vendorNs}/${name}`, std,
      `${std} is not in the standards registry, so its port type is other until a maintainer adds it`, std);
  }
  const std = keys[0];
  r.standard = std;
  if (r.form === null) {
    const single = formOf(lib, std);
    const ganged = formOf(lib, `${std}-ganged`);
    if (single && r.count === 1) {
      r.forms = { single };
      return inLibrary(r, single.ref, `${std} is in the library; one port is single`);
    }
    if (single && ganged) {
      r.forms = { single, ganged };
      r.choose = 'photo';
      return Object.assign(r, { group: 'in-library', reason:
        'the line does not say ganged or single: choose from the photo (ports touching in one block are ganged, metal all round is single)' });
    }
    if (single) {
      r.forms = { single };
      return inLibrary(r, single.ref, `${std} is in the library; the registry has no ganged form of it`);
    }
  }
  const key = r.form === 'ganged' ? `${std}-ganged` : std;
  const f = formOf(lib, key);
  if (f) {
    r.forms = { [r.form || 'single']: f };
    return inLibrary(r, f.ref, `${key} is in the library`);
  }
  const refs = conforming(lib, key);
  if (refs.length > 1) return pick(r, refs, `several parts conform to ${key}`);
  if (isStandard(lib, key)) {
    return candidate(r, vendorNs && `${vendorNs}/${key}`, key, `no part in the library conforms to ${key}`);
  }
  return Object.assign(r, { reason: `the registry has no ganged form of ${std}: ask a maintainer` });
}

function checkPart(lib, l, r, vendorNs) {
  const ref = splitRef(l.subject);
  const conformsTo = l.fields.conforms ? standardsFor(lib, l.fields.conforms) : null;
  if (conformsTo && conformsTo.length === 1) r.standard = conformsTo[0];
  const has = ref && lib.byRef.has(`${ref.ns}/${ref.name}`);
  if (conformsTo && conformsTo.length === 0 && !has) {
    // A PART OF A NEW STANDARD IS A SHARED CANDIDATE, as a port of one is: under
    // the vendor it was named under, else the `vendor:` line's
    const std = slug(l.fields.conforms);
    const ns = ref && !SHARED.has(ref.ns) ? ref.ns : vendorNs;
    if (ns && ns !== vendorNs) r._vendorNs = ns;
    return candidate(r, ns && `${ns}/${ref ? ref.name : slug(l.subject)}`, std,
      `the part conforms to ${std}, which is not in the standards registry`, std);
  }
  if (ref) {
    const key = `${ref.ns}/${ref.name}`;
    if (has) {
      const at = ref.major && lib.byRef.get(key).some((e) => majorNum(e.major) === ref.major)
        ? `${key}@${ref.major}` : null;
      if (ref.major && !at) return pick(r, [current(lib, key)], `${key} has no major ${ref.major}`);
      return inLibrary(r, at || current(lib, key), `${key} is in the library`);
    }
    const close = [...lib.byRef.keys()].filter((k) => k.startsWith(`${ref.ns}/`) && near(k.split('/')[1], ref.name));
    if (close.length) return pick(r, close.map((k) => current(lib, k)),
      `${key} is not in the library, but ${close.length === 1 ? 'a part' : 'parts'} with a near name ${close.length === 1 ? 'is' : 'are'}: use one if it is this part`);
    if (SHARED.has(ref.ns)) {
      return candidate(r, vendorNs && `${vendorNs}/${ref.name}`, key, `${key} is not in the library`);
    }
    r._vendorNs = ref.ns;
    return newVendor(r, key, `${key} is not in the library: write it with the proposal`);
  }
  if (conformsTo && conformsTo.length === 1) {
    const refs = conforming(lib, conformsTo[0]);
    if (refs.length === 1) return inLibrary(r, refs[0], `${refs[0]} conforms to ${conformsTo[0]}`);
    if (refs.length > 1) return pick(r, refs, `several parts conform to ${conformsTo[0]}`);
  }
  const name = slug(l.subject);
  const named = [...lib.byRef.keys()].filter((k) => k.split('/')[1] === name);
  if (named.length === 1) return inLibrary(r, current(lib, named[0]), `${named[0]} is in the library`);
  if (named.length > 1) return pick(r, named.map((k) => current(lib, k)), `${name} is in several namespaces`);
  const close = [...lib.byRef.keys()].filter((k) => (SHARED.has(k.split('/')[0]) || k.split('/')[0] === vendorNs)
    && near(k.split('/')[1], name));
  if (close.length) return pick(r, close.map((k) => current(lib, k)), `${name} is near parts already in the library: use one if it is this part`);
  if (vendorNs) return newVendor(r, `${vendorNs}/${name}`, `${name} is not in the library: write it with the proposal as the vendor's part`);
  return Object.assign(r, { reason: 'no vendor: name the part as ns/name, or give the vendor: line' });
}

/** The namespace a `vendor:` header names: a vendors-registry key, or the
 *  vendor whose display name or aka it is, else the name as a namespace. */
function vendorNamespace(lib, written) {
  const s = slug(written);
  if (s in lib.vendors) return s;
  const c = compact(written);
  for (const [ns, v] of Object.entries(lib.vendors)) {
    if ([v?.display, ...(v?.aka || [])].some((n) => n && compact(n) === c)) return ns;
  }
  return s;
}

/** Sort a parsed list against an indexed library. Synchronous. */
export function checkParts(partsList, library) {
  const lib = indexed(library);
  const list = typeof partsList === 'string' ? parsePartsList(partsList) : partsList;
  const answer = {
    format: 2, vendor: null, model: list.model, lines: [],
    counts: Object.fromEntries(GROUPS.map((g) => [g, 0])),
    newVendorComponents: [], sharedCandidates: [], newStandards: [], unknownVendors: [],
    unread: list.unread.map((u) => ({ ...u })),
  };
  const add = (list, v) => { if (v && !list.includes(v)) list.push(v); };
  if (list.vendor) {
    const ns = vendorNamespace(lib, list.vendor);
    answer.vendor = { name: list.vendor, ns, known: ns in lib.vendors };
    if (!answer.vendor.known) add(answer.unknownVendors, ns);
  }
  for (const l of list.lines) {
    const r = blank(l);
    (l.kind === 'port' ? checkPort : checkPart)(lib, l, r, answer.vendor?.ns);
    if (r._vendorNs && !(r._vendorNs in lib.vendors)) add(answer.unknownVendors, r._vendorNs);
    add(answer.newVendorComponents, r._vendor);
    add(answer.newStandards, r._standard);
    if (r.group === 'shared-candidate') {
      const c = { ref: r.ref, for: r.candidateFor, newStandard: Boolean(r._standard), lines: [r.n] };
      const same = answer.sharedCandidates.find((x) => x.ref === c.ref && x.for === c.for);
      if (same) same.lines.push(r.n);
      else answer.sharedCandidates.push(c);
    }
    for (const k of ['_vendor', '_vendorNs', '_standard']) delete r[k];
    answer.lines.push(r);
    answer.counts[r.group] += 1;
  }
  return frozen(answer);
}

/** Freeze every level of the answer: its marks are the check's, not the caller's. */
function frozen(v) {
  if (v && typeof v === 'object' && !Object.isFrozen(v)) {
    Object.values(v).forEach(frozen);
    Object.freeze(v);
  }
  return v;
}

// ---- loading ----------------------------------------------------------------

/** Fetch the published library the parts check reads: components.json,
 *  vendors.json and standards.json from a build's dist folder. Cached per URL.
 *  `distUrl` defaults to `../dist/` beside the page. */
export function loadPartsLibrary({ distUrl } = {}) {
  const base = distUrl || besidePage('../dist/');
  if (!base) throw new TypeError('partsCheck: give distUrl (the build\'s dist folder) or library');
  return once(`parts ${base}`, () => Promise.all(['components.json', 'vendors.json', 'standards.json']
    .map((f) => readJson(new URL(f, base).href, 'partsCheck')))
    .then(([c, vendors, standards]) => ({ components: c.components, vendors, standards })));
}

/** The parts check. `partsList` is the pasted text (or parsePartsList's
 *  result); options give the library, preloaded ({library}) or fetched from a
 *  dist folder ({distUrl}). Resolves to the parts answer. */
export async function partsCheck(partsList, options = {}) {
  const library = options.library || await loadPartsLibrary(options);
  return checkParts(partsList, library);
}
