// Drive prompt 2 from @portrayal/kit/proposal as the Add a device page does
// (#1952): a parts list through checkParts, its answer through promptTwo.
// Reads {library: path to {components, vendors, standards}, prompts: the
// build's prompts.json object, cases: [{name, text}]} on stdin (a case
// with text null reads prompt 1's own example) and prints
// {ran: true, results: {name: {answer, prompt} | {error}}} on one line.
import { readFileSync } from 'node:fs';
import { checkParts, promptTwo } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const doc = JSON.parse(readFileSync(input.library, 'utf8'));
const library = { components: doc.components, vendors: doc.vendors, standards: doc.standards };
const results = {};
for (const c of input.cases) {
  try {
    // a case with no text checks the parts list prompt 1 itself shows
    const text = c.text ?? /Example of the shape only[^\n]*\n```\n([\s\S]*?)```/.exec(input.prompts.one)?.[1];
    if (text == null) throw new Error('prompt 1 has no example block');
    const answer = checkParts(text, library);
    results[c.name] = { answer, prompt: promptTwo(answer, input.prompts) };
  } catch (e) {
    results[c.name] = { error: `${e.name}: ${e.message}` };
  }
}
process.stdout.write(JSON.stringify({ ran: true, results }) + '\n');
