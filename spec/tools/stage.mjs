#!/usr/bin/env node
// A build stage run from a checkout (#1986, spec #1984, ADR 0004).
//
// The modelling skill follows the same staged procedure as the Add a device
// page. This command is the kit's staged build (`createStagedBuild` in
// kit/proposal-stages.js) with two things a checkout supplies: the stage
// definitions read straight from spec/schemas/build-stages.yaml and the guide
// (`proposal_stages.py --json`, so no build is needed), and the library's lint
// run as Python on this checkout. The build's state is an action record in a
// JSON file, replayed on every call.
//
//   node spec/tools/stage.mjs definition
//   node spec/tools/stage.mjs start   --record r.json --vendor acme --name sw-48 --manufacturer Acme --model SW-48
//   node spec/tools/stage.mjs status  --record r.json
//   node spec/tools/stage.mjs call    --record r.json set_panel '{"width": 440, "height": 43.6, "depth": 300, "ru": 1, "source": "..."}'
//   node spec/tools/stage.mjs submit  --record r.json
//   node spec/tools/stage.mjs verdict --record r.json approve
//   node spec/tools/stage.mjs verdict --record r.json notes "the panel is 2 mm too wide"
//   node spec/tools/stage.mjs files   --record r.json [--out library]
//   node spec/tools/stage.mjs submit  --record r.json --from library
//   node spec/tools/stage.mjs check   --record r.json --from library
//
// Every answer is one JSON document on stdout. `status` is the open stage with
// its instructions, tools, checks and review. `files --out` writes the proposal
// under that folder (`devices/<vendor>/<name>/device.yaml`). The exit status is
// 0 when the command ran, whatever the stage answered, and 2 when it could not.
//
// A FILE EDITED BY HAND (#1993). The procedure does not fix how an edit is
// made, so the skill may edit device.yaml instead of calling a tool.
// `submit --from <folder>` reads the device from that folder, where
// `files --out` put it, and submits it as the proposal. `check --from <folder>`
// compares the device there with what each approved stage's review showed. It
// exits 1, with the failures, when an approved stage's output changed.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createStagedBuild, replayRecord } from '../../kit/proposal-stages.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');

// This checkout's tools, whatever `portrayal` is installed elsewhere.
function python(args, input) {
  const env = { ...process.env, PYTHONPATH: join(ROOT, 'spec', 'tools') };
  const p = spawnSync(process.env.PYTHON || 'python3', args, { cwd: ROOT, env, input, encoding: 'utf8', maxBuffer: 64 << 20 });
  if (p.error) throw p.error;
  if (p.status !== 0) throw new Error(`python3 ${args.join(' ')} failed:\n${p.stderr || p.stdout}`);
  return JSON.parse(p.stdout);
}

/** The stage definitions, from this checkout's build-stages.yaml and guide. */
export function checkoutStages() {
  return python(['-m', 'portrayal.proposal_stages', '--json']);
}

/** `lint` for createStagedBuild: the library's lint on this checkout, the
 *  Python behind lintProposal, one process per check. */
export function checkoutLint() {
  return async files => python(['-m', 'portrayal.proposal', '--library', 'library', '--schemas', 'spec/schemas'], JSON.stringify(files));
}

/** `outputs` for createStagedBuild: each stage's output as a file set states
 *  it, read by this checkout's `proposal_stages.py`. */
export function checkoutOutputs() {
  return async files => python(['-m', 'portrayal.proposal_stages', '--outputs'], JSON.stringify(files));
}

function options(argv) {
  const o = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) o[argv[i].slice(2)] = argv[++i];
    else o._.push(argv[i]);
  }
  return o;
}

const VERBS = ['definition', 'start', 'status', 'call', 'submit', 'verdict', 'files', 'check'];

async function main(argv) {
  const [verb, ...rest] = argv;
  const o = options(rest);
  if (!VERBS.includes(verb)) throw new Error(`no command ${JSON.stringify(verb)}: ${VERBS.join(', ')}`);
  const stages = checkoutStages();
  if (verb === 'definition') return stages;
  if (!o.record) throw new Error('give --record <file>, the action record this build is kept in');
  const lint = checkoutLint();
  const outputs = checkoutOutputs();
  let build;
  if (verb === 'start') {
    if (existsSync(o.record)) throw new Error(`${o.record} already holds a build; start a new one in another file`);
    build = createStagedBuild({ stages, lint, outputs, device: { vendor: o.vendor, name: o.name, manufacturer: o.manufacturer, model: o.model, profile: o.profile } });
  } else {
    build = await replayRecord(JSON.parse(readFileSync(o.record, 'utf8')), { stages, lint, outputs });
  }
  // the device as it stands under `--from`, as a file set
  const handed = () => {
    const { vendor, name } = build.record().device;
    const path = `${vendor}/${name}/device.yaml`;
    const at = join(o.from, 'devices', path);
    if (!existsSync(at)) throw new Error(`there is no device.yaml at ${at}; \`files --out\` writes it there`);
    return [{ box: 'device', path, text: readFileSync(at, 'utf8') }];
  };
  const save = () => writeFileSync(o.record, `${JSON.stringify(build.record(), null, 1)}\n`);
  switch (verb) {
    case 'start': save(); return { stage: build.stage() };
    case 'status': return { stage: build.stage(), review: build.review() };
    case 'call': {
      const r = await build.call(o._[0], JSON.parse(o._[1] ?? '{}'));
      save();
      return r;
    }
    case 'submit': {
      const r = await build.submit(o.from ? { files: handed() } : undefined);
      save();
      return r;
    }
    case 'check': {
      if (!o.from) throw new Error('give --from <folder>, the library folder the device was edited in');
      return build.check({ files: handed() });
    }
    case 'verdict': {
      const r = o._[0] === 'approve' ? build.verdict({ approved: true }) : build.verdict({ notes: o._.slice(1).join(' ') });
      save();
      return r;
    }
    case 'files': {
      const files = build.files();
      if (o.out) {
        for (const f of files) {
          const to = join(o.out, f.box === 'device' || f.box === 'layout' ? 'devices' : 'components', f.path);
          mkdirSync(dirname(to), { recursive: true });
          writeFileSync(to, f.text);
        }
      }
      return { files };
    }
    default: throw new Error(`no command ${JSON.stringify(verb)}`);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main(process.argv.slice(2)).then(
    out => {
      console.log(JSON.stringify(out, null, 1));
      if (process.argv[2] === 'check' && out.passed !== true) process.exitCode = 1;
    },
    e => { console.error(`stage: ${e.message}`); process.exit(2); },
  );
}
