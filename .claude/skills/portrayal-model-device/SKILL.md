---
name: portrayal-model-device
description: Use when modelling a hardware device for Portrayal from reference material (datasheets, install guides, drawings, photos) - building or revising a device.yaml and any components it needs, through to the pull request. Walks the manufacturing order with a verification gate at each stage, then the steps that finish a contribution.
---

# Modelling a device for Portrayal

The method lives in the repository's documentation, written for a person and
equally binding on an agent:

- **`docs/modelling-a-device.md`** - the sources and their roles, the four
  stages in manufacturing order (panel, cutouts, silkscreen, components) with a
  gate at each, the ears-and-kits step that follows the panel, the
  power-figure rules, the two audits of Gate 5, and the
  canonical shape of `device.yaml`. Start with the guide's Start here section, then use the rest of the guide as the reference as you reach each stage.
- **`docs/modelling-pitfalls.md`** - what has gone wrong before. Read it when
  a figure, a measurement or a lint warning is not behaving as you expect.
- **`CONTRIBUTING.md`** - the commands, how to read what lint says, the
  preflight checks, and the lock check that must run before `--update`.
- **`docs/device-template.yaml`** - the file to copy for a new device, with a
  comment on every key.
- **`library/components/README.md`** - namespaces, naming, the smallest
  complete contract, and what a skin must contain.
- **`docs/rack-mounting-design.md`** - for a rack device: ear positions,
  `chassis.kits`, and the `kind: kit` contract a rail kit is written as.
- **`docs/field-capture.md`** - when you hold the hardware: how to photograph
  and measure it so the figures are usable.
- **`docs/deliberately-empty-faces.md`** - why `empty:` is a claim about a
  face, and what it must say.
- **`docs/listing-a-nos.md`** - to list a box under a NOS vendor (ArcOS, OcNOS,
  DNOS, SONiC) without copying the hardware.

The output is a pull request that is ready for review, and it holds:

- `library/devices/<vendor>/<model>/device.yaml` at the `maturity` its sources
  earn (the next section), linting with no new warning;
- the sentence Gate 5 asks for: *I put the render beside the reference at
  matched scale, and here is what it showed.* A model that cannot produce that
  sentence is not finished, and when you delegate a device you require the
  sentence back, because "lint clean, six views" is exactly what an interrupted
  attempt leaves behind;
- everything the Submit stage produces: the lock, the exports, the changelog
  fragment, signed-off commits and the filled pull request template.

A `device.yaml` that lints is the middle of the work, not the end of it.

## What to claim: the maturity levels

`maturity` is a claim about the sources, and lint holds you to the level you
write (L15). Claim the lowest level that is true.

| level | what earns it | the check |
|---|---|---|
| `draft` | Anything still being drawn, including a face with no source yet. A draft is a fine thing to submit, and welcome. | The unsourced faces and parts are declared in `gaps:`. |
| `modelled` | Every face is sourced: each figure has provenance, and each face is drawn or says it has nothing on it. | L15 is clean at this level, and every face either has content or an `empty:` sentence. |
| `verified` | No `estimated` value anywhere in the assembly, components included. | L15 is clean at this level, and no placed component's contract carries an `estimated` size. |

**`empty:` is only for a face with nothing on it.** It is a claim that you
searched and the face carries no printing, part or opening
([deliberately-empty-faces.md](../../../docs/deliberately-empty-faces.md)). A
face that carries something you have not drawn yet is a **gap**, not an empty
face:

```yaml
gaps:
- what: rear-panel
  scope: [rear]
  reason: needs-drawing
  note: <what the face carries, and that no dimensioned figure of it is held>
  wanted: <the drawing or photograph that would let it be drawn>
```

and the device stays `draft` until the gap is closed. Check: for each face
written `empty:`, the guide or photograph names nothing on that face (read its
overview figure and its port and connector tables, not the front alone); for
each face a gap names, `maturity` is `draft`.

## The gates, and what each one proves

You do not start a stage until the gate before it has passed. The guide has
the detail; this is the order and the question each gate answers.

