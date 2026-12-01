// Calls `renderProposal` from `@portrayal/kit/proposal` exactly as a page does,
// once per case, and prints what it returned as one line of JSON for
// spec/tests/test_proposal_render_js.py to read.
//
// stdin: { options: {...}, cases: { <name>: { files: [...], options?: {...} } } }
// Each case's options are laid over the shared ones. The cases run in order,
// in one process, so the later ones reuse a Python that is already up.
import { describeError } from './describe-error.mjs';
import { readFileSync } from 'node:fs';
import { renderProposal } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const results = {};
const timings = {};
for (const [name, c] of Object.entries(input.cases)) {
  const t0 = performance.now();
  try {
    results[name] = await renderProposal(c.files, { ...input.options, ...(c.options || {}) });
  } catch (e) {
    results[name] = { error: describeError(e) };
  }
  timings[name] = (performance.now() - t0) / 1000;
}
// `ran` is what the test reads first: a script that never reached here prints
// nothing, and a test that only looked for faces would see none and pass.
// Exit only once the write has drained: the result is large, and exit() on a
// pipe cuts it short.
process.stdout.write(`${JSON.stringify({ ran: true, results, timings })}\n`, () => process.exit(0));
