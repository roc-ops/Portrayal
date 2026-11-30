// Drive `partsCheck` from @portrayal/kit/proposal as the Add a device page does
// (#1951). Reads {library, cases: [{name, text}]} on stdin, where library is a
// path to a JSON file holding {components, vendors, standards} or a dist folder
// (`{dist: '/path/to/library/dist'}`), and prints
// {ran: true, results: {name: answer | {error}}} on one line.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { partsCheck, loadPartsLibrary } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
let library;
if (input.library.dist) {
  library = await loadPartsLibrary({ distUrl: pathToFileURL(input.library.dist + '/').href });
} else {
  const doc = JSON.parse(readFileSync(input.library.file, 'utf8'));
  library = { components: doc.components, vendors: doc.vendors, standards: doc.standards };
}
const results = {};
for (const c of input.cases) {
  try {
    results[c.name] = await partsCheck(c.text, { library });
  } catch (e) {
    results[c.name] = { error: `${e.name}: ${e.message}` };
  }
}
process.stdout.write(JSON.stringify({ ran: true, results }) + '\n');