| gate | after | the question | how you answer it |
|---|---|---|---|
| 0 | the sources and the facts | Is this a new, fixed device, does each fact name its document and page, and can the figure be measured? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 1 | the panel | Can this figure be measured at all, and is the panel the right shape? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 1b | the ears and the kits | For a `rack` device: are its ears built into the face or separate, does it ship in the position marked `default`, and is every kit it takes listed with the newest range? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 1b | a kit you wrote | Does the kit's contract hold together? | Lint: L155 to L159 clean. Put each kit range beside the newest source that gives it. |
| 2 | the cutouts | Is every hole there, on the right pitch? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 3 | the silkscreen | Is every printed legend present, spelled as printed, beside what it names? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4 | the components | Is every opening filled with the right library part, in its group and numbered? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4r | the rear face and its figure | Does a document show the rear face-on, and is that figure scaled and proved on its own? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4r | the rear cutouts | Is every hole in the rear there, measured on the rear's own figure? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4r | the rear silkscreen | Is every legend printed on the rear present and beside what it names? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4r | the rear components | Is every rear opening filled, and is every supply and fan slot a bay with its module in it? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4f | the other four faces | Is each of the top, the bottom and the two sides stated from the sources, or left out with what is missing? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). |
| 4a | the whole file | Does the whole file hold together? | Lint clean (below) with `./build.sh --device <model>`; render with and without silkscreen; open the viewer and read the tree; set the `maturity` the sources earn and lint again; read the capability level and its `blocked:` reason. |
| 4b | the build | Does every connector the change adds have a mate, or a sentence saying none can exist? | `part_conformance.py --scan --refs <model>` finds nothing without a record (a mate, an `unmated:` sentence, or a row in `library/conformance-exceptions.yaml`), and `spec/tests/test_port_usable_records.py` passes. Only C19 to C22 and their records; state the scan's counts in the pull request. |
| 5 | the audit | Is it the device, is every port named beside its source, and is it finished as `modelled` or as a `draft` that says what is missing? | This is a build stage: `stage.mjs status` gives its instructions and its checks, and its stage review is the gate (the next section). Its review page puts each face beside its source at matched scale. |
| Submit | the branch | Can a maintainer merge it on green? | The eight steps below, each with its check. |

## Build in stages, and stop at each stage review

A device is built one **build stage** at a time, and each stage ends in a
**stage review** by the person you are working for. The Add a device page
follows the same procedure from the same definition
([ADR 0004](../../../docs/adr/0004-the-skill-and-the-page-follow-one-staged-procedure.md)).

**This skill does not say what a stage asks.** The stages are defined once, in
`spec/schemas/build-stages.yaml`, and each one's instructions are a section of
the guide. Read them from the command, every time, and never from memory:

```sh
node spec/tools/stage.mjs start   --record <record.json>
node spec/tools/stage.mjs status  --record <record.json>     # the open stage: instructions, tools, checks, what its review shows
```

Keep the record in the session's scratch directory. It is the build's state: an
action record that every call replays.

For each stage, in the order `status` opens them:

1. **Do what the open stage's instructions say.** Make the edit either way:
   call the stage's tool (`stage.mjs call --record <record.json> <tool> '<json>'`),
   or edit `device.yaml` yourself. To edit the file, write it out first with
   `stage.mjs files --record <record.json> --out library`.
2. **Submit the stage.** `stage.mjs submit --record <record.json>` after a tool
   call, or `stage.mjs submit --record <record.json> --from library` after you
   edited the file. It runs the stage's checks. When they fail it lists the
   failures: fix them and submit again. After the attempt limit the review
   opens with the failures listed, and it cannot be approved.
3. **Write the review page.** When `submit` answers with a `review`, run
   `stage.mjs review --record <record.json> --out <review.html>`
   and give the person the page's path. It shows what the stage's definition
   lists, drawn by the code the site uses: for a stage that draws, the model
   over the source underlay. With no figure that can be measured, the page
   says the face is not checked against a drawing.
4. **Stop and wait for the answer in the chat.** Do not start the next stage,
   and do not edit anything, until the person answers. The command refuses a
   tool and a second submission while a review is open.
5. **Give the verdict as they gave it.** `stage.mjs verdict --record <record.json> approve`,
   or `stage.mjs verdict --record <record.json> notes "<their words>"`. Never
   approve for them. Notes send you back into the same stage: make the change
   they named, then go to step 2.

**The first stage names the device and holds the source underlay.** Nothing
about the device is given to `start`: the first stage's tools state it, and
each fact you state names the document and the page you read it on. A fact you
did not find is listed as a gap. Never write a figure you did not read.

You read the documents with your own tools. The stage's reading tools are for
the page, which holds the visitor's files, and here they answer that the
documents are not held.

The source underlay is the figure a stage is compared against, scaled to
millimetres. Render the page that holds the face-on figure to a PNG, then name
it on the call that chooses the figure:

```sh
node spec/tools/stage.mjs call --record <record.json> --figure <page.png> choose_figure '<json>'
```

The rear face has a figure of its own. Name it the same way, with `--figure`,
on the call that chooses the figure in the stage that opens the rear.

