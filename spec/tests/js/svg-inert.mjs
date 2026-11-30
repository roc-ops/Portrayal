// Runs kit/svg-inert.js over JSON-tree SVG (fake-dom.mjs) and prints what
// came back, one line of JSON, for spec/tests/test_kit_svg_inert.py.
// stdin: { cases: {name: tree} }  ->  { ran: true, results: {name: {svg, removed}} }
import { readFileSync } from 'node:fs';
import { install, toSpec, DOC } from './fake-dom.mjs';
import { inertSvg, scrubSvg } from '../../../kit/svg-inert.js';

install();
const { cases } = JSON.parse(readFileSync(0, 'utf8'));
const results = {};
for (const [name, tree] of Object.entries(cases)) {
  const once = new DOMParser().parseFromString(JSON.stringify(tree)).documentElement;
  const removed = scrubSvg(once);
  const svg = inertSvg(JSON.stringify(tree), DOC);
  results[name] = { removed, svg: svg && toSpec(svg) };
}
process.stdout.write(`${JSON.stringify({ ran: true, results })}\n`, () => process.exit(0));
