// renderProposal's output read the way the kit's 3D viewer reads a dist
// (#1949): through `proposalDist`, with dist.js's own `faceFile` and
// `readIndex`, the calls viewer3d.js makes before it builds a scene. Prints one
// line of JSON for spec/tests/test_proposal_render_js.py.
//
// stdin: { files, options, library: { components: [...] } }
// The library is a stand-in build of one index, served as data: URLs, so the
// test needs no server: what it checks is which build each path is read from.
import { readFileSync } from 'node:fs';
import { renderProposal, proposalDist } from '../../../kit/proposal.js';
import { faceFile, readIndex } from '../../../kit/dist.js';

globalThis.location ??= { href: 'http://localhost/' };   // jdist resolves against the page
const input = JSON.parse(readFileSync(0, 'utf8'));
const libraryIndex = `data:application/json,${encodeURIComponent(JSON.stringify(input.library))}`;
const library = path => (path === 'components.json' ? libraryIndex : `https://library.test/dist/${path}`);

const r = await renderProposal(input.files, input.options);
const distAt = proposalDist(r, library);
const read = async url => (await fetch(url)).text();
const index = JSON.parse(await read(distAt(`${r.device}.configs.json`)));
const faces = {};
for (const view of Object.keys(r.faces)) {
  const url = distAt(faceFile(index, r.config, view));
  faces[view] = { fromProposal: url.startsWith('data:'), text: url.startsWith('data:') ? await read(url) : null };
}
const components = (await readIndex(distAt, 'components.json')).components
  .map(c => `${c.ns}/${c.name}@${String(c.major).replace(/^v/, '')}`);
const out = {
  ran: true,
  device: r.device,
  config: r.config,
  indexDevice: index.device,
  faces,
  components,
  librarySkin: distAt('components/common--led-dot--v1--default.svg'),
  proposalSkins: Object.keys(r.dist).filter(p => p.startsWith('components/')),
};
process.stdout.write(`${JSON.stringify(out)}\n`, () => process.exit(0));