From then on the stage's `underlay_` tools work on that figure, and every call
is in the record. `status` lists them with their arguments. When no document
holds a face-on figure, say so with the stage's tool for that and carry on.

**The components stage reads the build.** Its parts check runs over the index
in `library/dist`, so run `./build.sh` once before that stage. When a tool's
answer carries a `say` about a shared candidate, tell the person once, in the
chat, that a shared candidate may be redrawn after the proposal is submitted.
The review page of that stage says it too.

**A part the library lacks is built in a side run.** The parts check answers
such a part as `new-vendor-component` or `shared-candidate`. Do not write it
outside the stages. In the components stage, call the tool `status` lists for
starting a part's run, with the ref the parts check wrote. `status` then shows
the part's own stage, and steps 1 to 5 above apply to it unchanged: do what the
stage says, submit, write the review page, stop, give the verdict. To write
the part's files by hand, put them where `status` lists them under `runs`,
below `library/components/`, and submit with `--from library`. When the part's
last stage is approved, `status` shows the components stage again: place the
part there. A stage of a built part is reopened with
`stage.mjs reopen --record <record.json> <stage> --part <ref>`, on the
person's word only.

**An approved stage is protected.** Its tools are refused. A hand edit cannot
be refused, so check it: run
`stage.mjs check --record <record.json> --from library` before the Submit
steps. `submit` runs the same check, so a later stage is not submitted over a
changed output of an approved one. It exits 1 and names what moved. Put the
value back; if it has to change, say so to the person, because only the person
reopens a stage.

**Reopening.** When the person says an approved stage is wrong, run
`stage.mjs reopen --record <record.json> <stage>`. Never run it on your own
judgement. The stage opens again and the stages after it stay approved. Make
the change, submit and write the review page as before. The page lists how the
stages after it answered when their checks were run again. When the person
approves, only the ones that fail come back, in order: `verdict` names them as
`returned`, and `status` shows each stage's state. The figure's alignment is
corrected this way after the first stage is approved: reopen that stage and
use its `underlay_` tools.

**Once you edit the file, keep editing the file.** After a hand edit is
submitted, a tool that writes `device.yaml` is refused, because it would write
the whole file from the tools' own figures and lose the edit. The tools that
measure still work.

**The check with no record.** The record stays in the scratch directory and is
not committed. To run the check somewhere the record is not, write the pins
and give them to the Python check:

```sh
node spec/tools/stage.mjs pins --record <record.json> --out <pins.json>
python3 -m portrayal.proposal_stages --check <pins.json> --library library
```

The pins hold what each approved stage's review showed and no path of your
machine. The check needs no Node and exits 1 when an approved output changed.
Nothing commits the pins, so CI does not run it.

A stage that `status` does not open yet has no definition: for it, follow the
guide and the gates above as before.

**Lint clean means no warning that is new.** A clean tree reports thousands of
warnings, so the number is not the test. The last line of the run is: it reads
`LINT: no change against the baseline` when nothing you did added one, and
`LINT: <n> warnings NEW since the baseline` when something did. Fix a new
warning, or, where the device will not satisfy a rule and you can argue why,
waive it under `lint: waive:` with the reason, which is required. Re-record
`library/lint-baseline.json` with `--update-baseline` only for warnings you
fixed or ones a new device legitimately brings, and commit it with the change.
A warning on a stock component you did not edit was there
before you. Check: the last line, and `--new-only` prints only what is yours.

**If the device has a `layout.yaml`, it is the source.** Edit the layout and
re-run `spec/tools/portrayal/expand.py`; never edit the generated
`device.yaml` beside it. Check: `spec/tests/test_layout_in_step.py` re-expands
every layout and fails if the device disagrees. A device with no layout is
authored in `device.yaml`.

The step behind gate 1b comes after the panel and before the cutouts. Three
of its rules are the ones most often broken, each with its check:

- **`at` is written only when a figure or a drawing gives it.** A position the
  guide only names keeps its name and has no number. Check: each `at` cites
  its figure in provenance.
- **A kit is referenced, never copied, and never placed.** Search the library
  for the kit before writing a `kind: kit` contract. Check: L161 passes, and
  L5 and L10 pass.
- **Ears are not drawn and `common/rack-ear@1` is not placed on a new device.**
  A generic ear is drawn from `chassis.ears` only when a viewer asks. Check:
  the default build shows no ears.

## Taking in a proposal from the Add a device page

A visitor who builds a device on the site's Add a device page sends a zip,
attached to a device-request issue. It was built by the same stages, with the
same stage reviews, so it is not built again: it is replayed, read and then
submitted like any other device. Only a maintainer does this.

