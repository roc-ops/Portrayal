// Calls `lintProposal` from `@portrayal/kit/proposal` exactly as a page does,
// once per case, and prints what it returned as one line of JSON for
// spec/tests/test_proposal_lint_js.py to read.
//
// stdin: { options: {...}, cases: { <name>: [ {box, path, text}, ... ] } }
// The options are passed to every call; the cases run in order, in one
// process, so the later ones are re-checks against a Python that is already up.
import { describeError } from './describe-error.mjs';
import { readFileSync } from 'node:fs';
import { lintProposal } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const results = {};
const timings = {};
for (const [name, files] of Object.entries(input.cases)) {
  const t0 = performance.now();
  try {
    results[name] = await lintProposal(files, input.options);
  } catch (e) {
    results[name] = { error: describeError(e) };
  }
  timings[name] = (performance.now() - t0) / 1000;
}
// `ran` is what the test reads first: a script that never reached here prints
// nothing, and a test that only looked for problems would see none and pass.
console.log(JSON.stringify({ ran: true, results, timings }));
process.exit(0);
