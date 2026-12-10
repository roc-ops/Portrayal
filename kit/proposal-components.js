// Which new vendor components a proposal needs a box pair for (#1953, spec
// #1946). Re-exported by `@portrayal/kit/proposal`. Plain JS, no Python.
//
//   const pairs = componentBoxes({ answer, files, library });
//   pairs  [{ ref: 'acme/psu-9@1', from: ['parts', 'device'],
//             contract: { box: 'component', path: 'acme/psu-9/v1/contract.yaml' },
//             skin:     { box: 'skin',      path: 'acme/psu-9/v1/skins/default.svg' } }]
//
// A ref is listed when the parts answer marks it `new-vendor-component` or
// `shared-candidate` (`from: 'parts'`), or when a device or layout box names it and it is
// neither in a shared namespace nor in `library.components` (`from:
// 'device'`). One entry per ref, sorted by ref. A ref in a shared namespace is
// never listed: a shared component cannot come with a proposal. The parts
// check answers a missing one with a shared candidate (ADR 0003), a vendor
// component, and that is what gets the boxes. Without `library`, a device's
// refs are not read (nothing says which are new).
import { SHARED_NAMESPACES } from './proposal-parts.js';

const REF = /\b([a-z0-9]+(?:-[a-z0-9]+)*)\/([a-z0-9]+(?:-[a-z0-9]+)*)@(\d+)\b/g;

const key = c => `${c.ns}/${c.name}@${String(c.major).replace(/^v/, '')}`;

/** The component refs a device or layout text names, outside its comments. */
function namedRefs(text) {
  const out = [];
  for (const line of String(text).split('\n')) {
    const code = line.replace(/(^|\s)#.*$/, '');
    for (const m of code.matchAll(REF)) out.push(m[0]);
  }
  return out;
}

export function componentBoxes({ answer = null, files = [], library = null } = {}) {
  const found = new Map();
  const add = (ref, from) => {
    const m = /^([a-z0-9-]+)\/([a-z0-9-]+)@(\d+)$/.exec(ref || '');
    if (!m || SHARED_NAMESPACES.includes(m[1])) return;
    if (!found.has(ref)) found.set(ref, { m, from: [] });
    const e = found.get(ref);
    if (!e.from.includes(from)) e.from.push(from);
  };
  for (const line of answer?.lines || []) {
    if (line.group === 'new-vendor-component' || line.group === 'shared-candidate') add(line.ref, 'parts');
  }
  if (library?.components) {
    const have = new Set(library.components.map(key));
    for (const f of files || []) {
      if (f?.box !== 'device' && f?.box !== 'layout') continue;
      for (const ref of namedRefs(f.text || '')) if (!have.has(ref)) add(ref, 'device');
    }
  }
  return [...found.keys()].sort().map(ref => {
    const { m, from } = found.get(ref);
    const folder = `${m[1]}/${m[2]}/v${m[3]}`;
    return {
      ref,
      from,
      contract: { box: 'component', path: `${folder}/contract.yaml` },
      skin: { box: 'skin', path: `${folder}/skins/default.svg` },
    };
  });
}
