// Drives `createStagedBuild` and `replayRecord` from `@portrayal/kit/proposal`
// with a scripted list of steps, as an agent and a person would, and prints
// what each step returned as one line of JSON for
// spec/tests/test_proposal_stages.py to read. No model is involved.
//
// stdin: { stages, cases: { <name>: { steps: [step, ...], host?, lint?, outputs? } } }
// `stages` is the stages document, or {bundleUrl} to read it as a page does,
// with `loadStages`.
// A step is one of:
//   {do: 'stage'} {do: 'tools'} {do: 'review'} {do: 'files'} {do: 'record'}
//   {do: 'sources'}            the device, the facts, the gaps and the figure
//   {do: 'call', tool, args}   {do: 'submit'}   {do: 'verdict', approved, notes}
//   {do: 'submit', files}      the stage submitted with files edited by hand
//   {do: 'reopen', stage}      the person reopens an approved stage
//   {do: 'stages'}             every stage with its state, in order
//   {do: 'pointable'}          what on the face a person can point at
//   {do: 'candidates'}         the shared candidates of the parts answer
//   {do: 'ports'}              every port by name, with the source it is cited from
//   {do: 'finished'}           how the proposal is finished, and whether it is clean
//   {do: 'lint'}               everything the library's own lint says of the proposal's files, whatever the open stage checks
//   {do: 'shown'}              what the open stage review shows (reviewContent), drawing no device
//   {do: 'runs'}               the side runs: each part the library lacks, with its stages
//   {do: 'reopen', stage, part}   the person reopens an approved stage of a built part
//   {do: 'check', files}       whether an approved stage's output changed, in
//                              the build's files or in the ones given
//   {do: 'replay'}             the record so far, replayed with no lint at all:
//                              {files, record, stage} of the build it gives
//   {do: 'replay', record}     the same for a record the test wrote
// The checks run the library's own lint from this checkout, through the
// checkout command's adapter, unless the case scripts lint's answers:
// `lint: [[problem, ...], ...]` is what each successive check is told, and one
// check more than the script holds throws.
// `host` on a case scripts what the page or the checkout would answer:
// {known: <the library's entry or null>, figure: {width, height, dpi},
//  list: [...], text: {...}, look: {...}}. A part left out is a host that
// cannot do it. Every question asked is kept, and {do: 'asked'} returns them.
// `outputs: true` on a case gives the build the checkout's reader of a stage's
// output (Python, `proposal_stages.py --outputs`), which is what an approval
// pins; without it a build pins nothing, as on a page that only calls tools.
import { describeError } from './describe-error.mjs';
import { readFileSync } from 'node:fs';
import * as kit from '../../../kit/proposal.js';
import { checkoutLint, checkoutOutputs } from '../../tools/stage.mjs';

const input = JSON.parse(readFileSync(0, 'utf8'));
const real = checkoutLint();
const results = {};
if (input.stages.bundleUrl) input.stages = await kit.loadStages({ bundleUrl: input.stages.bundleUrl });

async function step(build, s) {
  switch (s.do) {
    case 'stage': return build.stage();
    case 'tools': return build.tools();
    case 'review': return build.review();
    case 'files': return build.files();
    case 'record': return build.record();
    case 'sources': return build.sources();
    case 'call': return build.call(s.tool, s.args);
    case 'submit': return build.submit(s.files ? { files: s.files } : undefined);
    case 'verdict': return build.verdict({ approved: s.approved, notes: s.notes });
    case 'check': return build.check(s.files ? { files: s.files } : undefined);
    case 'reopen': return build.reopen(s.stage, s.part ? { part: s.part } : undefined);
    case 'runs': return build.runs();
    case 'shown': return kit.reviewContent({ review: build.review(), files: build.files(), part: build.part(build.review()?.part),
      render: async () => { throw new Error('this review draws no device'); } });
    case 'stages': return build.stages();
    case 'pointable': return build.pointable();
    case 'candidates': return build.candidates();
    case 'ports': return build.ports();
    case 'finished': return build.finished();
    case 'lint': return real(build.files());
    case 'replay': {
      // no host and no lint: a replay asks nobody anything
      const again = await kit.replayRecord(s.record ?? build.record(), { stages: input.stages });
      return { files: again.files(), record: again.record(), stage: again.stage() };
    }
    default: throw new Error(`no step ${JSON.stringify(s)}`);
  }
}

for (const [name, c] of Object.entries(input.cases)) {
  const out = [];
  const said = c.lint && [...c.lint];
  const lint = said
    ? async () => {
      if (!said.length) throw new Error('the scripted lint was asked more often than the script holds');
      return { problems: said.shift() };
    }
    : real;
  const asked = [];
  const host = Object.fromEntries(Object.entries(c.host ?? {}).map(([k, v]) => [k, async args => { asked.push([k, args]); return v; }]));
  try {
    const build = kit.createStagedBuild({ stages: input.stages, lint, host, outputs: c.outputs ? checkoutOutputs() : undefined });
    for (const s of c.steps) {
      try {
        out.push(s.do === 'asked' ? asked : await step(build, s) ?? null);
      } catch (e) {
        out.push({ threw: describeError(e) });
      }
    }
    results[name] = { steps: out };
  } catch (e) {
    results[name] = { error: describeError(e) };
  }
}
// `ran` is read first: a script that never got here prints nothing, and a test
// that only looked for refusals would see none and pass.
// the exit waits for the pipe: a long answer was cut short when it did not
process.stdout.write(`${JSON.stringify({ ran: true, results })}\n`, () => process.exit(0));