The zip holds the proposal's files laid out as the library lays them out
(`devices/`, `components/`), `record.json` (the action record they were built
by), `submission.json` and `SUBMISSION.md` (what the page says about the
proposal) and `chat.json` (what was said on the page). It holds no vendor
document: each source is cited by title, page and figure.

1. **Unzip it outside the checkout**, in the session's scratch directory. It
   is a stranger's file: read it, run nothing from it.
2. **Replay the record into the checkout.**

   ```sh
   node spec/tools/stage.mjs replay --record <unzipped>/record.json --proposal <unzipped> --out library
   ```

   It builds the record again with no model and no document, and compares the
   result with the zip's files. Check: it exits 0 and answers `"same": true`,
   and the device is under `library/devices/`. On exit 1 it names each file
   that differs: do not copy those files in by hand, ask the contributor for
   the zip the page made. On exit 2 the record is of another format, and the
   message says which.
3. **Read `SUBMISSION.md` before the files.** It lists what a maintainer owes
   the proposal:
   - each **shared candidate**: a part built in the vendor's namespace in place
     of a shared one the library lacks. Write the shared part, swap it in and
     delete the candidate;
   - each **new standard needed**: a port whose standard the library does not
     list. Add the standard first;
   - each face marked **Not checked against a drawing**: compare it with a
     source yourself, at matched scale, before it is merged;
   - a proposal finished at `draft`, with what it says is missing. It stays
     `draft` until that is filled.
4. **Find the sources.** The citations give each document's title, its link
   when the contributor gave one, the page, the figure and the marks its scale
   was fitted and proved on. Stage them as any intake does.
5. **Carry on from Gate 5**, then run the Submit steps below. The contributor
   agreed to nothing by sending a zip: ask them for the `Signed-off-by` line
   as step 7 says, and never write it for them.

## Submit: the steps after Gate 5

A device that passes Gate 5 is not yet a contribution. Maintainers merge on
green gates, and each step below is one a gate or a reviewer would otherwise
send back. Run them in this order, from the checkout you changed. The first
three put the branch in the state the others measure.

