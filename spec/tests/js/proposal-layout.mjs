// Calls `expandLayout` and `lintProposal` from `@portrayal/kit/proposal`
// exactly as a page does, once per case, and prints what they returned as one
// line of JSON for spec/tests/test_proposal_layout_js.py to read.
//
// stdin: { options: {...}, cases: { <name>: { call: 'expandLayout' | 'lintProposal', files: [...] } } }
// The cases run in order in one process, so later ones reuse a Python that is
// already up.
import { describeError } from './describe-error.mjs';
import { readFileSync } from 'node:fs';
import * as kit from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const results = {};
for (const [name, { call, files }] of Object.entries(input.cases)) {
  try {
    if (typeof kit[call] !== 'function') throw new Error(`the kit exports no ${call}`);
    results[name] = await kit[call](files, input.options);
  } catch (e) {
    results[name] = { error: describeError(e) };
  }
}
// `ran` is read first: a script that never got here prints nothing, and a test
// that only looked for problems would see none and pass.
console.log(JSON.stringify({ ran: true, results }));
process.exit(0);
