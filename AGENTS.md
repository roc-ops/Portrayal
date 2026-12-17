# Working on Portrayal as an AI agent

This file is for coding agents of any kind. Everything it points at is ordinary
documentation that a person follows the same way.

## Read these first

- [`docs/modelling-a-device.md`](docs/modelling-a-device.md): how a device is
  modelled, in manufacturing order, with a gate at each stage. Start with its
  Start here page, then read each stage's section as you reach it.
- [`docs/modelling-pitfalls.md`](docs/modelling-pitfalls.md): what has gone
  wrong before. Read it when a figure, a measurement or a lint warning does not
  behave as you expect.
- [`CONTRIBUTING.md`](CONTRIBUTING.md): the commands, in the order CI runs them,
  including the lock check that has to run before `--update`.
- [`library/components/README.md`](library/components/README.md): namespaces,
  naming, and what a component contract and its skin must contain.
- [`docs/rack-mounting-design.md`](docs/rack-mounting-design.md): for a rack
  device, its ear positions, the rail kits it lists and the `kind: kit`
  contract a kit is written as.
- [`docs/listing-a-nos.md`](docs/listing-a-nos.md): listing a box under a NOS
  vendor (ArcOS, OcNOS, DNOS, SONiC) without copying the hardware.

Read this one when you review, not while you build:

- [`docs/review-standards.md`](docs/review-standards.md): the judgements no
  gate can make, for the second pass over a finished change.

## A device is not done at a clean lint

A `device.yaml` that lints is the middle of the work, not the end of it.
After Gate 5, run these eight steps in this order, from the checkout you changed:

1. Up to date: bring the branch up to `origin/main` before the lock.
2. The lock: run `devicelock.py`, bump `version:` as it says, then run it again
   with `--update`.
3. The exports: run `./publish.sh --no-images` and commit `library/exports/`.
4. The changelog: add a new file under `changelog.d/`.
5. The tests: run the tests the change reaches, after the publish.
6. Preflight: run `preflight.py --json` and fix every FAIL line.
7. The sign-off: every commit carries a `Signed-off-by:` line (`git commit -s`).
8. The description: fill in every section of `.github/PULL_REQUEST_TEMPLATE.md`.

Only the human contributor can agree to the Developer Certificate of Origin.
An assistant stops and asks the contributor to read it and to say they agree.
It adds the `Signed-off-by:` line only after they have, and never writes it for
them.

Steps 2 to 6 can send you back to an earlier step. After the last edit, run 2
to 6 once more in order.

The Submit table in `.claude/skills/portrayal-model-device/SKILL.md` and
[`CONTRIBUTING.md`](CONTRIBUTING.md) are the authority. This list restates them.

## The skills are documents

`.claude/skills/*/SKILL.md` are written for Claude Code, but they are plain
Markdown instructions and you can follow them by hand.
`portrayal-model-device` points at the documents above, lists the gates in
order, and says how a lesson is written: as a rule with its check, not as
the story of the device that taught it.
`portrayal-vendor-intake` stages a vendor's datasheets and guides and converts
the PDFs with docling. It assumes the conversion runs on a separate machine
with a GPU; running docling locally works too, only more slowly.
`portrayal-review` reviews a change against its sources and the review
standards, and fixes what it finds. `portrayal-pr` writes the pull request
body, including its merge danger. `portrayal-retro` reads what recent work got
wrong and proposes checks, standards and test redesigns; it changes nothing
itself.

## The gates

```sh
./build.sh --device <model>                                   # lint, then render one device
python3 spec/tools/portrayal/devicelock.py --library library   # the version bump a change needs
./publish.sh --no-images                                       # the build plus the DCIM exports
python3 -m pytest spec/tests -q -n auto -k <vendor>/<model>    # after a build; CI runs the whole suite
python3 spec/tools/portrayal/preflight.py --json               # seconds, no build; before asking for review
```

Preflight checks the diff against `origin/main` for what review rounds keep
finding: stale exports, an unallowed skip reason, private paths, a missing
changelog fragment, lock and lint findings, and `kit` tests. Every FAIL line
names the command that fixes it. A WARN line is advice and does not fail: the
`prose` check warns on a new or changed sentence over 25 words in a
description or an `attrs` string. CONTRIBUTING.md has the table.

Run them from the checkout you changed. `build.sh` and `publish.sh` make the
tools import this checkout's `portrayal`. When you call a tool directly, put
`spec/tools` on `PYTHONPATH` first, or an editable install elsewhere on the
machine answers instead.

## Agent skills

### Issue tracker

Issues live in GitHub Issues for roc-ops/Portrayal (use the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