| # | step | rule | check |
|---|---|---|---|
| 1 | Up to date | Bring the branch up to the project's main (`origin/main`; `upstream/main` in a fork) before the lock, because the lock is measured against main's. | `git fetch`, then `git merge-base --is-ancestor origin/main HEAD` exits 0. |
| 2 | The lock | Run `python3 spec/tools/portrayal/devicelock.py --library library` first and read what it asks. Bump `version:` in `device.yaml` as it says (patch, minor, major), and repeat until it reports zero findings. Only then run it again with `--update`, which writes `device.lock.json`. | The first run ends `devicelock: 0 finding(s)`; after `--update`, `git status` shows the lock of the device you edited, plus any device that seats a component you bumped. |
| 3 | The exports | Run `./publish.sh --no-images` (the flag comes first) and commit what it regenerates under `library/exports/`. A generated file is never edited by hand; fix the source it came from and run it again. | After the commit, `git status --short library/exports` is empty, and preflight's `exports` check passes. |
| 4 | The changelog | A new file under `changelog.d/`, named for the topic, with its entry under `### Added`, `### Changed`, `### Removed` or `### Fixed`. `CHANGELOG.md` is not edited, and neither is the kit version: that is bumped when the kit is published. | `python3 spec/tools/portrayal/changelog.py --check` prints `<n> changelog fragment(s), all well formed`. |
| 5 | The tests | Run the tests the change reaches, after the publish, because most of them read `library/dist/` and skip without it: `python3 -m pytest spec/tests -q -n auto -k <vendor>/<model>` runs every library-wide sweep against the device, and every test file the change adds or edits goes on the same command line. For a component, select `<ns>/<part>` and every device the lock check named in step 2 (`-k "<ns>/<part> or <vendor>/<model> or ..."`). Do not run the whole suite locally. CI runs the light tier on every push and the whole suite before the merge, and a local copy only repeats that on a shared machine; the census tests that count the whole library answer there. | The run passes, and `-rs` gives a reason for each skip; if most of what was selected skipped, there is no build, not a clean run. |
| 6 | Preflight | Run `python3 spec/tools/portrayal/preflight.py --json` and fix every FAIL line with the command it names. Seven checks can FAIL. `exports`: run `./publish.sh --no-images`, then commit `library/exports`. `skips`: make the test run instead of skipping, or add the reason to `spec/allowed-skips.txt` with a comment saying why it is a fact about the world. `private`: write paths relative to the repository root, and use RFC 5737 addresses and example.com. `changelog`: add the fragment, then run `python3 spec/tools/portrayal/changelog.py --check`. `devicelock`: bump the device's version first, then run `python3 spec/tools/portrayal/devicelock.py --library library --update`. `lint`: run the `lint.py` command it prints and fix what it reports. `kit`: run `npm test` in `kit/`, or the `pytest` command it prints. Three checks are advice: they print PASS or WARN and a WARN does not fail. `prose`: shorten a new sentence of more than 25 words in a `description` or an `attrs` string. `conformance`: run `./build.sh`, then `python3 -m pytest spec/tests/test_part_conformance_report.py -q`, which writes `library/dist/part-conformance.json`. `records`: it has no fix command, so read its detail; a person judges a removed record row, and a test states what is true of the library, not a list of what a change left alone. | The exit status is 0 and no check reads FAIL. |
| 7 | The sign-off | Every commit carries a `Signed-off-by:` line (`git commit -s`). Only the human contributor can agree to the [Developer Certificate of Origin](https://developercertificate.org/): it is their statement that they may submit the work under Apache-2.0. So an assistant asks the contributor to read it and to say they agree, and adds the line only after they have. | `git log origin/main..HEAD --no-merges --grep='^Signed-off-by:' --invert-grep --format='%h %s'` prints nothing. |
| 8 | The description | Fill in every section of `.github/PULL_REQUEST_TEMPLATE.md`, heading for heading and in its order, and show the draft to the contributor before it is saved. The `portrayal-pr` skill says how to write each section. | The body's headings are the template's headings, in order, and none is empty. |

Steps 2 to 6 can send you back to an earlier step: a version bump changes the
exports, and an export fix changes the diff the lock is read against. After the
last edit, run 2 to 6 once more in order. Preflight is not a gate and does not
replace steps 2 to 5; CI still builds, publishes and runs the suite.

## How the method is written

The guide and the pitfalls page hold three kinds of text, and each is read
differently.

- **A rule with its check.** This is nearly all of it. The rule is stated as a
  mechanism that holds on any hardware (a rotated placement pivots on its own
  centre before rotation, so recompute `at` and look at the render). You do not
  need to have met the device that taught it.
- **A measured table, kept with its sources.** The figure-aspect calibration
  and the per-ambient power figures name the vendor and the part because the
  number is only usable if it can be traced. Do not strip the names from these.
- **An example marked *Illustration*.** A few rules would read as over-caution
  without the case behind them. The rule comes first and the case after it, and
  the rule stands if you skip the case.

When you add a lesson, write it in the first form: say what the mechanism is
and how to check for it, and leave the device out. Name a device only if the
entry is a measurement, or if the rule is not believable without the case, and
then mark it. A lesson that only makes sense to someone who knows the product
is not finished.

## What is specific to working as an agent here

These are not in the docs because they are about the working tree rather than
the hardware. Each is a rule and the check that holds it.

- **Stage the paths you verified, never the whole tree.** Other agents may be
  writing devices in the same checkout, and `git add -A` commits their
  unverified work under your message. Name what the change produced, by path:
  the device folder, each component you touched, the regenerated
  `device.lock.json`, the `library/exports/` files that moved and one
  `changelog.d/` fragment. Check: `git show --stat HEAD` lists only what the
  message names, and `git status --short` is empty afterwards. If the commit
  holds more and is not pushed, amend the message to say what it holds.
- **Use a worktree.** `git worktree add .claude/worktrees/<name>` keeps your
  half-written device out of every other lint run, and theirs out of yours. The
  directory is gitignored.
- **A failure you cannot explain is re-run before it is believed.** A commit is
  atomic and a shared working tree is not, so a test run can photograph another
  writer's half-finished file. Check: the failure appears twice, on a tree
  `git status` shows as yours alone, before you commit a fix for it. Write
  paired edits (a contract and its skin) together, or check that both landed.
- **A check you propose is run against the real library before anyone
  believes it.** Test the structure (resolve the reference, read the declared
  token), never the sentence: a search over prose passes a false claim whose
  only use of the word is inside its own denial. Check: say what the rule finds
  on the library today, and plant one fault it must catch. This is also a line
  in [`docs/review-standards.md`](../../../docs/review-standards.md).
- **Run scripts from a directory that holds only your files.** In a shared
  temporary directory, a stray file named like a standard-library module
  shadows it, and every import fails in a way that looks like your code. Use
  the session's scratch directory. Check, when imports break for no reason:
  `python3 -c "import bisect; print(bisect.__file__)"` names the standard
  library.
- **A claim about how something renders is counted, not reasoned.** The
  pitfalls page, under Relief and 3D, has the case that prompted this: whether
  a part "renders flat" is answered by compiling it and counting `data-depth`.
