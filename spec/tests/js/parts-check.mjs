// Drive `partsCheck` from @portrayal/kit/proposal as the Add a device page does
// (#1951). Reads {library, cases: [{name, text}]} on stdin, where library is a
// path to a JSON file holding {components, vendors, standards} or a dist folder
// (`{dist: '/path/to/library/dist'}`), and prints
// {ran: true, results: {name: answer | {error}}} on one line. With
// `tamper: true` it first tries to take the marks off each answer, in strict
// mode (a module), and adds {tampered: {name: {tried, refused}}}: the writes it
// tried and the ones the answer refused.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { partsCheck, loadPartsLibrary, MARK_SHARED_CANDIDATE, MARK_NEW_STANDARD } from '../../../kit/proposal.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
let library;
if (input.library.dist) {
  library = await loadPartsLibrary({ distUrl: pathToFileURL(input.library.dist + '/').href });
} else {
  const doc = JSON.parse(readFileSync(input.library.file, 'utf8'));
  library = { components: doc.components, vendors: doc.vendors, standards: doc.standards };
}
// Every way a caller might clear a mark on the answer it was handed.
const TAMPER = {
  'empty a line\'s marks': (a) => { a.lines[0].marks.length = 0; },
  'replace a line\'s marks': (a) => { a.lines[0].marks = []; },
  'pop a mark': (a) => { a.lines[1].marks.pop(); },
  'regroup a line': (a) => { a.lines[0].group = 'in-library'; },
  'retype a port': (a) => { a.lines[1].type = null; },
  'drop a line': (a) => { a.lines.shift(); },
  'empty the candidates': (a) => { a.sharedCandidates.length = 0; },
  'unmark a candidate\'s standard': (a) => { a.sharedCandidates[1].newStandard = false; },
  'replace the candidates': (a) => { a.sharedCandidates = []; },
  'empty the new standards': (a) => { a.newStandards.pop(); },
  'delete the candidates': (a) => { delete a.sharedCandidates; },
};
const results = {};
const tampered = {};
for (const c of input.cases) {
  try {
    results[c.name] = await partsCheck(c.text, { library });
    if (input.tamper) {
      const refused = [];
      for (const [name, write] of Object.entries(TAMPER)) {
        try { write(results[c.name]); } catch (e) { if (e instanceof TypeError) refused.push(name); }
      }
      tampered[c.name] = { tried: Object.keys(TAMPER), refused };
    }
  } catch (e) {
    results[c.name] = { error: `${e.name}: ${e.message}` };
  }
}
const marks = [MARK_SHARED_CANDIDATE, MARK_NEW_STANDARD];
process.stdout.write(JSON.stringify({ ran: true, marks, results, ...(input.tamper ? { tampered } : {}) }) + '\n');
