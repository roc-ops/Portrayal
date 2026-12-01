// Calls `componentBoxes` from `@portrayal/kit/proposal` as the Add a device
// page does (#1953) and prints what it returned as one line of JSON for
// spec/tests/test_proposal_components_js.py to read.
//
// stdin: { answer?, files?, library? }
import { readFileSync } from 'node:fs';
import { componentBoxes } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const result = componentBoxes(input);
// `ran` is what the test reads first: a script that never reached here prints
// nothing, and a test that only looked for an empty list would pass.
process.stdout.write(`${JSON.stringify({ ran: true, result })}\n`, () => process.exit(0));
