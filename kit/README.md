# @portrayal/kit

The consumer half of [Portrayal](https://github.com/roc-ops/Portrayal#readme).
It reads compiled artifacts and does something with them — draws them, lets
you inspect them, exports them.

**It never reads YAML.** That line is the whole point of this package: the
manifests, the component contracts and the schema live in `spec/` and `library/`
and are the compiler's business. Everything here works from what `build.sh`
publishes, which means a consumer needs the artifacts and not a checkout.

## Install

```sh
npm install @portrayal/kit
```

`three` is an optional peer dependency, needed only for the 3D half (see
[three.js](#threejs) below).

## What it reads

Everything in `library/dist/`, documented as a contract in
[`library/README.md`](https://github.com/roc-ops/Portrayal/blob/main/library/README.md).
The short version:

- `<device>.<config>.<view>.svg` — the drawing. Addressable: `--` DOM ids, `/`
  data-paths. Its `<metadata>` names the source it was drawn from by
  `source-sha256`. Configurations that draw a face identically share one file,
  so the kit finds a configuration's face through `configs[].files` in
  `<device>.configs.json` (`faceFile` in `dist.js`), never by its name.
- `<device>.source.json` — the **whole source manifest**, every view of it: the
  device's configurations, groups, attrs and chassis. One per device.
- `devices.json`, `components.json` (+ `components-detail.json`), `kits.json`,
  `rack.json`, `labs.json`, `gaps.json`, `vendors.json`, `listings.json`.

## Where it reads from

`createShell` and `createViewer` take `dist`: either the base URL of a build
directory, or a function from a path in the build to its URL. `dist.js` makes
both:

```js
import { flatDist, packageDist } from '@portrayal/kit/dist';

// a build directory: library/dist, or a copy of it on your own server
createShell({ dist: flatDist('/portrayal/dist') });

// the npm packages, from jsDelivr: one package per device and one per
// component namespace, each fetched only when something in it is opened
const dist = await packageDist();                   // @portrayal/index@latest
const pinned = await packageDist({ index: '0.3.1' });  // one release, exactly
createShell({ dist });
createViewer(el, { dist });
```

`packageDist` resolves `latest` to an exact version first, and then reads
every file at the exact version the index's `packages.json` names for it, so a
page never mixes two releases. `at(name, version)` changes where packages are
served from: another CDN, or `library/packages/` after `./publish.sh` to try
the packages locally. The explorer does that with `?dist=packages`, and reads
jsDelivr with `?dist=cdn` (and `&index=<version>`).

### Reading a build served as packs

**Next release: `fetchDist` and `packedDist`.** A build holds one file per
drawing, which is right for a build and costly on a file server that limits the
number of files. `spec/tools/dev/dist_packs.py --dist library/dist --out <new folder>`
packs a built dist into a few files per device. Nothing builds them by default:
`library/dist/` and the npm packages are as they were, and a consumer that wants
packs makes them and serves them under `<base>packs/`. `packedDist` reads them:

```js
import { packedDist, fetchDist } from '@portrayal/kit/dist';

const dist = await packedDist('/portrayal/dist/');   // base of the build and its packs/
createShell({ dist });
const res = await fetchDist(dist('acme-box.default.front.svg'));   // a Response, as fetch gives
```

`packedDist(base)` resolves once `packs/components/index.json` has loaded, so
the `dist` it returns is ready to use. Its function maps a device's
`configs.json` and `source.json`, the library-wide JSON and `racks/…` to the
plain files under `base`. It maps a device's drawing to the URL of that
device's pack with the drawing's path as the fragment
(`<base>packs/devices/<device>.json#<face file>`), and a skin to the chunk of
its namespace that holds it
(`<base>packs/components/<namespace>.<k>.json#components/<skin>`), found by
binary search in the index.

**Read every URL of a dist with `fetchDist(url, init)`.** It has the contract
of `fetch`. A plain URL is passed to `fetch` as it is. A pack URL is answered
from its pack, as a new `Response` on every call, typed by the file name; a
drawing that no pack holds is a new 404. A bare `fetch` of a pack URL gets the
whole pack. The kit reads through `fetchDist` everywhere, so a `dist` from
`packedDist`, from `layeredDist` over those, or from `flatDist` all work in the
shell, the viewer and the rack view.

- **Routing.** A device has a pack of the faces its default configuration draws
  and, when another configuration draws a face of its own, a second pack
  (`<device>.more.json`). `fetchDist` reads the device's `configs.json` from
  `jdist`'s memo (and waits for a read that is still on its way) and goes
  straight to the pack that holds the face; a face no configuration names is a
  miss with no request. When `configs.json` is not there, failed, or has no
  `files`, it tries the first pack and then the second if the first says
  `"more": true`.
- **Fetching.** Each pack is fetched once per page and shared. A network
  failure or a 5xx is tried once more and not remembered; a pack that is not
  there (404) is remembered for the page.
- `svgSource` (`relief.js`) forgets a fetch that was rejected, so a failure does
  not blank every drawing of a device for the page. A missing drawing is still
  remembered as `''`.
- `clearDistCache()` forgets the packs as well as the JSON.

## Modules

| module | what it does |
|---|---|
| `shell.js` | the explorer shell — device picker, view switching, tree. The newest `loadDevice`/`loadStage` call holds the stage: one that a newer load overtook writes nothing and rejects with an error `isSuperseded(err)` recognises. **A load that never settles is given up with `abandonLoad()`**, which moves that same counter on: the abandoned load writes no state, mounts no drawing, emits no `load`, and rejects as superseded. Every load, whether a host's `loadDevice`/`loadStage`, one of the shell's own selects, `openModule`, the back button or the start-up load, first emits **`loadstart`** with `{kind: 'device' \| 'stage', device, config, view, module}` (for a device load, `config` and `view` are what the caller asked for, `null` if neither). The rule for a host: start a timer on `loadstart`, call `abandonLoad()` when it runs out, and treat the rejection as superseded. The request itself is not cancelled and its answer is dropped; the stage is left empty (`loadStage` clears it before it awaits) while the state still names the previous drawing, and a `fields=` wait at start-up is abandoned too. It reads the page's own query string at start-up: `device`, `listing`, `config`, `view`, `swap`, `turn` and `fields`, so an embedding page that uses one of those names for something else collides. A `fields=` entry for a part drawn only on a face the link does not open is judged once the other faces are fetched, and kept |
| `viewer3d.js` | 2D→3D: rasterises each face onto a chassis-sized box, adds relief meshes; a host can hold coloured marks on many parts (`setMarks`) and paint a lamp its own colour (`setLampColors`) |
| `relief.js` | turns `data-depth` / `data-z-*` annotations into geometry |
| `bevel.js` | a bevelled chassis body from the polygons the build publishes, triangulated and mapped for the 3D view |
| `plan.js` | the x-sweep that cuts a housing's `chassis.plan-outline` against its section (merge, snap, pieces, loops, the union), the same maths as `portrayal.plan` and held to the same two fixture files; no THREE in it |
| `plan-body.js` | the faces of the closed body cut band by band (walls by where they come from, facets at every level, ribs cut to their band), welded so the mesh is watertight; called by `section.js`; no THREE in it |
| `section.js` | the 3D body of a housing that states `chassis.section`: the end profile extruded along the width (cut back to its core where `chassis.fins` says, with the ribs merged into the same buffer, and `finReach`, how far ribs stand outside the box), each facet mapped like the box face it looks toward, and `surfaceUnder` / `seatPoint`, the depth of the casting under a part's centre that `relief.js` seats the part at; no THREE in it, so it runs under node (used by `viewer3d.js` and `relief.js`) |
| `camera-fit.js` | the 3D opening view fitted to the chassis box: the nearest distance at which all eight corners sit inside the frame for the lens and the frame's aspect (never nearer than the old two spans), with the dolly limit and far plane that follow it; no THREE in it, so it runs under node (used by `viewer3d.js`) |
| `lamps.js` | animated lamps in 3D: each blinking lamp drawn once per keyframe and swapped by the clock (used by `viewer3d.js`, not exported on its own) |
| `marks.js` | annotation and callouts |
| `states.js` | state toggling (LEDs, link states) and what a display can read; an outlet's state shown on its lamp: the lamps `for:` binds to a part that declares states (`boundLamps`), a `{path: classes}` state map with each bound lamp given its outlet's classes (`expandStates`, which `marks.js`, `relief.js` and `viewer3d.js` apply), and whether an `off` chip sets `state-off` or clears (`offIsSet`); a light whose colour the user chooses: whether an element is one and the maker's name for it (`programmableOf`), a colour a reader chose as `#rrggbb` (`demoHex`), and the `{path: colour}` a scene is given for the marked lamps of a drawing (`demoColours`) |
| `share.js` | GLB and USDZ export |
| `gif.js` | GIF capture |
| `swap.js` | swapping a component into a bay, or an occupant into a slot at the turn it takes there (`seatTurn`); the `swap=` and `turn=` location strings (`encodeSwaps`, `decodeSwaps`, `encodeTurns`, `decodeTurns`) |
| `redirects.js` | a part the library replaced: `redirectsOf(components)` reads the `supersedes` lists of `components.json` into a resolver (`follow(ref)`, `trace(ref)`), and a rack is audited (`auditRack`) and rewritten (`rewriteRack`) against it; the rules are under "New in 0.32.0" in [Racks](#racks) |
| `fields.js` | writing a field on a part at runtime - its text and its colour, the build's rule, for 2D and 3D alike; and what a form of a part's fields needs: its rows (`fieldRows`), whether a value is one the field takes (`fieldAccepts`), and the `fields=` location string (`encodeFields`, `decodeFields`); and a part that slides: whether a value is a position (`adjustmentAccepts`), the rows of its control (`adjustmentRows`), what a face declares (`adjustmentsOf`) and the move itself (`paintAdjustments`); see [A part that slides](#a-part-that-slides) |
| `displays.js` | what a display shows: the rules for `{text}`, `{digits}` and `{image}` content against a display's kind, columns and rows, the text layout, the size and fit of a picture (a GIF cut to its first frame), and the painter 2D and 3D share (`paintDisplays`); see [Racks](#racks) |
| `devsel.js` | device selection and filtering - hardware by its maker, and each NOS vendor's listings under that vendor (`listings.json`, #709) |
| `nosnames.js` | what the chosen listing's NOS calls each port (`swp7`, `Ethernet24`, `ge100-0/0/7`), expanded by the same grammar as the DCIM export (#712) |
| `optical.js` | where a fibre goes: an optical module's front number and far end for a path, read from `components.json` |
| `dist.js` | artifact fetching, and where each file is: a build directory or the npm packages |
| `zones.js` | the ports and bays of a compiled face, each with its box in millimetres - what the diagram exports put a connectable shape over |
| `drawio.js` | draw.io: a shape library, a rack elevation, or one live drawing as a `.drawio` (`toDrawio`), with a named connection point per port |
| `omnigraffle.js` | OmniGraffle: a `.gstencil` with a named, magnetised shape per port, or one live drawing as a stencil (`toGraffle`) |
| `ears2d.js` | generic rack ears over a published face in 2D (`drawEars`, `clearEars`), from the plan the 3D viewer builds (`earPlan`); see [Rack ears](#rack-ears) |
| `housing.js` | a box that opens in two halves (`chassis.halves`): the open state as numbers (`housingPlan`, `bayPlates`), what a page or an agent is told (`describeHalves`, `openViewOf`, `viewFor`), no three.js and no DOM. `createViewer(el, {housing: 'open'})` or `viewer.setHousing('open')` draws it; closed is the default and the only state of a box with no halves |
| `proposal.js` | **`@portrayal/kit/proposal`**: a proposal (a file set of `{box, path, text}`) linted against the library by the library's own lint, in Pyodide in a background worker (`lintProposal`, `expandLayout`, `warmUp`), a parts list sorted against the published index (`partsCheck`), and prompt 2 assembled from a parts answer (`promptTwo`, `loadPrompts`); see [Checking a proposal](#checking-a-proposal). `renderProposal` and `proposalDist` draw it (see [Drawing a proposal](#drawing-a-proposal)). `proposal-engine.js` and `proposal-worker.js` are its Python and its worker, `proposal-parts.js` its parts check, `proposal-prompts.js` its prompts, `proposal-render.js` and `proposal-render-engine.js` its drawing, `proposal-components.js` its new vendor components' box pairs and `proposal-load.js` its JSON loading, not exported on their own; which exports are the contract is under [Checking a proposal](#checking-a-proposal) |
| `positions.js` | the Explorer's control for a part that slides (`positionControl`): a slider over the range, a button for each named stop and a reset, written through the shell's `setFields`; see [A part that slides](#a-part-that-slides) |

Plain ES modules. No bundler, no build step.

## A part pulled on one view

Two views of a device can place the same id (a DIN rail panel's `left` and
`right` both place `screw-upper`), so a part is a view and an id. The shell's
`pulled` event is `{ paths }`, bare ids as ever. On a device with more than one
view it also carries `views`, optional: `views[i]` is the view `paths[i]` is off
on. A one-view device sends `{ paths }` and nothing more, and a host that
ignores `views` hears what it heard before. The field is `view` rather than
`scope` because `scope` already names a relief instance (`createReliefScope`).

Every `view` below is optional, and a call without one means what it did:

- `shell.select(path, fromTree, view)`, `shell.over(path, view)` and
  `shell.pulledPaths(view)`; left off, a path is the first face that draws it.
  The `select` event gains a fifth argument, the view (undefined on a one-view
  device).
- `shell.setPulled(paths, on, views)`: `views` is one view for every path, or a
  list beside `paths`. `shell.pulledViews()` is the view of each of
  `pulledPaths()`, `null` on a one-view device.
- `viewer.setPulled(paths, views)` and `setPulled(paths, scope, views)` in
  `relief.js`: a part given a view is hidden on that view's face only; one given
  none is hidden on every face, as before.
- Tree rows carry `data-view` on a device with more than one view.

## A part that slides

New in 0.19.0. A device may declare a part that slides (a rail panel on
slotted brackets), and the compiled drawing says what moves: the root of every
face carries `data-adjustments`, and each member node `data-moves-with` and
`data-moves-by`. [`docs/format-stability.md`](../docs/format-stability.md) has
the fields, and
[`docs/adjustable-positions-design.md`](../docs/adjustable-positions-design.md)
the design. The FS DINRAIL2U and DINRAIL4U declare one, `rail-setback`, the
distance of the rail panel behind the ears. The Explorer has a control for it
(0.20.0, [below](#the-position-control)); a position can also be set with
`setFields` or a `fields=` link.

**A position is a field.** It is held at the path of the adjustment's carrier,
under the adjustment's id, in the same map every other field is in:

```js
shell.setFields('rail-panel', {'rail-setback': '271.2'});   // a number in mm
shell.setFields('rail-panel', {'rail-setback': 'rear'});    // or the name of a stop
// ?fields=rail-panel~rail-setback~271.2
```

Every member on every face moves. What is kept is one spelling: a string, the
number rounded to 0.1 mm, with no exponent and no trailing `.0`. A stop name
is input, and the number is what is kept. A value that is not a position is
not applied: the drawing stays as it was, the sentence is logged, and
`setFields` returns it:

```js
shell.setFields('rail-panel', {'rail-setback': '300'});
// {refused: [{path: 'rail-panel', key: 'rail-setback', value: '300',
//   reason: 'rail-setback on DINRAIL2U takes 51.2 to 271.2 mm. 300 is outside it.'}]}
```

`setFields` returned nothing before 0.19.0; it now returns `{refused: []}` for
every call. A number is digits and one point: `-20`, `+20` and `1e2` are
refused. An empty value is a reset: `setFields(path, {[id]: ''})` puts the
members back where the drawing was built and keeps nothing, as
`resetField(path, key)` and `setFields(path, null)` do. `applyFields` takes a `fields=`
entry for a position, which no component declares, and ignores one that is not
a position.

| `fields.js` | |
|---|---|
| `adjustmentsOf(root)` | the adjustments a face declares, `{id: {axis, carrier, range, default, stops, label, datum, at, id, on}}`, or `{}`. `at` is the position the file was built at, and `on` the model the face names |
| `adjustmentAccepts(adjustment, value, who)` | `{ok: true, value}` with the one spelling to keep, or `{ok: false, reason}` with a sentence. `who` (`{id, on}`) names the adjustment and the device where the adjustment does not carry them |
| `adjustmentRows(adjustments, current)` | the rows of a control, in id order. `adjustments` is what `adjustmentsOf` answers, or `adjustments` from a device's `configs.json`; `current` is the fields map, `{path: {key: value}}`. An entry from `configs.json` has no `at`, so its row shows the default as `built`: for a configuration that sets a position, give the entry `at` from that configuration's `positions` first (`{...a, at: config.positions[id] ?? a.default}`). A row has `id`, `label`, `carrier`, `axis`, `datum`, `unit`, `type` (`range` or `stops`), `min`, `max`, `stops` (`[{name, value}]` in order of position), `default`, `built`, `value` and `stop`, positions as strings |
| `paintAdjustments(root, fields)` | moves every member under `root` to the position `fields` holds, and back as built when it holds none. Answers `{id: position}` |
| `positionsChanged(adjustments, was, now)` | whether going from one fields map to another moves a part that slides: true when the value at some carrier's path, under its adjustment's id, differs |

**In 3D** the position is in the same map: `viewer.setFields(map)` rebuilds
the scene when a position changes, as it does for a switch position. A well is
built at the depth the position gives, and what stands in it on that floor.
`relief.js` exports `applyNodeAdjustments(root, scope)`, the same move applied
from a viewer's field registry before a face is measured.

### The position control

New in 0.20.0. `positions.js` exports one function, the control the Explorer
mounts above its tree:

```js
import { createShell } from '@portrayal/kit/shell';
import { positionControl } from '@portrayal/kit/positions';

const shell = createShell({dist});
positionControl(shell, {threeD: () => true});
shell.emit('mode', '3d');      // the page says which stage is showing
```

For each adjustment of the device on screen it draws one group: the label, the
position in mm, a slider over the range in steps of 0.1 mm, a number box, one
button for each named stop in order of position, and a reset. With stops and
no range the buttons are the whole control. Nothing is drawn for a device that
declares no adjustment, or inside a module.

- **It writes through `shell.setFields(carrier, {[id]: value})`** and holds no
  rule of its own. A stop button sends the name and the shell keeps the number;
  the reset sends an empty value. So the position is in `state.cfgFields` with
  every other field, and a page that puts that map in its location and hands
  it to the 3D viewer, as `kit/index.html` does, needs nothing more.
- **A value that is refused is said under the control**, in the sentence
  `setFields` answers, in an element with `role="status"`. The drawing and the
  number box stay where they were.
- **The slider is a native range input**, so it takes the arrow keys, Page Up
  and Page Down, Home and End. It is named by the label of the adjustment and
  described by its range and datum. In 2D each value is written as it moves.
  In 3D each position is a scene to rebuild, so the value is written when the
  slider is let go.
- **A view that cannot show the motion says which views do**: "The front view
  does not show this. See the top, bottom, left or right view, or 3D." A face
  shows the motion when a member on it has a `dx` or a `dy` in its
  `data-moves-by`. The control asks the shell for the other faces
  (`loadFaces`) when an adjustment is declared and the shell does not hold
  every face of the device. A request that ends with a face still missing
  is sent once more. After that the control does not ask again until the
  shell emits `load` or starts a new set of faces, so a face that cannot be
  fetched is not fetched at every step of a slider.
  In 3D the line is not shown.

`positionControl(shell, opts)` answers `{el, refresh}`. `opts.before` is the
element the control goes in front of (the shell's tree by default), and
`opts.threeD` a function that says whether the page offers a 3D view. The
control hears the shell's `load`, `fields` and `mode` events. `mode` is the
page's own: emit `'2d'` or `'3d'` on the shell when the stage changes. The
control is styled from the shell's CSS variables, under `#positions`.

The built scene cannot be measured under node.
[`spec/tests/browser/viewer3d-adjustments.html`](../spec/tests/browser/viewer3d-adjustments.html)
reads its vertex positions in a browser, at the default and at both ends of
each axis, after a rebuild and after a repaint. Run it after a change to
`relief.js`, `viewer3d.js` or the move in `fields.js`, and before a release
that touches them; its header has the commands.

## Racks

The `rack/` modules are the Rack Builder's rules, without its page. They read
no DOM and fetch nothing but the catalogue and the cable types, so the same rack is checked the
same way in a browser, in node and in an agent. Each is imported on its own,
as `@portrayal/kit/rack/<module>`:

**Never change a rack, an item, a cable or an end in place, and make a new
route context whenever any answer of it could change.** The kit keeps what
it works out for a cable and finds it again by those objects, so one changed
in place is given the answer that was right before, with nothing to say so.
Every command and `apply` return a new rack that shares what it did not
touch, which is the way to edit one; an end is never put on the same cable
object. To find a page that breaks this, put `checkKept: true` on the route
context in its tests: every path read is then laid again from nothing and
compared, and a difference throws ("New in 0.25.0" below).

| module | what it does |
|---|---|
| `rack/catalog.js` | `loadCatalog(dist)`: the rack catalogue, and the `chassisOf(ref)` lookup everything else takes; `loadSlots(dist, refs)`: the bays, cages and parts the commands check against |
| `rack/model.js` | the rack file: `newDoc`, `parseDoc`, `serialize`, and an edit of an item, frame or name that returns a new rack |
| `rack/frames.js` | rack products applied to a frame (`rack.json` `frames`): `appliedFrame` copies a product's numbers and ref, `editRefusal` holds a frame to what its product fixes, `customisedFrame` drops the ref, `frameState` says whether the catalogue still agrees with the file, `frameProducts` lists what can be chosen, and `frameName` is the name a product is shown by (maker and model, else the ref); the commands are `frame.apply` and `frame.customise` |
| `rack/rails.js` | the rack's rails: unit height, opening and where a device sits between them |
| `rack/fit.js` | whether a device fits at a unit, on a face and (a narrow part) on one rail; whether a zero-U part fits beside the rack (`fitsZeroU`); how a shrink trims a rack |
| `rack/zero-u.js` | the parts beside the rack: where each stands, as words (`whereText`) and as x (`zeroUX`), whether the lane beside its upright runs through it, and each placeable entry (`zeroUEntries`) |
| `rack/managers.js` | cable managers: `placement` of a manager onto the device behind it, and moving one |
| `rack/cable-rules.js` | cables: which two ports may be joined, `withCable`, media and lengths; a cable's own colour (`parseColor`), what decides the colour it is drawn in (`colorFacts`, `cableColorOf`, `colorsKey`), and the plans a drawing reads (`cablePlan`, `cablePlan3d`) |
| `rack/cable-types.js` | the cable types (`cable-types.json`): `loadCableTypes(dist)` fetches them and returns `typeOf`, `bendOf` and `diameterOf` over them; the same lookups are exported to build over a table already in hand (a fixture, a cached copy): `typeOf(types, id)`, `cableTypeOf(types, cable)`, `radiusMm(type, which)`, `installedRadiusMm(types, id)`, `bendLookup(types)` and `diameterLookup(types)`, each radius in millimetres; `jacketLookup(types)` and the loaded `typeColorOf` give the jacket colour of the type a cable names |
| `rack/route.js`, `rack/route-path.js`, `rack/cable-geometry.js` | where a cable runs: `resolveRoute`, `ownRoute`, `trunkMeasures`, `routePath`, `trayOf`, `ringMarks`, `orientMarks`, `reverseMarks`, `routedLength`, `pathLength`, pathway fill, `ringFindings`, `bodyFindings`, `bendFindings`, `coverFindings`, `unreachedFindings`, `approachWarnings`, and the geometry under them (`throughRings`, `cornersOf`); and the colour a cable is drawn in: `COLORS`, `cableColor`, `colorOf`, `hexColor`, `agreedJacket`, `bundleColor`; and the width it is drawn at: `WIDTH`, `widthOf` |
| `rack/solids.js` | the solid bodies a route may not pass through: `solidsOf(rack, ctx)` places every device's envelope or derived `solids` in rack coordinates; `legCrossings` tests a leg against them; `detour` takes a leg round them (with `room`, far enough out for the bends at each end); `CLEAR`, the clearance a detour keeps; `traysOf(rack, ctx)` places every device's `trays`, the floors a cable lies on; a ring's solid parts (`ring/<id>/<part>`) are met by the cable's tube |
| `rack/bundles.js`, `rack/bundle-route.js` | cable bundles: the size and bend checks (`bundleCheck`, `bundleChecks`, `pathwaysOn`, `bendCheck`, `cornersOf`), strap positions (`straps`), the trunk worked out from the members' routes (`deriveTrunk`) and a member's route along it (`followTrunk`) |
| `rack/displays.js` | the displays of a placed device and what they show: `displaysOf`, `displayRefusal`, `displaysFor`, `displayNotices`, `displayList` |
| `rack/export-data.js` | the rack as rows: `bomRows`, `cableScheduleRows` and the device-import data, what the lay finds as notes (`layNotes`, `layNotesOf`), and the bundles as the exports read them (`bundleExports`, `bundleNotes`, `strapBomRows`) |
| `rack/dcim-rules.js` | what a NetBox or Nautobot import needs of a rack: the names a type file gives its ports (`typeLists`, `resolveEnd`, and `endResolver`, which answers for every end of a rack), the modules file, the cables file (`cableImportRows`) and the README |
| `rack/validate.js` | `validate(schema, value)`, a small JSON Schema validator, and `same` |
| `rack/commands.js` | every edit as a named, validated command, and `apply` for a batch of them |
| `rack/history.js` | undo and redo as snapshots |
| `rack/editor.js` | `createRackEditor`: a rack document you edit by commands, with undo, redo and change events |
| `rack/queries.js` | reading a rack: `fitsAt`, `freeUs`, `catalog`, `describe`, `inspect`, `selectCables`, `freePorts`, `suggestMedia`, `looseEnds` |
| `rack/ports.js` | the ports of what a device's bays hold, read without a drawing: `seatedPort` (does a cable end name one, on which panel, and what holds it), `twinEnd` (the other end of the same adapter, for the back of a part), `fibrePorts` (the front or rear ports of its module type that a fibre adapter is, from `optical.ports` in `components.json`), and `settleEnd` and `settleEnds`, which lay that over the facts a page read off its drawings; `seatedJacket`, `jacketAt` and `jacketsFor`, the jacket colour the part seated at a cable end states |
| `rack/resting.js` | internal, not exported: how a cable rests, for `route.js` (`DRAPE`, the free span's hang and landing, laid only where it leaves every corner its bend radius, the held face) |
| `rack/slots.js` | internal, not exported: what a placed device holds, read without a drawing, for `commands.js` and `queries.js` |

### Views

The `rack/view/` modules draw. Unlike the rest of `rack/` they make DOM nodes,
and they make every one through the `document` they are given and parse a
drawing through that document's window: none reads `document`, `window` or
`DOMParser` as a global. Each is imported as `@portrayal/kit/rack/view/<module>`.
The design is in `docs/rack-views-design.md`.

| module | what it does |
|---|---|
| `rack/view/elevation.js` | `mountRack2d(container, {document, doc, rackId, face, chassisOf, ctx, distAt})`: one face of one rack as SVG, and the handle `{ready, update, select, on, dispose}`; `drawElevation`, the pane it mounts; `uAtY` and `halfAtY`; `elevationBox`; `zeroUDrawn`; `rackSurface`, the rails, placement and ear holes of a rack behind the one seam a surface of another kind will plug into |
| `rack/view/view.js` | the handle every view returns (`createView`), and the paths a pick names: `joinPath(key, path)` and `splitPath(text)` for `item:`, `zeroU:`, `cable:`, `bundle:`, `tie:` and `u:` keys |
| `rack/view/face.js` | `configuredFace`: one device face as configured, its swaps seated and its fields painted, read through the document it is given and the `distAt` it is given; `loadSkin`, `components`, `earPlanFor` and `zeroUModuleEnds`, each read through a `distAt` too |
| `rack/view/faces.js` | `faceUrl(distAt, ref, config, view)`: the URL of the file that draws a face, from the device's `configs.json` |
| `rack/view/ear-holes.js` | `earHoles(lo, hi)`: the rail holes an ear over a span is screwed at |
| `rack/view/settable.js` | what a rack entry is set to and shows: `paints`, `paintMaps`, and `paintFace`, which paints a lamp, a digit or a display into a drawing |
| `rack/view/dom.js` | `dom(document)`: the element builders (`el`, `svgEl`, `importDrawingNode`) bound to a document; `svgY` |

`distAt` is the library a view draws from: a function from a path in the build
(`components.json`, `<device>.configs.json`, a face file, `components/<skin>.svg`)
to its URL. `flatDist(base)` from `@portrayal/kit/dist` makes one for a build
directory, `packageDist()` for the npm packages, and `layeredDist([...])` for
several builds read as one library. It has no default, and a view keeps nothing
about a library outside the function it was given: two views of two libraries on
one page each read their own. Make one `distAt` per library and pass it to every
view of that library, as the views that share it share what was read from it. The
loaders in this README that name this option `dist` take a string, a function or
a list; the view's `distAt` takes a function only.

### Heights, spans and half units

A position (`ru` on an item) is a whole unit or a half, counted bottom-up
from 1: 12 is the bottom of U12 and 12.5 its middle. `rack/fit.js` owns what
follows from one, and no other module computes it:

| name | answers |
|---|---|
| `unitsOf(chassis)` | the height of a device in units, in halves: its stated `ru` rounded up to the next half, never under 0.5, and 1 when it states none |
| `spanOf(item, chassisOf)` | `[lo, hi)`: the units an item fills, half-open, so a 1.5U item at U1 is `[1, 2.5)` |
| `itemBox(rack, item, chassisOf)` | `{y0, y1, h, lo, hi}` in mm above the bottom of the rails: the body, centred in its span, and the edges of the span. A drawing stands a body here |
| `spanText(frame, item, chassisOf)` | the span in words: "U13", "U13-U14", "the lower half of U7", "U13 to the lower half of U14" |
| `heightOf(chassisOf)`, `itemsWithU(rack, chassisOf)` | as before, and now 0.5 for a half-unit device |

`rack/model.js` has `positionOf(frame, ru, units)`, the lowest-numbered half
unit an item fills as the frame counts (what NetBox calls a position), and
`uText(frame, ru, units)`, the same as "U12.5". `rack/queries.js` `freeUs`
returns half positions for a device that may start on one. `rack/rails.js`
has `holesIn(lo, hi)`, the rail holes an ear between two heights can use,
for a page that draws ears.

`setbackOf(rack, item, chassisOf)` is how far a faceplate stands behind its
rail in mm: the item's own `setback`, else the default ear position the
catalogue gives the device, else the frame's `setback`, else 0. A drawing
moves a body back by it; fit and the routes already do. `frameNotices(rack,
chassisOf)` gives a sentence for each key the kit keeps and does not yet act
on (a rail width that is not 19 in, a zero-U `channel`, an item held by
another), which the editor hands on as findings when a document is loaded.
`firstU(frame)` in `rack/model.js` is the number of the first unit (`startU`,
1 when absent); `uLabel` and `positionOf` count from it.

`rack/catalog.js` `loadSlots` keeps the `pdu-class` of each device it reads,
and `configFacts(slots, cfg)` gives what a rack entry is checked against for
the configuration it names: what the device meters (`meteringOf`), the
`states` each placed part can be set to, the `slots` it offers a hanging
part and the `mountPoints` it hangs by, as its `configs.json` states them.

`span`, the closed whole-unit pair `[ru, ru + u - 1]`, is gone: it cannot say
half a unit. Use `spanOf`, and read its second number as the top edge.

An item may be rolled in its face (`roll`: 90, 180 or 270 degrees clockwise
as seen from the face it is on; `rollOf(item)` in `rack/model.js`).
`itemUnits(item, chassisOf)` is its height in units as mounted, which is
what `spanOf`, `itemBox`, `heightOf` and `itemsWithU` use: rolled a quarter
turn it is the width of the device in whole units, and `itemBox` then also
gives `w`, the height of the device, lying across the opening.
`facePoint(rack, item, {x, y, view}, chassisOf)` turns a point of a face as
drawn (mm from its left edge and down from its top) into the rack, through
`face`, `turned` and `roll`; `rollPoint(rack, item, {x, y}, chassisOf)` turns
a rack point of the upright item to where it is as mounted. A routing
context (`portX`, `portY`, `guidesOf`) gives its points for the upright
item, and the kit turns them, so a page that rolls them itself turns them
twice. `isQuarter(item)` says an item is an outline to a route.

`rack/states.js` reads what an entry is set to against the facts of its
device (`configFacts`): `statesFor(entry, facts)` is the `{path: state}` map
to hand a drawing, holding only what each part declares and carried from an
outlet to its lamps when `facts.bindings` gives them; `readingsFor(entry,
facts)` is `{source, at, badges}`, or null; `stateNotices(rack, ctx)` names
what is kept and not applied. `rack/zero-u.js` has `fitsHang(rack, entry,
ctx)`, where a part hung on brackets stands or why it cannot,
`hangNotices(rack, ctx)` and `bracketPositions(rack, {ref, cfg, ru}, ctx)`.
A page calls the two notice functions once it has loaded the parts lists
(`loadSlots`); the editor cannot, since it holds none.

A cable's lengths are named in `rack/route.js`: `needOf(path, cable,
stock)`, `shortTolerance(cable, stock)`, `spareOf(rack, cable, ctx, path)` (need,
stock, spare, end play and what is to store, in metres, or null without a
path) and `stockLength(need, {values})`. `rack/slack.js` resolves a cable's
`slack` list against its route: `slackOf` (each entry with its metres and
whether the cable can store there), `storedText` (the words of the list),
`slackFindings`, `spareLine` (one line for a rack) and `spareExports`, which
is what `cableScheduleRows` takes as `spare` to fill its `spare` and `stored`
columns. It returns no geometry: spare is listed, not drawn.

`straps(rack, bundle, ctx)` in `rack/bundles.js` gives each strap its `kind`
(`spacing`, `breakout` or `anchor`) and its `width_mm`, with `kinds` and
`widths`, the count of each; `count` is all of them, and the spacing straps
alone are `kinds.spacing`. An anchor names its tray and the index of its tie
slot. `anchorsOf(rack, ctx)` lists
every tie slot a strap is at, rack-wide, with the bundles and cables tied
there, and `strapTotals(rack, ctx)` is what the rack buys. The stock widths
(`STRAP_WIDTHS_MM`: 12, 19 and 25 mm) and the clearance a strap keeps from a
peel point are estimates, with no maker's sheet held: 19 mm is the strap, 25
for a pack 25 mm across or more, and an anchor is no wider than its tie slot
is long. `straps()` also returns `notes`, a sentence for each tie slot no
strap goes through. A page draws a
band at each slot of `anchorsOf`, and hands the list to `strapBomRows(bundles,
{anchors})` so that single cables count.

A bundle whose stored trunk is one waypoint, with two or more cables, is a
**tie**: the cables share that point and nothing else, so it has no length and
is held by one strap round the pack there. `straps()` gives that strap the
`kind` `tie`, counted in `kinds.tie`, a key only a tie has; it is as wide as any
other strap (19 mm, or 25 mm for a pack 25 mm across or more). It is there when
two or more members ride the tie; with fewer there is no strap, and `notes`
says so. `strapTotals(rack, ctx)` adds the strap to `total` and gives `tie`,
how many there are, when there is one. `trunkLength` returns `{metres: 0, tie:
true}` for a tie, which is not a length of 0 m.

The exports take what the routes know from the page. `cableScheduleRows`
fills `spare` and `stored` from `{spare: spareExports(rack, ctx)}` and its
last column, `straps`, from `{straps: strapTexts(rack, ctx)}`, a Map of
cable id to the tray, the face and the tie slots a single cable is strapped
at. `cableBomNotes(rack, ends, {spare})` adds the one line that totals the
spare, and `drawioCables(rack, {spare, ...})` gives each cable with a
length its `spare`, which `kit/drawio.js` writes after the length in the
edge label. `deviceImportRows({statesOf, ...})` writes what is set off in
the comment of each row, when `statesOf(entry)` answers `statesFor` for it.
`namesOf(entry)` beside it answers `configFacts(...).names`, so an outlet is
named as the device-type export names it (A2, not outlet-a2).
`rollNote(item)` is the sentence of a rolled item and `offNote(states,
names)` the line of what is off; `hungText(rack, entry, chassisOf)` in `rack/zero-u.js`
is where a part hung on brackets is, as an export words it.

`cable.lay` pins how a cable lies in a pathway (`lay` on the cable), and
`layFaceOf(cable, {item, via})` in `rack/route.js` is the face the file pins
on a tray, which a route reads before `ctx.trayFaceOf`.

`holderOf(item)` in `rack/model.js` is the id of the item that holds one on
a shelf or a rail (`heldBy`), or null, and `isHeld(item, chassisOf)` in
`rack/fit.js` says whether a held item is one the kit does not check: a page
draws such an item on its host, and not in a unit of its own.

Of the names these modules export, a page draws and calls with: `unitsOf`,
`itemUnits`, `spanOf`, `itemBox`, `spanText`, `setbackOf`, `facePoint`,
`isQuarter`, `isHeld`, `frameNotices` (`rack/fit.js`); `positionOf`,
`uText`, `firstU`, `rollOf`, `ROLLS`, `holderOf` (`rack/model.js`);
`holesIn` (`rack/rails.js`); `freeUs` (`rack/queries.js`); `needOf`,
`shortTolerance`, `spareOf`, `stockLength`, `END_PLAY_M`, `BREAK_TOL_M`,
`UNPLACED_WARN_M`, `layFaceOf` (`rack/route.js`); `slackOf`, `storedText`,
`slackFindings`, `spareLine`, `spareBomLine`, `spareExports`
(`rack/slack.js`); `rollNote`, `offNote` (`rack/export-data.js`);
`hungText` (`rack/zero-u.js`); `strapTexts`, `strapKinds`,
`anchorsOf`, `strapTotals`, `STRAP_WIDTHS_MM`, `BREAKOUT_MM`,
`BREAKOUT_MERGE_MM`, `BREAKOUT_GROUP_MM`, `BREAKOUT_TWO_MM` (`rack/bundles.js`); `configFacts`,
`meteringOf` (`rack/catalog.js`); `statesFor`, `readingsFor`, `stateNotices`
(`rack/states.js`); `bracketPositions`, `hangNotices` (`rack/zero-u.js`).
`facePoint` is the one a drawing calls for a point of a face; `rollPoint`,
which it goes through, is the kit's own.

Every other name added with rack file version 4 is the kit's own, shared
between its files, and may change without notice: `spansMeet`, `anchorY`,
`laneY`, `neighbours`, `unitsText`, `hostUnits`, `unitOn`, `hostedRu`,
`fillOf`, `overlapNotices`, `fitsDepth`, `reachOf`, `centreX`, `rollPoint`,
`heldBy`, `uncheckedText`, `unheldText`, `bothText`, `zeroUExtent` and
`notBracket` in `rack/fit.js`; `stateRefusal` in `rack/states.js`;
`fitsHang`, `hangingOn` and `HANG_TOL_MM` in `rack/zero-u.js`; `STRAP_BASE_MM`,
`STRAP_WIDE_MM`, `WIDE_PACK_MM`, `STRAP_CLEAR_MM` and `widthCounts` in
`rack/bundles.js`; `toMetres`
and `slackValues` in `rack/route.js`; `trayRefusal`, `trayText`, `mText`
and `FORMS` in `rack/slack.js`; `SLACK_FORMS` in `rack/model.js`; `isPosition`,
`HOLE_STYLES`, `railWidth`, `RAIL_WIDTH_IN`, `holdersOf` and `usableReadings`
in `rack/model.js`; `HOLE_EDGE` in `rack/rails.js`; `NO_HOSTS` in
`rack/commands.js`; `NETBOX_RACK_WIDTHS` in `rack/export-data.js`, since a
page offers no choice of width.

### Where this came from

`kit/rack/` was moved here from `roc-ops/portrayal-site`, where it was
`site/rack/`, at that repository's commit `d1a1aa8e`. This repository is now the source of
truth: edit these modules here. portrayal-site vendors
`kit/rack/*.js` read-only, and its contract check refuses a copy that has
drifted. The rules these modules follow are stated in their own comments,
and the rack file format in [`docs/format-stability.md`](../docs/format-stability.md)
and `schemas/v3/rack.schema.json`.

### The catalogue

`rack.json` is written by the build beside `devices.json`. For every device it
holds the rack units, the depth and height, how it mounts, whether its body is
sheet, the cable capacity its vendor states (with the kind of cable counted,
`capacity.media`, where a source names it), the ids a route can pass
through, and its `kind`: a plain word for what it is (`switch`, `patch panel`,
`cable manager`, ...) that `catalog(devices, { kind })` filters by. `kind` is
advisory and its words may be refined. `loadCatalog(dist)` takes what the other loaders take: a base URL, or
a function from a path in the build to its URL. It therefore works with
`flatDist` over a build directory, and with `packageDist`, which serves
`rack.json` from `@portrayal/index` (a device that is itself named `rack` would
collide with it there). `packageDist` needs an `@portrayal/index` release that
contains `rack.json`; an earlier one has none, and the load fails.

```js
import { loadCatalog } from '@portrayal/kit/rack/catalog';
import { newDoc, withItem } from '@portrayal/kit/rack/model';
import { placement } from '@portrayal/kit/rack/managers';
import { withCable } from '@portrayal/kit/rack/cable-rules';
import { resolveRoute, routedLength } from '@portrayal/kit/rack/route';
import { bomRows, cableScheduleRows } from '@portrayal/kit/rack/export-data';

const catalog = await loadCatalog('/portrayal/dist');   // or await packageDist(), or a flatDist()
const { chassisOf } = catalog;

let rack = newDoc().racks[0];
const lower = withItem(rack, { ref: 'as7726-32x', cfg: 'ac-f2b', ru: 10, label: 'leaf-1' });
const upper = withItem(lower.rack, { ref: 'as7726-32x', cfg: 'ac-f2b', ru: 20, label: 'leaf-2' });

// A cable manager put where a device is lands on it.
const where = placement(upper.rack, { face: 'front', ru: 10 }, chassisOf);
const manager = withItem(upper.rack, { ref: 'fhd-cmp5dr', cfg: 'base', ...where, label: 'mgr-1' });

const cabled = withCable(manager.rack, {
  a: { item: lower.item.id, path: 'port-1', view: 'front' },
  b: { item: upper.item.id, path: 'port-2', view: 'front' },
  media: 'cat6a',
});
rack = cabled.rack;

// A ctx comes from the drawings: the guides on each part and the x of each
// port, in mm from the rack's centre line. A plain one is enough for lanes.
const ctx = { chassisOf, guidesOf: () => [], portX: () => -100 };
const route = resolveRoute(rack, cabled.cable, ctx);
const length = routedLength(rack, cabled.cable, ctx);   // { measured, value }, in metres

const devices = rack.items.filter(i => chassisOf(i.ref)?.mount !== 'rack-face')
  .map(i => ({ ref: i.ref, cfg: i.cfg, ...catalog.devices[i.ref] }));
const bom = bomRows({ devices, frame: rack.frame, railUs: [1, 1] });
const schedule = cableScheduleRows(rack);
// With the routes, each bundle's length, straps, size and bend:
// const bundles = bundleExports(rack, { route: ctx });
// cableScheduleRows(rack, ends, items, routes, { bundles }); strapBomRows(bundles)
```

`loadCatalog` reads through `fetch` and `location`, which a browser has and plain
node does not. In node, build the same lookup from the file:

```js
import { readFileSync } from 'node:fs';
import { chassisLookup, catalogEntries } from '@portrayal/kit/rack/catalog';

const { devices } = JSON.parse(readFileSync('rack.json', 'utf8'));
const chassisOf = chassisLookup(devices);
const entries = catalogEntries(devices);
```

The rest of the example takes `chassisOf` and `devices` from either.

`resolveRoute` returns the waypoints a cable follows (`waypoints`), any stored
ones that no longer stand for anything (`gone`), and whether the route is the
automatic one (`auto`). `routedLength` is that route, measured, with the
nearest stock length above it.

A cable passes through a D-ring along the ring's `run`, not to a point inside
it: `routePath(rack, cable, ctx)` is the path every measure reads, each ring
expanded to the point where the cable enters it and the point where it leaves,
half the ring's `depth` (`RING_DEPTH`, 10 mm, estimated, when the ring states
none) either side of its centre. A route that would enter and leave a ring by
one face is not drawn through it; `ringFindings(rack, ctx)` reports it, and
neither `fill` nor `capacityOver` counts it there; since 0.12.0, not when the
ring stands right past the nearer of its neighbours and that neighbour is a
port (its near face within the ring's depth plus the cable's diameter of it,
the diameter capped at the depth): the cable only reaches in to be held, passes
(`held: true` on the path's ring) and is counted, with no finding. `routePath` decides each
ring once; `ringMarks(rack, cable, ctx)` gives those decisions, one per
waypoint, and `routed2d` and `routePoints3d` take them as an optional last
argument, so the drawings pass through each ring straight and the way it was
measured. A mark's `sense` is along the rack's axes (x right as seen from the
front, y up); a drawing whose axis runs the other way turns it with
`orientMarks(marks, flip)`: a front elevation flips y (`{ y: -1 }`), the
mirrored rear pane flips x and y (`{ x: -1, y: -1 }`), and the 3D scene passes
its marks unchanged. `reverseMarks` is for a path drawn from its other end.
**Routed lengths changed in 0.5.0**: each ring adds up to its depth, and the
automatic route no longer takes a ring behind the port, which could shorten a
length by up to 100 mm. A rack's stored `routed` lengths are re-measured the
next time a page measures them (`lengths.routed`).

Every body in the rack is solid to a route (`rack/solids.js`, #949). A box
device is its envelope; a part whose rack.json entry carries `solids` (a
sheet part's plates, a vertical duct's walls and back) is those boxes, each
with the pass-throughs that cut it as `holes`; a sheet part, or a zero-U part
that carries a lane, without them is open. A cable crosses a body only through a ring, a duct's finger
gap, or a pass-through whose smaller side fits its diameter
(`ctx.diameterOf(cable)` when given, else its media's). Where a straight leg
would cross one, `routePath` adds detour points (`at: 'detour'`): over the
body's near edge (a tray's front edge first), else round its end, else by a
side lane, going round a second body the same way when a detour meets one.
They count in the length and are never stored; `path.detours` lists them. A
zero-U part that stands in the gutter and carries no lane (a zero-U PDU)
moves the lane beside its upright outboard of it, where it stands
(`laneXAt`), and a zero-U part is gone round on its back, the side facing
into the rack, before its outward face. A leg the rules
cannot clear is left as drawn, and `path.crossings` and
`bodyFindings(rack, ctx, nameOf)` report it as `crosses-body`, with a
sentence. It warns and never refuses. `inspect` of a cable gives them as
`route.crosses`, `describe` adds a `Findings:` line when a route context is
given, and `cableScheduleRows(..., { bodies })` writes each sentence into its
cable's notes. **Routed lengths change in 0.11.0** wherever a detour is added,
and beside a zero-U PDU. Most of the change is a cable from a port on a
device's far panel: it now goes round its own device to the lane instead of
through it. On a two-post rack, where every rear port is the depth of its
device behind the one rail plane, that is most rear routes; on a four-post,
few.

The automatic route (`autoRoute`) runs a patch whose two ends leave through
one manager along it, port to port, through the rings whose centres lie
between the two ports, in order from end a, and never out to a gutter and
back. With no ring between, it goes through the ring nearest the middle of the
two ports (end a's side of two as near), the nearest one it passes through
when one does, so it is never direct; a cord that can pass none is reported
by `ringFindings`. A manager with no ring along its run, but a duct, runs it
in the duct. Any
other route takes a gutter chosen from both ends: the side both ports stand
on, or, when they stand on opposite sides of the centre line, the side whose
path (`routePath`, detours included) is the shorter, end a's on a tie or
when a port is not found. The side is decided once per rack, route context
and cable, so a page must not change a route context in place: build a new
one when what it reads changes. **Routed lengths change in 0.12.0** wherever the
two ends share a manager or stand on opposite sides; every change found so
far is shorter.

A cable leaves the far end of its plug, not the port face (#960). Since
0.13.0 each path starts and ends at the plug's **reach point**: the port's
point moved out of the face it is seen from (+z at the front, -z at the
rear) by the plug's reach, a point `at: 'reach'` with its `end`. The reach is
`ctx.plugReachOf(end, cable)` in mm when the page gives a number of 0 or more
(the far end of the plug seated there, an optic's standing-out included: the
`z` of relief.js `cablePoints`); else `PLUG_REACH` by media, the cable's own
plug and boot as the library models them: 27.6 for LC fibre, 39.4 for copper
(and a cable with no media; it assumes the boot abuts the plug, so it may err
long by a few mm), 64.8 for a DAC or an AOC. The first and last legs,
their detours included, run from there, so a cord that has to clear its plug
before it can turn round a tray's front edge is measured that way, and a
drawing that starts its tube at the reach point finds nothing more to go
round. The plug was always along the first leg; the reach turns that leg
into a dog-leg rather than adding the plug again. **Routed lengths change in
0.13.0** on every routed cable, almost all longer: by what the dog-leg out of each plug adds,
and by far more where the reach puts a leg over a tray floor.

**A DAC's or an AOC's plug is rigid (#985).** `PLUG_SPLIT`, beside
`PLUG_REACH`, gives a media's reach as a rigid length and a boot length;
only a DAC and an AOC are split (all 64.8 rigid, Amphenol C-NDAAFR-0099: 45
MIN required to bend, boot included), and LC, copper and power are `null`,
"not split yet", and measured whole as before. The reach point of a rigid
plug has `rigid_mm`, and `cornersOf` takes the leg into the first corner
from where the rigid part ends, so a turn at the reach point has no room and
the cable runs on to a lead point before it turns. A reach the page gives as
a number is measured whole as before. **Routed lengths, stock sizes and bend
findings change for DAC and AOC cords** at the next measure.

A routed length is the path plus an **end allowance** at each end, by the
cable's media (#962, docs/cable-lay-design.md section 1.6).
`END_ALLOWANCE_BY_MEDIA` is the sourced table, in metres an end (its name
since 0.18.0; no figure changed): only what is physically there and not in
the path, the part of the plug inside the port and half the maker's short
tolerance. It is 0.0131 for LC fibre, 0.0345 for copper and a cable
with no media, 0.025 for a DAC and 0.0524 for an AOC. Service loops and
dressing slack are explicit slack held in a tray, never part of the table.
Four of its inputs are estimates, not maker's figures (the LC and RJ45 plug
depths, the AOC's tip-to-tip reading and the copper tolerance), and section
1.6 lists them.
Until a tray can hold slack (#949 step 4) the kit adds a **temporary
dressing allowance** of 0.1 m an end on top, for every media. It has no
maker's source, it is not exported, and it goes when step 4 lands.
`endAllowance(cable)` is the two together, what a length adds an end
(0.1131, 0.1345, 0.125 and 0.1524), and `routePath` returns it as
`allowance`, which `pathLength` adds. **Routed lengths change in 0.16.0** on
every routed cable, where it was 0.15 m an end (`END_ALLOWANCE_M`, gone):
73.8 mm shorter for LC fibre, 31 for copper, 50 for a DAC, and 4.8 mm
longer for an AOC.

A cable rests on what holds it up (#949 step 3, docs/cable-lay-design.md
sections 2 and 3). A tray is a pathway with a floor: rack.json lists each
device's `trays` (its floor, the height of its top, its plate, its tie slots
and the openings of the rings standing on it), `solidsOf`'s sibling
`traysOf(rack, ctx)` places them, and a route names one by its id as it names
a ring (`{item, via: 'tray'}`; `pathwaysOf` and the `cable.route` refusal list
them). Since 0.14.0 a ring on a tray holds the cable on its sill, the cable's
radius above the opening's lowest inside edge, at the side of the opening
nearer the rail; a tray waypoint lays the cable along the floor at its radius
between its neighbours, or, where the page pins the held face
(`ctx.trayFaceOf(cable, {item, via})` returns `top` or `underside`, named in
the frame of the part, and the tray has tie slots along the stretch),
strapped under the plate at the plate less its radius, sagging between two
straps no lower than the strap line. Every other leg that is not held is a
**free span**: it hangs by the catenary the 3D drawing uses, scaled by the
`DRAPE` of its family (fibre and AOC 1, twisted pair, USB and console 0.5, DAC, power, ground and stack 0.35)
and no tighter than its installed bend radius over its drape
(`ctx.bendOf(cable)` when given, else its media's; the family is its type's
when the page gives the cable types lookup as `ctx.typeOf`, else its
media's), and where it would pass
below a surface (a tray's floor, the top of any body) it drops onto it in two
bends of that radius and lies there. A leg into or out of a detour, a
lane's run along the frame, a plug and a ring's inside are not free spans,
and a sag that would carry the cable into a body is not laid. The new points
are `at: 'tray'` and `at: 'rest'`, and `path.rests` (and `inspect`'s
`route.rests`) lists what the cable lies on. **Routed lengths change in
0.14.0** on every routed cable through a ring on a tray, which now rests
lower and further out (a cord from the device below a lacer goes round its
front edge to reach it), and on every cable with a free span, by its hang.

A ring is solid round its opening (#968, docs/cable-lay-design.md section
3.3). Where a ring's contract says what of its loop is solid (`wall`,
`height`, `slit`, with `sill`, `depth` and `aperture.at`), rack.json's
`solids` carry its legs, its bar, its seat and, over a slit, its hook, named
`ring/<id>/<part>` (`rear-leg`, `front-leg`, `hook`, `bar`, `seat`), and
`solidsOf` places them with the other solids. A cable passes a ring close by
on purpose, so `legCrossings` and `detour` meet a ring's part with the
cable's tube, the part grown by its radius; so is a zero-U part (a PDU
standing in the gutter), whose corner a leg to the lane beside it passes close
by, so that no leg runs across its outlet face. Every other body is met by its
centre line. Since 0.15.0 every pass through a ring whose opening is
placed starts and ends at an **approach point** on the run outside the ring's
band, the cable's radius and `CLEAR` past it, at the opening's height and
across position (`at: 'approach'`); a detour or a leg from behind or below
ends there, so the cable enters through the opening, and a ring the route
would double back at is gone to as far as that point. `bodyFindings` names a
ring's part ("c9 passes through CM-01 ring 3 front leg ...: route it into the
ring along its run, through its opening."). **Routed lengths change in
0.15.0** on every routed cable through a ring on a tray, and beside a zero-U
PDU. On the reference rack of #949 they grow 2 to 38 mm. On generated racks
they move by up to about a tenth of a metre either way, and the figures
depend on the layout: one sample of 3,120 cables (one layout and seed) gave
89 mm shorter to 131 mm longer, median 10 mm longer, 67 stock sizes up and
67 down; an independent sample of 3,962 cables gave 94 mm shorter to 94 mm
longer, median 4.5 mm longer, 67 up and 27 down. A route is longer where a cable
now goes over a ring to its approach point, or round a PDU it grazed, and
shorter where a detour that went round a tray's
front edge to a ring's face can end at the approach point by a shorter way.

A path leaves every turn room for its cable's bend radius (#973,
docs/cable-lay-design.md section 3.4). The path is the cable, so its corners
are its bends, and since 0.17.0 `routePath` places its points for the
cable's own installed bend radius (`ctx.bendOf(cable)`, else its media's),
judged by `cornersOf(points, {share: 'need'})` from
`@portrayal/kit/rack/route-path`: the room a corner's legs leave it, a leg
between two corners shared by what each turn uses of it (`cornersOf(points)`
alone shares it by halves, as the bundle check does, and
`@portrayal/kit/rack/bundles` still exports it). Where the route turns onto
a ring's run its **approach point** stands the bend radius from the band,
not the cable's radius and `CLEAR`; a cable whose port stands behind that
point is led square to it through a **lead point** (`at: 'lead'`, with the
ring's `item` and `via`), and one whose first turn needs more leg than its
plug gives runs on straight out of it to a lead point with its `end`. A
detour's planes stand two bend radii from each end (`detour`'s new `room`
option), and a free span is sampled evenly along its arc and hangs only as
deep as the corners beside it have room for, so `at: 'rest'` points are
fewer and further apart. What the kit's rules find no room for is still routed,
and is said: the path's `bends` lists each corner short of the radius, `{
kind: 'tight-bend', cable, point, between: [from, to], at: [x, y, z],
angle_deg, legs_mm, room_mm, need_mm, short_mm }`, and `bendFindings(rack,
ctx, nameOf)` gives them rack-wide with a sentence, as `bodyFindings` does
for crossings: where ("c9 turns 129.7 degrees between its port on LEAF-B and
CM-01 ring 3") and by how much ("with room for a 19.2 mm bend; the cable
(aoc) needs 30 mm, 10.8 mm short."). A page that draws the kit's points can show them as they are.
`inspect` of a cable carries them as `route.bends`, `describe` counts the
cables that have one on its `Findings:` line and names the worst, and
`cableScheduleRows(..., { bends })` writes one sentence into each such
cable's notes; `layNotes(rack, { bends, covers })` gives the same as one line
a cable, for a file with no row for one. Corners at one point, to a tenth of
a millimetre, are one finding.

**Next release: a cable's `media` has three more values, `stack`, `usb` and `console`.** `MEDIA` in
`cable-rules.js` lists thirteen, each with a label (`MEDIA_LABELS`), a kind (`mediaKind`: its family
is its own word) and a row in `PLUG_REACH`, `PLUG_SPLIT`, `END_ALLOWANCE_BY_MEDIA`, `DIAMETERS`
(`route.js`), `FAMILY`, `BEND` and, by family, `DRAPE` (`resting.js`), and `COLORS`
(`cable-geometry.js`: orange, purple, pink). Every figure of the three, and `ground`'s in the
resting tables, is an estimate that the cable types table says is one. `connectorOf` takes a `role`:
an end whose role is `console` is a console end whatever its connector, else a USB receptacle
(`usb-a`, `micro-usb-b`, `mini-usb-b`, `usb-c`) is a USB end and the `flexstack`, `stackwise-480`
and `ex4200-vcp` interfaces are stack ends; the `stackpower`, `cisco-rps2300` and `ex3300-rps`
interfaces are `power`. The kit's own readers pass the `role` (`seatedPort` for a port of a module
in a bay, `zeroUEnds` for the ports of a module in a bay of a part beside the rack); a page that
reads a port passes it too, and a console port a reader does not pass it for reads as its connector.
`proposeMedia` offers the new media for ends of their family, and a mismatch
names a family as `stacking`, `USB` or `console`. **A reader that does not know a media keeps it.**
The DCIM cables file writes `CABLE_TYPE` for the three as a blank (`CABLE_TYPE_NOTES` records that the
choices of the two tools were not read); a cable of one is in the file with its type blank. `cable-types.json` (table version 1.2.0) gains the DC feed, ground-wire, stack, USB,
console, RPS, StackPower and FlexStack types, and the keys `dc`, `conductors`, `ampacity-a`,
`ampacity-sources`, `sources` and `note`.

**Next release: a DC port is a cable end.** A part that takes or hands on DC states its DC ports
(`dc-ports` in `components.json` and in each configuration of `<device>.configs.json`,
`docs/format-stability.md`, "DC ports"), and the kit lands a feed on the port, not on a screw.
`dcPortsOf(item, ctx)` (`ports.js`) lists the ports of a rack item, in natural order of path, `[]`
without the catalogue: a part placed on the device from the item's configuration (the placement's
`dc` override is already applied there), and a part in a bay, at any depth, from the component the
item's swaps, configuration and bay default seat there, its `path` and each pole's slot joined under
`<bay>/module`. The configuration's own entry for a bay is not read, since a swap may seat another
part. An entry is `{id, path, part, ref, direction, voltage, rating-a, awg, side, kind, view, lands,
connector, poles: [{role, path, stand-in?}]}`:
- **`kind`** is `slots` when every pole's slot is a connector slot (a screw, a stud, a stud pair)
  and `points` when none is and the part is itself the connector slot its contacts belong to (the
  P40, a header, the barrel jack; `connector` is that slot's path). A port that is neither is left
  out. **`view`** is the panel its poles' slots (or its connector) are on, among the panels the
  item's configuration shows; poles on two panels, or a panel the catalogue does not say, give
  `null`, and the port is neither offered nor landed. **`lands`** is true when every pole's slot
  (slots) or the connector (points) takes a cable end. Nothing is inferred.
- **An address.** A port is `<part path>/<port id>` and a single conductor is its pole's slot:
  `psu-0/module/input` and `psu-0/module/terminal-48v`; `output-a1/output` for the P40 receptacle
  `output-a1`. A contact of a points port (`output-a1/wire-1`) is no end: it is loose with "`output-a1/wire-1`
  is a contact of `output-a1`, whose connector takes `<plug>`; give the path `output-a1/output`", and
  `cable.add` refuses it with that sentence. A port named on the panel it is not on is loose with "`<port path>`
  is on the `rear` panel; give view "rear"".
- **What the end is.** `seatedPort`, `ownSlot` and `settleEnds` land an end at a port path with
  `family: power`, `mode: dc`, `role` `inlet` (an input) or `outlet` (an output), a `plug` (the one
  plug every pole takes, else `null`), a `connector` for a person ("input, RTN / BATT, -48 V, 18 A,
  side A"), and `dc`: `{path, end, kind, connector, direction, voltage, rating-a, awg, side, poles:
  [{role, path, plug, stand-in?}]}`. `end` is `port`, `pole` (with `pole`, the pole's index from 0,
  and its `role`) or `connector`. Each pole takes the plug its own slot derives (`endPlug`: a ring lug
  on a screw, a two-hole lug on a stud pair) or, on a points port, the connector's; a `plug` the end
  states is read for every pole that takes it, and a pole that does not adds `endPlug`'s note.
  `plugSeats(path, slots, swaps, {dc})` seats each pole's plug on its slot, or the connector's on the
  connector, for an end at a port path.
- **One cable per port.** `portFree` and `canCable` take `dc`, a reader from `dcReader(rack, ctx)`
  (`end -> {key, pole, name}` for an end on a DC port, pole or connector, else `null`; `null` without
  the catalogue). With it a port, each of its poles and its connector are one place: a cable on the
  port takes every pole, a cable on one pole makes the port partly used and a feed to it is refused as
  taken ("already has a cable (c1 on its RTN pole)"), two single-conductor runs to two poles of one
  port are both accepted, and a cable from a port to one of its own poles is refused. Without `dc`
  both answer as they did. `cable.add` and `cable.update` pass it.
- **Free ports.** `freePorts` lists a free DC port as one row on its panel: `{path, view, label,
  media: null, speed: null, kind: 'power', connector, plug, dc: {direction, voltage, rating-a, awg,
  side, poles: [{role, path, plug}]}}`, and its pole slots and a points port's connector slot are not
  rows of their own. A port is free when no cable is on it, on a pole or on its connector. A partly
  used port is no row, and each pole no cable is on is a row for a single conductor, with `dc.pole`:
  `{port, role}`. A DC row never has `of` or `first`, `kinds: ['data']` leaves it out, and `type`
  (a coupler) never matches it. `slotEnds` lists the same ports. The panel is any of `front`, `rear`,
  `left`, `right`, `top` and `bottom`: the last four offer power, ground and DC ends only (a slot end
  where `portsOf` reads it there or the catalogue says what it is), after the front and the rear and in
  that order, and a cable end is still given on the front or the rear only.
- **`configFacts(slots, cfg).dcPorts`** is the configuration's `dc-ports`, and is absent for a
  configuration that states none.

**What an end saved before a part states a DC port reads as.** Nothing a rack file holds is
rewritten, and no key is added; an end keeps the path it was saved with. (1) An end on a screw or a
stud (`<terminal>/lug-1`, saved by the first-free-screw rule) is an end on that pole: a feed of one
conductor. It lands as it did and gains `dc` with `end: 'pole'`, and its port is partly used. (2) An
end on the slot of a pluggable DC connector (`output-a1`) is the part's one DC port on that
connector's contacts: it lands as it did, carries that port's facts (`end: 'connector'`) and shares
its occupancy. Where the part states no DC port, or several on those contacts, it is a plain slot with
no `dc`. (3) An end on the path of a terminal that is no slot stays loose, and for a part whose poles
are under it the reason names the port path to give instead of the first free screw. **A part that
states no DC port is read exactly as before**, and the DC ports of a part beside the rack
(`zeroUEnds`) are not read yet. A port path is not an element of a drawing: `cableEndPaths` gives
a page the pole slots it always did and no port path.

**Next release: the far end of an adapter of a rear-mounted panel** (`docs/cable-lay-design.md`,
section 1.8). A holder in a drawer has an end on its face and an end on its back for each adapter,
and no drawing places the back. It stands where the other end of the same adapter does
(`twinEnd(item, end, ctx)` in `rack/ports.js`, from the part's fibre map), so `portPoint` gives it a
point and the cable has a route, a length, a stock size and a spare. The routing context needs
`slotsOf` and `compByRef` for it, as a part beside the rack does; without them nothing changes.
- **`unreachedFindings(rack, ctx, nameOf)`** and **`unreachedFindingsOf(rack, cable, ctx, nameOf)`**
  give one `{ kind: 'end-unreachable', cable, ends: [{ end, item, path, view }], text }` a cable with an
  end the catalogue accepts as a port on the back of a part and nothing places: "This end cannot be
  reached: no drawing places port b01 of PNL-1." Not said of a loose end, a placed end or a front end.
  `inspect` carries it as `route.unreached`, and `describe` counts the cables on its `Findings:` line.
- **`cable.route`** stores a hand route as it always did and adds a `warning` finding when the leg
  to such an end comes from behind its panel (`approachWarnings` in `rack/route.js`). It never refuses.
- **Existing racks change** only where a cable has such an end: its automatic route, which found no
  path, now has one, and a length is worked out for it; a length already written is never touched.

**Next release: the checks of a DC feed.** A cable whose ends are DC ports or poles is checked end
to end (`docs/dc-power-design.md`, section 6). All of it is warnings and none refuses a cable, and
a cable with no DC end says and returns what it did.
- **Where they are said.** `dcFeedChecks(a, b, {type})` (`cable-rules.js`) reads the `dc` key of the
  two ends' info and returns `{warnings, notes}`. `mismatch(media, a, b, {type})` takes the type as
  an optional fourth argument and puts the warnings first, polarity first among them; called with
  three it says every sentence it said before and the checks that need no type. So `suggestMedia`,
  `inspect` of a cable and the DCIM cables file's findings say them with no other change. `inspect`
  reads the type from `ctx.cableTypes`, the cable types table (`loadCableTypes(dist).types`), when
  `ctx` gives it: the cable's own `type`, else the type its media names (`dcTypeOf`). A cable type
  the commands set is a later change; a rack file may already hold one, and it is read.
- **A warning is said only where both sides state what it reads.** What a check needs and an end does
  not state is a note, once, after the warnings, and these are all of them: a pole whose role is
  `unstated`, a port with `voltage: null`, and a cable with no DC feed type. `side: null` is a port
  that is no half of an A/B pair, and nothing is said of it. No role, rating or voltage is taken from
  a position, a colour or a name.
- **Polarity, by role.** Where both ends state a role for each pole the feed uses, the kit pairs
  poles by role, whatever order either end lists them in: BATT with BATT, RTN with RTN, through the
  registry's pairs (`DC_MATCHES`, the kit's copy of `spec/schemas/dc.yaml`, held to it by a test;
  `DC_ROLES` likewise). Two ends that list the same roles in a different order say nothing. "A is
  BATT where B is RTN: the feed is crossed." is said only when a cable lands pole by pole (both
  ends name a pole) and so joins two poles whose roles do not match, or when the sign rule fails:
  a pair `when: negative-voltage` (`batt` with `neg`, `rtn` with `pos`) holds only where the end
  whose pole is `neg` or `pos` states a negative nominal, is crossed where that nominal is
  positive, and is neither matched nor crossed where it states no voltage. A ground pole is
  compared with nothing.
- **The stand-in rule.** Where either side's roles are `unstated`, nothing is called crossed. A
  note says "Polarity of `<pole path>` is not stated; checked by position." once for each such pole.
- **The other checks,** in this order after polarity (the source is the end whose `direction` is
  `output`): voltage ("-48 V into a +24 V input."; "Source nominal -48 V is outside the load's -40.5
  to -57."; with no one source, the signs only; a port without a voltage: "`<port path>` states no
  voltage; the feed's voltage is not checked.", and with only a range: "states no nominal
  voltage"); conductors, only with a type that states them, a ground pole not counted ("A
  two-conductor feed to a three-pole port (end B)."; "14 AWG where the end takes 12 (end B)."; a cable
  with no such type: "The cable names no DC feed type; its conductors are not checked against the
  poles."); sides ("Feed A lands on a B terminal."); and the protector ("30 A breaker on a 40 A
  load."; "60 A breaker on a 14 AWG feed (ampacity 15 A, an estimate)."). Two outputs or two inputs
  is `mismatch`'s own sentence, said once, and AC against DC is as it was.
- **A and B kept to their sides, on a device.** `feedSides(rack, item, dcOf)` (`cable-rules.js`)
  finds an item with two or more DC input ports, each cabled to a DC output that states its side,
  all of one side: "Of the supplies of `<item>` with a cable, both are fed from side A." It counts
  only the supplies with a cable, and is quiet where any of them states no side. `sideFindings(rack, ctx)` (`queries.js`) lists them; `describe` counts them on its
  `Findings:` line, and `inspect` of the item carries one as `feed_side`
  `{side, ports, cables, text}` only when there is one.
- **The commands.** `cable.add` and `cable.update` say which DC port or pole an end landed on: "Added
  cable c1: end A on the DC port output-a1/output, end B on the BATT pole of psu-0/module/input.",
  and a moved end adds "End B is on the DC port psu-0/module/input." to its sentence. They return the
  cable's checks in `findings`, polarity first, each warning `{kind: 'warning', text}`, then the
  side finding the cable makes true, then each note `{kind: 'note', text}`. A cable with no DC end
  keeps its summary and returns the findings it did. `dcFactsReader(rack, ctx)` (`commands.js`) reads
  an end's DC facts from the catalogue alone, with no page. Neither command takes a `type`.
  `END.path` names a DC port and a pole.
- **A terminal the part draws as an element.** Where an end's last step under a bay is an element of
  the seated part (listed in `elements` of `components.json`, and composing no part of that name), and
  the part is of class `inlet`, `psu` or `power` and states no DC port, `looseReason` says
  "`<leaf>` is drawn on `<model>`, which declares no DC port" in place of "holds `<model>`, which has
  no port `<leaf>`" (`dcDrawnOnly` in `ports.js` reads the catalogue, `settleEnd` hands it on). The
  poles the part's provenance lists are not named: the kit does not read provenance. Every other
  loose sentence is unchanged.

**New in 0.51.0: the relief detail pass asks for each raster once.** `rasterKey` rewrites a face's
shared `<style>` and `<defs>` once and keys a node by that and its own art (`rasterKeyText` is the
whole-text rewrite; no two texts it tells apart share a key), and `svgCanvas` returns the kept raster instead of a copy: draw on
a copy (`rasterize`), never on it.

**Also in 0.50.0: a body piece carries a side drawing, and a fitted piece follows its field.**
A piece in `body.boxes` that `shows: [left|right|top|bottom]` is painted on that side with the patch
of the part's own `body-<side>.svg` it lies under (`pieceArtCrop` in `relief.js` gives the frames;
`components.json` publishes each drawing under `body.drawings` with its viewBox origin as `at`).
A piece with `when: {field: [options]}` is built only while the part's drawing shows a node for one
of those options (`pieceFitted`, `shownOptions`), so `setFields` on the part's path fits or removes
it, and the scene is rebuilt as for any field that shows a node. `svgCanvas` takes an optional
density, `pxmm`. A page that does neither changes nothing. `kit/component.html` opens one component
in the 3D viewer with camera presets and its choice fields.

A piece's `axis` and `shows` are in the part's own frame, so a piece in a bay that turns, mirrors or
tilts its occupant, or on a face drawn `flipLX` or `flipLY`, is built as the plain box it would have
been without either key (`pieceIsStraight`, which takes the face's `[flipLX, flipLY]` as a third
argument). A shown drawing's clear areas are cut away as on the kit's other canvas materials, its
crop is read under clamped wrapping, a drawing that will not load is reported once for the build, and
the standalone part view resolves every piece's art before it replaces the scene.

**New in 0.50.0: a card two slots wide** (docs/pcie-two-slot-bays-design.md). components.json gives a
part wider than one slot `slot-width` and a nested bay the siblings it can cover, `span`. A card
`n` slots wide seats only in a bay whose `span` names `n - 1` bays, and only while each of them holds
nothing; it is drawn in the box those bays make together (`spanBox`, which `bayTransform` now uses),
and the bay it covers is marked `data-covered-by` its bay on the face (`markSpan`). `spanWhy(path,
ref, {holds, comp})` gives the sentence a refusal says, and `coveredBy` the card's bay. `acceptSwaps`
refuses both claims on one pair and returns `why`, by key; the rack's `fit` says which bay to empty;
`slotTree` lists `covers` on the card's bay and `covered-by` on the covered one; and the explorer's
inspector disables a covered bay's select and a two-slot option over a full bay. **A rack file does
not change**: a two-slot card is a swap in its bay and `""` in the bay it covers, so an older kit
reads it, centres the card on its own bay and does not refuse a fill of the covered one.

**New in 0.49.0: the kit reads a list of dist roots, so an overlay library sits on top of Portrayal's own.**
`loadSlots([publicDist, overlayDist], refs)`, `loadCatalog([...])`, and `dist: [...]` for `createShell`
and `createViewer` take a list where they took one root (`kit/dist.js` `layeredDist` and `readIndex`);
`kit/index.html?overlay=<path>` loads one in the explorer. A later root adds devices and parts, and an id
in two roots is an error naming both, never a replacement. A single root works as before.

**New in 0.48.0: a passive panel in a bay of a module in the device's bay has an end on each panel.**
`seatedPort` answers for a holder seated in a drawer's slot (`drawer/module/slot-1/module/sc01`, front) and
shows its back on the other panel (`.../b01`, view `rear`), as it does a panel in a bay of the device. A bay
of a module is spoken for by its own path, since a configuration that fills a drawer's slots does not name
the drawer. `cable.add` and `cable.update` refuse an end on a port a passive panel (class `adapter-panel`)
does not have, on the wrong panel, or on the rear of a panel with no rear, with the loose-end sentence
(`seatedEndReason`). `freePorts` lists the far ends of a panel in a drawer from the catalogue (`backEnds`),
since no panel of the device draws them.

**New in 0.47.0: a display in a rack shows text, digits or an image.** An item and a part beside the
rack take `displays`, a map of the path of a display to `{text: [lines]}`, `{digits: "04"}` or
`{image: <data URL or library asset>}`, as `states` takes a state. The rack file's version and schema do
not change: a reader that does not know the key keeps it. `display.set` sets and clears one, and refuses
a part that is no display (naming the ones it has) and content the display cannot take; a text cut to
the display's columns and rows, and a picture fitted with bars, are said (`display.set`'s `findings`,
`displayNotices`). `displays(rack, ctx, {item})` in `rack/queries.js` lists which parts are displays
and what each shows; `inspect` of a device lists the same. `rack/displays.js` has `displaysOf`,
`displayRefusal`, `displaysFor` (the map to hand a drawing) and `displayNotices`; `displays.js` has the
rules (`contentRefusal`, `layoutText`, `layoutDigits`, `imageInfo`, `fitImage`, `loadDisplayImages`) and
the one painter both halves use (`paintDisplays`). A page draws it with `shell.setDisplays(map)` and
`viewer.setDisplays(map)`: in 3D the content is in the texture the window is painted on, flat, so the
relief and its batches are as they were. [`docs/display-content-design.md`](../docs/display-content-design.md)
is the design. **A page that vendors the kit hands both `displaysFor` of each entry, and changes nothing
else.**

**New in 0.46.0: a cable end on a view or port a seated part does not have is refused when it is added.**
`cable.add` and `cable.update` (and so a dry run) refuse an end under a bay whose seated part is known and has
no port at that path on that panel, with the sentence the loose-end finding gives (`bay-4 holds FHD-FAPM6-RJ45,
whose port p1 is on the front panel; give view "front"`), and so does a made-up port of a passive panel
(class `adapter-panel`) or the rear of a panel with no rear. A part's rear face is listed by `freePorts` from the
reader of the rear panel, as for any panel. `partName` falls back to `attrs.model` before a raw ref.

**New in 0.45.0: every lamp and digit a drawing declares can be set in a rack.** `configs[].states` lists
what each configuration's faces declare (`data-states` on a `data-path`): `led-sys`, `psu-0/module/status-led`,
`led-port-0/lamp`, `status-display/digit-1`, `breaker-a/rocker`, an outlet's lamp, as well as the outlets.
`state.set` and `statesFor` take any of them and refuse the rest, naming what the device declares;
`inspect` of a device gives `settable` (grouped by vocabulary) and `states` (what it is set to).

**New in 0.44.0: a cable ends on a port of a module in a bay of a part beside the rack.** `zeroUEnds`
lists the connector slots of the module each bay of a zero-U part holds, as `<bay>/module/<port>` (a
vertical PDU's network card: `network-module/module/eth0`, `usb-0`), placed on the part by the bay's
`at` and the slot's `mate`. `cable.add`, the route, `freePorts`, `inspect` and the exports follow.

**New in 0.43.0: the 3D relief is built and drawn in batches.** `relief.js` rasterises a drawing once
however often a face asks for it, keeping each raster by what decides its pixels (`rasterKey`; see
`rasterSource`, `setRasterBudget`, `clearRasterCache`, `rasterStats`). Once a face is built,
`batchRelief` shares equal textures and materials and merges the meshes that share a material, a part
(`userData.portrayalPath`) and a frame. A host that styles only some parts by path names them with
`ctx.parts(path)` to merge the rest across parts; `ctx.batch: false` builds a face as before. A USDZ
now carries the relief boxes it used to leave out. **A page that vendors the kit changes nothing to
keep its hover, dimming and covers; passing `parts` is optional.**

**New in 0.42.0: a power cord reaches a vertical PDU's outlet from beside it.** A leg that lands on the
outward face of a zero-U part is taken in past the side that faces the rails, at the outlet's height,
and no longer over the top or under the foot; the crossing finding does not count the body of the part
a cable ends on, at that end; and a four-post offers `left-rear-inner` (and `right-rear-`, `left-front-`,
`right-front-`) between a rail and a part beside it, listed by `waypointLanesOf(frame)` and `inspect`'s
`lanes`. The routed length of such a cord follows. **A page that vendors the kit re-vendors it, and
changes nothing else.**

**New in 0.41.0: the 3D build looks ids up from a map.** `cablePoints` and `extractRelief`
(`relief.js`) found each cable point's feature and each cavity's node with a selector per lookup.
Each now reads an id map (one per drawing, or per marker host), with the same results, warnings and
first-match order; the gain is in a drawing that is not attached to the page. **A page that vendors
the kit changes nothing.**

**New in 0.40.0: an estimated duct capacity says it is an estimate.** A stored loop in a part whose
capacity is an estimate (`attrs.performance.cable-capacity-estimated`) reads "an estimated 54 cat6
cables' worth" in `cable.slack` and its findings (`spare-capacity-estimated` within the count), and
`inspect` and `rack.json` carry `capacity.estimated: true`. A part that states none keeps
`spare-capacity-unstated`. **A page that vendors the kit changes nothing.**

**New in 0.39.0: fixes to spare in ducts.** `cable.slack` refuses an amount larger than the cable's
spare (what is already stored counts toward it) and any spare on a short cable, and says how much
spare there is or how short the cable is. A duct's cable count is the cable's own kind: a fibre cable
is not counted against a count of Cat6, and a finding says so. A route summary names a window the
route goes through (`windowsOf` in `rack/route.js`), and names a part beside the rack by its label
and, where another part shares the label, its id. **A page that vendors the kit changes nothing; a
`cable.slack` that was accepted may now be refused.**

**New in 0.38.0: a cable ends on an outlet of a zero-U PDU.** An end may be `{item, path, view}`
on a part beside the rack (`item: 'z3'`, `path: 'outlet-a2'`), on one of its own connector slots.
The commands, `settleEnds`, the routes, `freePorts`, `inspect` and the exports find it as they find
a port of a device. Its place is the slot's `mate` in `configs.json`, so **a route context needs
`slotsOf` and `compByRef`** (what `loadSlots` returns) to measure a cord to it; without them the
cord has no length, as for a port not found. `freePorts(rack, 'z3', ctx, {type: 'C39', near: 35})`
lists the free C39 outlets nearest U35. A page that draws cords reads the plug each end takes from
the settled facts (`info.plug`): at a slot that takes two, it pairs with the far end's plug.

**New in 0.37.0: an agent is told what a person sees** (P-0018). `describe`'s `Findings:` line now counts
the cables whose route would enter and leave a ring by one face (`2 cables enter and leave a ring by one
face (c1, c2)`) and the cords shorter than their route needs (for example `2 cords are shorter than their route needs (the
worst c2, 1.14 m short)`), as the Warnings panel does; `inspect` of a cable carries `route.ring_findings`, a list of
`{item, via, text}`, from the new `ringFindingsOf(rack, cable, ctx, nameOf, path)` in `rack/route.js`
(`ringFindings` is now one call of it for each cable); a short cord was already in its `spare_findings`.
A bend of one turn that is at a stop of the route has `stop`, that waypoint, in `routePath`'s `bends`, in
`bendFindingsOf` and in `inspect`'s `route.bends`, and its sentence names it before the two stops either side
(`c1 turns 90 degrees at right-front U20, between lacer ring 1 and right-front U30, with room for ...`); a corner in a
lead or a detour has no `stop` and reads as before. `cable.lay`, when the routes are known, refuses a
`position` past the number of cables whose routes pass through the pathway, and one for a cable that does not
pass through it, and says of a face on a ring or a duct that it is one. **A page that shows a bend's sentence
shows the new wording without a change; a page that lists a cable's findings adds `route.ring_findings`; the
text of `describe` has two new clauses, and a page or an agent that parses it adds them.**

**New in 0.36.0: a cable crosses a vertical manager through its back windows** (P-0016). A cable
routed front to rear past a full-height vertical duct used to go over the top of the duct, because
`legCrossings` judged a window on the plate grown by the cable's radius, where no cable fits. A window
is now judged on the true plate, so a cable at a window's height crosses straight, and `waysRound`
tries a zero-U part's holes, nearest first, before its top or bottom edge, so a cable routed at a
height with no window crosses at the nearest window. Horizontal managers are routed as before.
`pointOf` also puts the duct waypoint of a narrow rack-face part on a rail (the CMV-5U3W) on the
part, where it was at the rack's centre. **A page that vendors the kit changes nothing; the cables
through a vertical or the 5U bracket measure shorter or longer, as they are really laid.**

**New in 0.35.0: spare in a finger duct, and a part beside the rack in a route.** `cable.slack`
stores a cable's spare in a duct its route uses, a horizontal manager's, a rack-face bracket's or a
vertical manager's beside the rack, as well as on a tray or at an end. `SPARE_HOLDS` in
`rack/slack.js` is the one rule for which pathway kinds hold spare. A refusal says where the spare
can go (`whereText`). A duct is counted against the capacity its part states (`spareLoad`), and
`spareMarks(rack, cable, ctx)` gives the point, in rack millimetres, a page draws each stored loop
at. A route may name a zero-U part's duct (resolved as the lane run through it) or a window
(`pass-through-N`), and a pathway by its spoken name (`pathwayId`); `routeText` takes a fourth
argument, `ductsThrough(rack, chassisOf, nameOf)`, to say a lane run goes through a duct.
**A page that draws stored spare calls `spareMarks`; one that does not changes nothing.**

**New in 0.34.0: a power cord is drawn at its own diameter** (#1060). Every cable was drawn `WIDTH`
(3 mm) wide, so a power cord, 7.1 mm, was a thin line going into a plug stub drawn at the cord's real
size. `widthOf(cable, diameterOf)` in `rack/cable-geometry.js` answers the width to draw a cable at:
for media `power` its type's `od_mm` (`diameterOf` is the cable types lookup, `diameterLookup`),
else 7.1 mm, the `power-c13` cord; for every other media `WIDTH`, as before. **A page that draws a
cable at `WIDTH` and wants the cord to meet its plug calls `widthOf` instead; a page that does not
changes nothing.** The site's `cables.js` (2D strokes, 3D tubes) and the bundle views are such pages.

**New in 0.32.0: a replaced part leaves a redirect** (#1049). A rack file names parts by ref, and a ref whose
major was removed no longer resolves: the slot refuses it, the swap is ignored,
a cable on the part's ports goes loose, and the next edit that writes back what
a slot accepts drops the entry. The library now says, on the **replacement**,
which removed refs it stands in for (`supersedes` in its contract). The build
publishes the list on the replacement's `components.json` entry, with the
signature of the removed part's published form that proves it a drop-in (the
same part ids, port paths and names); a replacement that stops being one stops
the build.

`rack/catalog.js` `loadSlots` reads it into `redirects`, beside `slotsOf` and
`compByRef`; hand `redirects` on in the same context (`{ ...slots }`).
`redirects.follow(ref)` is the ref to read: the replacement of a removed ref,
the ref itself otherwise (one hop, or a chain, never a loop; a `:suffix` is
kept). With the context:

- **Reading follows and changes nothing.** `inspect` lists the parts a slot
  holds as the replacement, says in `notes` that the old ref was read as the
  new one, and gives `redirected: [{ path, from, to }]`. Ports, cables, the
  exports and `fit` read the same way. **A plain load and save is
  byte-identical:** `createRackEditor(...).loadDoc(doc, { ctx })` says what it
  reads as what, in its findings, and the document is not touched.
- **The first edit that lands writes the new refs, and says so.** `apply`
  rewrites every redirected swap of every device and part beside the rack, in
  the same step as the edit (one undo takes both back), and the first finding
  of the answer starts "This rack named refs the library has replaced, and the
  edit wrote the new ones". An edit that changes nothing, one that is refused
  and a command that is no step (`dcim`) write nothing. `patch` with a whole
  `swaps` map follows before it asks the slot, so an echo of what was read is
  kept, not dropped. `fit` with an old ref fits the new part.
- **A ref that is gone and redirected nowhere is kept and named.** `inspect`
  gives `unknown: [{ path, ref }]` and a note ("... is no longer in the
  library; it is kept as written"); `patch` keeps the entry, and what is seated
  under it, instead of leaving it out as a ref the slot does not take. It is
  never replaced by the slot's default.
- **No redirects in the context, none followed.** A context without
  `redirects`, or a `components.json` from before the key, behaves as before.

The page that writes back only the swaps its own slots accept (the Explorer's
lens) is the site's, and is not changed here: it drops an old ref on its next
write until it passes `redirects` on.

**New in 0.31.0: a cable's colour.** A cable was drawn in the colour of its
media and nothing could change it. It is now drawn, in this order, in:

1. the colour stated on the cable itself, `color` in the rack file;
2. else the jacket colour of its two seated ends, when both state one and
   the two agree;
3. else the colour of its named cable type, where the table gives the type a
   `jacket`;
4. else its media's, from `COLORS` in `rack/cable-geometry.js`, as before.

**One default changed.** An AOC with no colour stated is a teal of the
multimode aqua family, `#08788a`, so that it is told from OM3 and OM4's
`#2bb3c8` (it was dark grey, `#3a3f45`; decided on #1028), and
every other media is the colour it was. `COLORS` is the one table that holds
those colours; `JACKETS`, the hero's table, names entries of it and holds no
colour of its own.

- **A colour is hex**: `#` and three or six hex digits, in either case, as
  `jacket-color` is written on the cable ends of the library. `hexColor(v)`
  gives it as `#rrggbb` in lower case, or `null`. A name (`red`), a CSS
  function or a number is not a colour, and is never drawn as one: the next
  rule of the order decides.
- **The cable's own.** `cable.add` and `cable.update` take `color`; `null`
  or `""` clears it, and anything that is no colour is refused with
  `COLOR_REFUSED`. `parseColor(text)` is the same rule for a form: `{ ok,
  color }` or `{ ok: false, reason }`. A file's `color` that is no colour
  moves, whole, to `colorAsWritten`, as a length does.
- **The ends.** `seatedJacket(item, end, ctx)` in `rack/ports.js` reads what
  the part seated in the port states, from the parts lists `loadSlots`
  returns. **A default is not a statement.** Every generic cable end
  declares `jacket-color` with a default (`#1c1c1c`), and if that counted
  every cable between two of them would turn black. An end states a colour
  when the rack sets the field on that part (`fields` of the item, at
  `<port>-occupant`; the default's own colour, chosen, counts) or when the
  part itself gives its jacket one (a maker's part that composes the generic
  end). One stated end and one bare end, or two that differ, settle nothing.
- **The type.** `loadCableTypes` returns `typeColorOf`, and
  `jacketLookup(types)` builds it over a table in hand. It reads only the
  type a cable names in its own `type`, never the bare type of its media.
- **The answer.** `cableColor(link)` is `{ color, from }`, `from` being
  `cable`, `ends`, `type` or `media`; `colorOf(link)` is the colour alone.
  `cablePlan(rack, readers)` and `cablePlan3d(rack, readers)` put what
  decides a colour on each link (`color`, `jackets`, `typeColor`, each only
  when it says something), so `colorOf(link)` is the colour to draw.
  `cableColorOf(cable, readers)` answers for one cable of a rack.
  `readers` is `{ jacketOf, typeColorOf }`.

**What a page does to show it:**

```js
import { cablePlan, cablePlan3d, colorsKey } from '@portrayal/kit/rack/cable-rules';
import { colorOf, bundleColor } from '@portrayal/kit/rack/cable-geometry';
import { jacketsFor } from '@portrayal/kit/rack/ports';

// parts: what loadSlots returned; ends: the Map the page's cableFacts reads;
// types: what loadCableTypes returned
const readers = { jacketOf: jacketsFor(rack, { ends, parts }), typeColorOf: types.typeColorOf };
for (const link of cablePlan(rack, readers).links) draw(link, colorOf(link));
```

- Pass the same `readers` to `cablePlan3d`. `sameCables3d` sees a cable's
  own colour change; a jacket set on an end changes no cable, so a scene
  that keeps its tubes also compares `colorsKey(rack, readers)`.
- A page that reads an end's jacket off its drawing says so with a `jacket`
  key on that end's entry of its cable facts: a colour, or `null` for an end
  it found bare. Where the key is there it stands; where it is not, the
  parts lists answer.
- `bundleColor(colors)` is `{ color, mixed }` for one band drawn for a whole
  bundle: the members' colour when they are all one, else `color: null` and
  `mixed: true`. The kit picks no colour for a mixed bundle.
- `drawioCables` gives a cable whose colour is said (rules 1 to 3) a
  `color`, and the kit's draw.io writer draws it ahead of its media's entry.
  A page's own `cableStyle` function is handed the row and reads `color`
  there. Pass `typeColorOf` in its options for rule 3.
- Both DCIM cables files fill their `color` column with the cable's own
  colour (rule 1 only), six digits with no `#`. The Nautobot file is read by
  the import script that goes with it (`import_cables.py`), which has to
  pass the column on.

A colour is no part of a lay: nothing in `rack/route.js` reads it, and
giving a cable one lays nothing again.

**New in 0.30.0: a power cord, a DC feed and a ground wire can land.** A
cable landed only on a part of class `port`, and no power end is one: an
inlet, an outlet and a DC terminal are class `inlet`, a ground stud class
`ground`. The rule is now one function, `cableLandsOn({ cls, slot },
compByRef)` in `rack/cable-rules.js`: **a part of class `port`, or a connector
slot (`kind: 'connector'` in `cages[]`) that accepts at least one part of
class `port`**, which is what every cord end and lug is. A pluggable cage, a
module bay, a guard seat and a slot that accepts nothing do not land
(`takesCableEnd(slot, compByRef)` is the slot half). The design is
[docs/cable-ends-design.md](../docs/cable-ends-design.md).

- **The address of such an end is the path of its slot**:
  `{ item, path: 'psu-1/module/inlet', view: 'rear' }`, `outlet-rear-3`,
  `ground`. An end saved to `<slot>-occupant` names the same port and still
  lands.
- **`media` has two more values, `power` and `ground`.** `power` is an AC cord
  or a DC feed (one cable; its type says which), `ground` a bonding wire.
  `MEDIA`, `MEDIA_LABELS`, `mediaKind`, `proposeMedia`, `DIAMETERS` (7.1 and
  6.3 mm), `PLUG_REACH` (77.0 for `power`), `END_ALLOWANCE_BY_MEDIA` (0.017
  and 0) and `COLORS` (`#1c1c1c` and `#3f9b4b`) each have the rows. The ground
  figures are estimates.
- **An end may state its plug**: `{ item, path, view, plug }`, a component
  ref, only where the slot takes more than one. `endPlug(slot, compByRef,
  stated)` gives `{ plug, choices, note }`: the one accepted end, else the
  stated one, else the first of `cableEndsOf(slot, compByRef)`, which sorts
  by `attrs['rating-a']` and then by ref. `plugSeats(path, slots, swaps, {
  cls, compByRef, plug })` seats it for a page that draws plugs. A derived
  plug is never a swap, a BOM line or an export row.
- **`receptacleOf(component)`** says what the part that presents a slot is:
  `{ family, mode, role }`, with `family` `power` or `ground`, `role`
  `outlet` or `inlet` where `attrs.outlet` or `attrs.input` says, and `mode`
  `ac` or `dc` where stated. `connectorName(slot, info)` words it: "C13
  outlet", "C20 inlet".
- **`mismatch` warns, as it always has, and refuses nothing**: a data cable
  into a power end, a power cable into a data port, power to ground, AC to
  DC, and two outlets or two inlets, each only where both ends state it.
- **`looseReason` reads two more facts**: `part` ("outlet-9 is NEMA 5-20R,
  which takes no plug or lug the library knows") and `side` (a slot on a side
  view, where an end cannot yet be given).
- **`freePorts(rack, id, ctx, { kinds })`** lists slot ends where the reader
  hands them in, each with `kind` (`power`, `ground`, `other`), `connector`
  and `plug`; the screws of one DC terminal carry `of` and the first
  `first: true` (for a part that states no DC port; a DC port is one row, below). `kinds: ['data']` is the ports alone. A port of class `port`
  is the same entry it was. A row on the left, right, top or bottom panel has `landable: false` and a `reason`, since `cable.add` takes a `view` of `front` or `rear` only; a row on the front or the rear has neither key.
- **`zones.js`**: `readSvg(text, { ends })` and `readDrawing(root, doc, { ends
  })` read the part at each path in `ends` as a zone with `end: true` and its
  `ref`; `portsOf` includes them. `cableEndPaths(item, view, ctx)` in
  `rack/ports.js` makes the list. Without `ends` every answer is unchanged.
- **A device's own slots** (a PDU outlet, a chassis inlet) are settled in the
  kit from `configs.json` where a page read "drawn, and no port"
  (`ownSlot`), so they land with a page that has not changed, and only on the
  panel the item's configuration shows (`shownEnv`: a configuration's `views`
  names the panel of each face, and a slot of another build is not on it). `ctx.drawnAt(end)`
  is what a page adds: the ref of the component drawn at the end's path. With
  it an end says what it is and an outlet with no slot is named; without it
  nothing is guessed. **How a page names a part**, in the `holder.part` of an
  end's facts: by its `attrs.model`, else its ref's name in capitals
  (`celestica/psu-r3059-f8001@1` is `PSU-R3059-F8001`), exactly as the kit
  does. **A page supplies `drawnAt` before it offers power
  cabling**: without it an outlet-to-outlet or inlet-to-inlet cord between
  two devices' own slots gets no warning.
- **The DCIM cables file** leaves a ground wire out by name, and a power
  cable whose ends the type files do not name out with that reason; one they
  do name is written with a blank type and a note.

**New in 0.28.0: a bundle's straps are measured and placed on its cables.**
`straps(rack, bundle, ctx)` and `trunkLength` measured a trunk along the
straight line from one waypoint to the next. The members do not run there: a
cord passes a ring by its opening, hangs between a ring and a lane, and goes
round a body by a detour point. So a trunk was measured short, and a strap's
`{ segment, t }` named a place off the cables. Both now read the members'
routed paths (`routePath`).

- **Each strap carries its own place.** Beside `segment`, `t` and `along_mm`
  a strap has `point` (`{ x, y, z }` in rack coordinates, mm, to a
  hundredth), `dir` (the way the trunk runs there, a unit vector, or `null`
  where it has no length) and `on` (the id of the cable whose path the point
  is on). A page draws the strap at `point`, across `dir`, and needs no
  correction of its own. `segment` and `t` keep their meaning for a reader
  that has only those: the trunk segment between resolved waypoints
  `segment` and `segment + 1`, and the share of that segment's **routed**
  length the strap is along. On a segment whose cords do not run straight a
  place worked out from `segment` and `t` alone is still off the cable, as
  it was.
- **Which member.** The trunk is cut at every pathway and at every unit of a
  lane, and each piece is taken from the member in the middle by length of
  those that ride it (the earlier of two middles); members as long are put in
  order of id, by number (`c2` before `c10`) and then by the plain text
  (`c02` before `c2`). A strap goes round the whole pack, so it goes where
  most of the pack lies: one limp cord among stiff ones hangs lower and
  longer, and it sets neither the length, nor the count, nor the place.
  Three DACs and an AOC between two ducts 762 mm apart are measured as four
  DACs are. **An even split of two kinds goes to the kind that hangs
  less** (the earlier of the two middles is the shorter): two DACs and two
  AOCs are measured as DACs, and the two AOCs are then 50 mm and more off
  every strap. Where the member named changes kind from one piece to the
  next, at a ring where the riders change, the line steps sideways there by
  the difference of where the two kinds stand in the ring, up to about 3 mm
  (OS2 against Cat 6A; 2.12 mm for Cat 6, 1.41 mm for DAC, none for AOC or
  OM4). The order the cables or the members are written in plays no part;
  renumbering cables can change which of several like members is named, and with it a place by a few millimetres where they do not lie
  quite alike.
- **What `on` means.** The kit lays each cable on its own, so members of
  unlike kinds hang a little apart where a real pack hangs as one. A strap's
  `point` is exactly on the path of the member `on` names; members that lie
  like it are there too, and one that hangs otherwise is off it by the
  difference of the two hangs. Draw the strap at `point` only if the bundle
  is drawn on its members' routed paths.
- **Where no path can be read** (a port not found on its drawing), a piece
  is the straight line it was, a strap there has `on: null`, and it is said:
  `straps()` returns `straight: true` and a sentence in `notes`,
  `trunkLength` returns `straight: true` beside `metres`, `bundleExports`
  has `straight` on each record and the sentence in its `notes` (so on the
  sheet and in the schedule), and `inspect` carries both. The length and the
  count are then an estimate. A stretch of trunk that no member rides is
  straight too, and is not said: no strap goes there. **A readable minority
  sets the trunk**: where fewer than half of a stretch's riders have a
  path, the middle one of those is taken (one AOC with a path among three
  DACs with none gives the AOC's 946.8 mm and four straps), and that is
  said in the same places with `few: true` and its own sentence. The two
  are kept apart, on a `bundleExports` record too (`straight` and `few`,
  each always there, false otherwise): a straight line is the shortest the
  trunk could be, and a minority's figure can be over. **Exactly half
  readable says nothing**: two DACs with no path and two AOCs with one are
  measured on the AOCs, 946.8 mm and 4 spacing straps, with no note.
- **An error is let out.** A context reader that throws, or a path found
  changed under `ctx.checkKept`, throws from `straps()` and `trunkLength`
  as it does from `routePath`. `bundleExports`, `anchorsOf` and
  `strapTotals` keep their rule: a bundle that cannot be read is not
  counted. Before, such a bundle was counted along its straight lines, so
  **a total can now be lower than it was, and lower than the rack needs**:
  `bundleExports` gives `length_m: null` and `straps: null` for it, the
  BOM's strap line counts the rest, and `strapBomNotes` says "its route
  could not be read, so its straps are not counted". `strapTotals` returns
  `unread` (how many drawn bundles were left out) and `unreadBundles`
  (their ids), only when there are any; show them beside the total.
  `anchorsOf` returns a list and has nowhere to say it.
- **What the length now depends on.** A bundle's length and strap count
  move with whatever the lay of its members reads: their media and type,
  the cable types a page loads (diameter, bend radius, drape), where the
  ports are, and the solid bodies of the rack. The same trunk in Cat 6 is
  1.72 m on the rack below where in fibre it is 1.74 m. And `straps()` now
  lays every member when it is the first reader of a rack (0.1 to 0.2 s for
  that rack, where it took a few milliseconds); after any reader has read
  the paths it costs a few milliseconds.
- **The counts follow.** `straps().runs`, `along_mm`, `kinds`, `count` and
  `widths`, `strapTotals`, `trunkLength`, a bundle's `length` and `straps`
  in `inspect`, `length_m`, `straps`, `strap_kinds` and `strap_widths` in
  `bundleExports`, and so the bundle's line on the sheet and in the cable
  schedule and the BOM's strap line. A trunk that only runs along a lane is
  measured as it was. One that passes a ring, a duct or a tray, or goes from
  one lane to another, is as long as its cords, and takes a strap more where
  that crosses a multiple of the spacing. On the rack of
  `spec/tests/js/strap-path-fixture.mjs` (96 cords in eight bundles, four of
  them from a rear lane to a front one) the BOM's strap line goes from 74 to
  76 (4 more along the bundles, 2 fewer where a cable leaves, since a
  spacing strap now serves there), and the two bundles that go round a duct
  from 1.26 m to 1.74 m.
- **Not changed:** which tie slot an anchor strap is at, the widths, the
  bend check of a bundle (its corners are still the straight lines between
  waypoints), a single cable's path and length, and a saved rack: nothing
  here is stored.

**New in 0.27.0: a lead enters a ring it has room to turn into.** The
automatic route sent every lead through the ring of its manager nearest its
port. **Routed lengths on saved racks move:** a cable whose automatic route
takes another ring, or whose detour is laid another way, measures
differently the next time a page measures it, and its stock size can change.
An entered length is never touched, and a route made by hand keeps its
waypoints (the lay between them is the kit's, and can move). Nothing is
removed or renamed; the rack file and the export columns are as they were.
[`docs/cable-lay-design.md`](../docs/cable-lay-design.md) section 3.5 has the
rules and what was counted.

- **The ring is chosen by room, not by distance.** Of the rings on a lead's
  way to its gutter, the first that the lead can turn into within its
  cable's installed bend radius is taken, and one too close is passed over.
  A patch along one manager takes the rings between its ports the same way.
  Where no ring leaves room the nearest stands, and its finding says so and
  what would help, in a field of its own: `bendFindings` and
  `bendFindingsOf` give such a finding `advice` (one sentence) and
  `tooClose: { manager, device }`. Its `text` is the bend and no more: the
  advice adds nothing to it. `routePath`'s `bends` carry neither. **The gutter a cable takes does
  not change:** it is chosen first, measured as before.
- **A patch with no ring between its ports** takes, of the ring it took
  before and the nearest ring on each side, the one it lays best through
  (the tightest corner weighed first); on a tie, the ring it took before.
- **Two turns on one short leg are one finding.** A `tight-bend` that was
  two (an S-bend, or the two turns of a way out and back) is one, with
  `apart_mm`, the leg between the turns, and `turns: [{ point, at,
  angle_deg }, { point, at, angle_deg }]`. Its `at` is the middle of that
  leg, its `point` the first turn's, its `angle_deg` the wider of the two,
  and its `legs_mm` the leg into the first and out of the second; its
  sentence reads "turns twice within 22.8 mm ... (67.1 and 63.2 degrees)".
  **A page that counts `bends` counts fewer**, and one that rings each
  finding at `at` rings such a bend once; `turns[].at` are the two corners.
  `inspect` carries `turns`, `apart_mm`, `tooClose` and `advice`; a
  schedule's note says "bends" where it said "corners", and ends with the
  advice, once for each end's device. **A pair's sentence is longer than any
  bend's was** (up to 182 characters where the longest was 150), and most
  findings on a rack with lacers are pairs: a page that clips a label at a
  fixed length cuts more of them.
- **Round a tray.** `detour` in `rack/solids.js` takes two options, both
  off unless asked for: `loose`, which keeps the point where a way round a
  plate turns back in where pulled taut it would take a turn's room, and
  `rear`, which takes a floor's back edge first for an end that stands
  behind it (a device set back from its rails). `routePath` offers both
  where a corner at a detour point is short. A free span that leaves a
  surface over its edge has a point at the edge (`hang`'s `edges`, on
  unless asked off).
- A page's `plugReachOf`, `bendOf` and `diameterOf` are asked more often for
  a patch along one manager with no ring between its ports: the two rings
  are each laid once to choose.

**New in 0.26.0: a manager's stated count is a count of one kind of cable.**
`capacityOver(rack, ctx)` compared a manager's stated count with every cable
through it. A maker counts with one cable (thirty Cat6 is the section of about
a hundred and twenty 3 mm cords), so it now counts only the cables at least
as thick as the catalogue's `capacity.media`, by `DIAMETERS`: Cat6 and Cat6A
through a manager counted in Cat6, and a cable with no `media`, which `fill`
already takes as 6 mm copper. A fibre cord, an AOC or a DAC is not counted
there; the fill of the rings is the check for those. **This changes what a
page warns of, and the notes of the sheets, the cable schedule and the BOM.**
No rack file changes.

- An entry is `{ item, count, through, capacity, media, diameter }`: `count`
  of the cables counted, `through` of every kind, `diameter` the least
  diameter counted, in mm. A page that reads `item` alone reads what it did.
- `capacity.media` in `rack.json` has three shapes. A kind: compared as
  above. `null`: no source names the cable, and the count is never compared.
  Anything else, which is no key (a catalogue built before 0.26.0) or a
  kind this kit has no diameter for (a catalogue newer than the kit): its
  count is compared with the cables of 6 mm or more, so neither goes silent,
  with `media: null` in the entry. Only `null` means "never compare".
  **Take the library build and the kit together** to get the stated kinds.
- `fillNotes(rack, facts, nameOf)` names a manager with where it is, after
  the name `nameOf` gives: `LACER (U20 front)`, or `(at left-front)` for a
  part beside the rack. Two managers of one model no longer give one line.
  It reads `facts.ctx.chassisOf` where the facts carry a context: with it
  the U is right for a manager taller than one unit on a frame numbered from
  the top, and without it such a manager is named one unit off.
- The note of a pathway over its fill says both shares: `ring 1 on LACER
  (U20 front): 60 cables, 112% of its fill limit; the limit is 40% of the
  opening.` It said `guide-1 on LACER: 60 cables, 112% of a 40% fill.`
- The note of a manager over its count names the kind: `LACER (U20 front):
  31 cables at least as thick as Cat 6 copper through it, more than the 30
  Cat 6 copper cables its maker states.` With thinner kinds beside them: `31
  of the 36 cables through it are at least as thick as Cat 6 copper, ...`.
  Where the entry names no kind: `31 cables of 6 mm or more through it, more
  than the 30 its maker states.`, and with thinner kinds beside them `31 of
  the 36 cables through it are of 6 mm or more, more than the 30 its maker
  states.` A count of one reads `the 1 Cat 6 copper cable`.
- `inspect` of a manager, on the rails or beside the rack, gives `capacity:
  { count, basis, media }`, `media` null where the catalogue names no cable.
- `portLabel(path)` (`rack/cable-rules.js`) is a port in words: `bay 1 b09`
  for `bay-1/module/b09`. `tagText` uses it, so the tags a page draws, on
  the screen and on a sheet, change their words. `freePorts` gives it as a
  port's `label`, which read `bay 1/module/b09` for a port on a seated part.

**What a page must change.** A test that pins `% of a 40% fill.` or `more
than its stated` no longer matches. A page that shows the `label` of a
`freePorts` entry (an agent's tool, a picker) shows the new words. Nothing
else is asked of a page: `capacityOver`, `fillNotes` and `tagText` take what
they took.

The whole rule, with what happens for a mix of kinds, is
[cable-managers-design.md](../docs/cable-managers-design.md) section 14.

**New in 0.25.0: a large rack is read in a fraction of the time, and every
answer is the one it was.** No path, length, need, stock size, finding,
sentence, strap, spare figure or export row changes, and no name is removed
or renamed. On a generated rack of thirteen two-unit switches, a lacer on
each, two ducts and 300 cords, reading every cable's path took 36 s and
takes 0.6 s; reading them again took 2.2 s and takes 3 ms; and each
rack-wide call after that (`bendFindings`, `coverFindings`, `ringFindings`,
`bodyFindings`, `fill`, `capacityOver`, `spareOf`, `anchorsOf`) took about
2.2 s and takes 3 ms or less.

- **The lay of a cable is kept, not only what was chosen for it.** A second
  read of a rack in the same context lays nothing. A context **made anew**
  that answers as the last one did lays nothing either (26 ms for the
  300 cords, where it took 36 s): the kit keeps each lay under what the
  lay read (the cable's ports, its diameter, reach, bend radius and drape,
  its route and every waypoint's point, ring and tray) and under the solid
  bodies, trays and lanes of the rack, all compared by value. So a page
  that builds its context anew on every draw and every tool call pays for
  a lay once.
- **An edit to one cable lays that cable.** Another cable added, removed,
  moved or edited, a label, a purpose, a length or a slack entry changed, a
  rack renamed: no other cable is laid again (26 ms after one cord moved to
  another port, where it took 36 s). **A device placed, moved, turned or
  removed, a part beside the rack, or the frame's height or depth lays
  every cable again** (0.6 s), the ones nowhere near it too: a detour
  or a hang can reach round any body, and the kit does not record which
  bodies a lay never came near.
- **What a page holds to.** A rack and a context are made whole and not
  changed, as before; a context changed in place now gives the path that
  was laid before the change, whole (it gave a mixture). The lays are kept
  at each cable's end `a`, the object, so an edit that keeps the objects of
  the cables it does not touch (as `apply` and every command do) carries
  them over; a rack read again from its file is read for the first time.
  They are held weakly, and go when the rack's cables do.
- **`ctx.checkKept: true`, for a page's tests.** With it on the route
  context, `routePath` and every reader of a path lay the cable again from
  a copy of the rack, the cable, its ends and the context, compare the two,
  and throw an error that names the cable and `ctx.checkKept` where they
  differ: a rack, item, cable or end changed in place, or a context that
  answers otherwise than it did. It lays every cable on every read, so it is
  for tests and development, not for a page in use; without it the kit pays
  one look at the context a read. It does not see an end put on the same
  cable object under a new context where both lays come out alike.
- **`routePath` hands out a copy** of the path kept, and `resolveRoute` its
  own lists, so nothing a caller does to one reaches the next reader. The
  findings do the same.
- **`spareOf(rack, cable, ctx, path)`** takes the cable's `routePath` as a
  fourth argument, for a caller that already has it; without it the path
  kept is read. `bendFindingsOf` and `coverFindingsOf` already took one.
- **What was slow.** A leg was tested against every solid of the rack, each
  box read through six built strings and a regular expression: the solids of
  one device are now under one box, and a leg that stays out of it tests
  none of them. A span asked every surface of the rack for the ground under
  each of its sixty points, and every span of every cable was tested against
  every port of the rack: each now asks only what is near. The side of a
  route was measured by laying the cable down both gutters and then laying
  it again down the one chosen: the lay that was measured is the lay.
- **What is as it was.** A cable is still laid from both ends and one lay
  kept (0.21.0). No rule was found that says, without making the second lay,
  that it would not be the better one.

`spec/tests/js/rack-speed.mjs` holds the kit to this: a digest of every
answer for 91 racks and 3,911 cables, recorded from 0.24.0, and budgets for
a first read, a second, a new context and one cable moved at 300 cords.
`spec/tests/js/speed-bench.mjs` prints the table.

**New in 0.24.0: the DCIM cables files hold the cables on a panel or a
cassette.** A cable on a fibre port of a module seated in a bay was left out
of both files, because a module type does not name such a port by its part.
**This changes what the export holds.** No column, type file or rack file
changes, and a rack with no cable on such a port exports the files it did.

- The build publishes `optical.ports` in `components.json`: for each fibre
  part of a module, the front or rear ports of its module type that the part
  is, one name a position. `fibrePorts(item, end, ctx)` in `rack/ports.js`
  reads it for a cable end. The kit derives no name.
- `resolveEnd` takes that answer as `ports`, checks every name against the
  type file of the target, and answers `names` beside `name`: a duplex
  adapter on a front is two front ports (`bay-1/1`, `bay-1/2`), an adapter
  on a back one rear port (`bay-1/B01-1`), a trunk connector one rear port
  (`bay-2/MTP-1`). `endResolver({ rack, ctx, deviceOf, moduleAt, consolesOf })`
  returns the `resolve` that `cableImportRows` is handed; `ctx` is the parts
  lists that function takes as `parts`. **A page gets the new rows by
  calling it**: `resolveEnd` called as before answers as before, and those
  cables stay out, with the reason.
- NetBox: one row a cord, both names in the name cell, separated by a comma.
  Nautobot: where both ends have two ports, one row a fibre, first port to
  first port, the label followed by ` (1/2)` and ` (2/2)`; where the other
  end is a single port (an interface, a rear connector), one row to the
  first of the two, and a note names each port left without a cable.
  [`docs/optical-paths-design.md`](../docs/optical-paths-design.md) has the
  table, and what NetBox 4.7.2 and Nautobot 3.2.6 accepted.

**New in 0.23.0: a port on the back of a seated part.** The rear adapters of
a patch panel and the trunk connector of a cassette take a cable. Nothing is
removed, and the rack file and the export columns are as they were.

- A zone read off a projection (`readSvg`, `readDrawing`, `loadFace`) has
  the path of the part it shows, `bay-1/module/b01`, where it had the
  element's id, `bay-1-rear--b01`, and says `projected: true`. **This is
  the one thing that changed meaning:** a page that keyed anything on such a
  zone's `path` now gets the address. Its `id` is the element's, as before.
- The draw.io and OmniGraffle files name such a port as they did
  (`exportName`), and a cable end finds it by either name.
- `freePorts` offers `{ path: '<bay>/module/<part>', view }` for a port on
  a back, and never an element id; `cable.add` and `cable.update` refuse an
  element id and say what to give.
- `rack/ports.js` is new: `seatedPort`, `settleEnd`, `settleEnds`. A page reading whether an end lands can ask `seatedPort`
  for an end under a bay and keep its drawing lookups for the rest; where it
  still looks in a drawing, a part on a back is `data-of`, not `data-path`.
- `looseReason` reads one more fact, `onView`, and says which panel a port
  is on when an end names the other one.

**New in 0.22.0: rack file version 4.** One version for everything that had
waited for one ([`docs/rack-file-v4-design.md`](../docs/rack-file-v4-design.md));
[Heights, spans and half units](#heights-spans-and-half-units) has the names
a page calls. A version-3 file opens as it was and is saved as version 4,
**which a page or kit older than 0.22.0 refuses whole.**

What a page gains:

- A position in steps of 0.5 (`ru: 12.5`), with `unitsOf`, `spanOf`,
  `itemBox`, `spanText` and `uText`; a frame `startU`, `setback` and round
  holes; an item `setback`, `roll` and `heldBy`.
- `states` and `readings` on an item and on a part beside the rack
  (`rack/states`, `state.set`, `readings.set`), and a PDU hung on brackets
  (`zerou.hang`, `fitsHang`, `bracketPositions`).
- The lengths of a cable by name (`needOf`, `spareOf`, `END_PLAY_M`), where
  its spare is stored (`cable.slack`, `rack/slack`), and the face of a tray
  it is pinned to (`cable.lay`, which the routes act on).
- Straps of three kinds, each with a width, and the tie slots they are at
  (`straps().kinds`, `anchorsOf`, `strapTotals`, `strapTexts`).
- Exports: `spare`, `stored` and `straps` on the cable schedule, a spare
  line in the BOM notes, the spare in a draw.io edge label, and device
  comments for a rolled item, a PDU on brackets and what is set off.

What changed meaning, for a page that calls the kit:

- `span` is removed: use `spanOf`, which is half-open, `[ru, ru + units)`.
- `heightOf` and the `u` of `itemsWithU` are 0.5 for a half-unit device,
  `positionOf` answers in halves, and `freeUs` may answer a half position.
- A body is centred in its span in the solids, where it stood on the bottom.
- `END_ALLOWANCE_BY_MEDIA` and `endAllowance` are what is inside the port
  alone; the 0.1 m of dressing an end is `END_PLAY_M`. `stockLength` takes
  the need. A routed length holds `need`, not `measured`, and a cord up to
  10 mm short of full end play keeps its stock size.
- `straps().count` is every kind together; the spacing straps alone are
  `straps().kinds.spacing`. `strapBomRows` counts the straps of single
  cables only when handed `{ anchors: anchorsOf(rack, ctx) }`.
- The cable schedule has 20 columns where it had 17.
- The Nautobot device file is written at whole units, and leaves the later
  of two devices that share a unit with no position: on one face always,
  and front and rear while either type is full depth. **That last is a
  fix:** Nautobot refuses such a pair, and earlier kits wrote it.
- `rackImportRows` answers no row, and `left`, for a rack name over 100
  characters.

**New in 0.21.0, in `rack/`.** Four changes to where a cable runs and what is
said about it; nothing is removed or renamed, and the rack file and the
export columns are as they were.

- A bundle member with no route of its own joins and leaves the trunk at the
  elements nearest its two ports, and a member's own route is the gutter
  route even for a jumper within two units ([Bundles](#bundles), #1012):
  `ownRoute` and `autoRoute` take `{ gutter: true }`, `followTrunk` takes
  `nearest`, and `trunkMeasures(rack, cable, trunk, ctx)` measures it.
  **Measured lengths change** for a member whose own route never met its
  trunk: it no longer rides to the far end and back.
- A span that crosses in front of other ports is reported (below, #1013):
  `routePath().covers`, `coverFindings`, `coverFindingsOf`, and the optional
  reader `portBoxesOf(itemId)` on the routing context.
- `inspect`, `describe` and the export notes carry the bend and span
  findings (#1007): `route.bends` and `route.covers` on a cable, a fuller
  `Findings:` line, `bends` and `covers` options on `cableScheduleRows`,
  `layNotes` and `layNotesOf` in `rack/export-data`, `bendFindingsOf`, and
  one finding a corner. The summary of `bundle.create` says when a jumper
  that hung gets longer in the bundle.
- The same cable written end for end gets the same lay and the same findings
  (#986): `routePath` lays it from both ends and keeps one. **Routed lengths
  change** on the few cables whose other lay is the better one (seven of a
  sample of 1,803), and a reader on the routing context can be handed a twin
  of the cable, `a` and `b` exchanged.

**A span in front of other ports.** With no horizontal manager a cable runs
from its lane to its port across the faces between, over their ports, and
crosses no body. The path's `covers` lists each port such a span passes in
front of, `{ kind: 'port-behind-span', cable, item, path, view, between:
[from, to], at: [x, y, z], judged, estimated? }`, and `coverFindings(rack,
ctx, nameOf)` gives one finding a cable, `{ kind: 'span-over-ports', cable,
count, ports, between, judged, estimated?, text }`: "c10 crosses in front of
port-2 and port-4 on MGMT-SW1 between left-front U42 and its port on
MGMT-SW1: add a horizontal cable manager above or below MGMT-SW1 to carry it
to the gutter." It warns and never refuses. Only a span with no pathway at
either end is judged (port to lane, or port to port), never against the
cable's own two ports, and never against a port beside one of them: one on
the same panel whose box comes within the cable's bend radius of its own
port's centre, the stacked partner of its port always among them, since no
manager moves a cord off those. A jumper that only drops down its own column
is not reported. `judged` says which ports were there: `all`, or `cabled`
when the page listed none, and then the sentence ends "Only ports that hold a
cable were judged."; `estimated: true` marks a port taken at the estimated
box. The kit knows where the cabled ports are
(`portX`, `portY`); give the context the optional reader
`portBoxesOf(itemId) -> [{ path, view, x, y, w?, h? }]` (the centre of each
port's box in the frame `portX` and `portY` use, and its size in mm) and
every port of a device is judged, cabled or not. `inspect` carries a cable's
finding as `route.covers`, `describe` counts them, and
`cableScheduleRows(..., { covers })` writes the sentence into the cable's
notes. A port that states no size is taken as 12 by 10 mm, and a span covers
a port no further than 100 mm out of its panel; both are estimates. What is laid for a cable
is kept per rack, context and cable, so, as for a route's side, build a new
context when what it reads changes: a context changed in place gives the
path laid for what it read before ("New in 0.25.0" below says what is kept
and what lays a cable again). A cable is laid from both its ends and one lay is kept by a
rule that does not know which was written first (fewer bodies crossed, then
less short of room, then shorter, then the end whose port sorts first), so a
cable written the other way round lays the same and reports the same bends
(0.21.0, #986). That is the lay of a route, not the choice of one: the
automatic route still breaks its own ties from end a (a manager's rings in
order from end a, end a's side of two gutters as short), so a cable written
the other way round can be given another route, and then another lay. The
readers on the context (`plugReachOf`, `trayFaceOf`, `bendOf`, `diameterOf`,
which take the cable, and `typeOf`, which takes its id) are asked for both
lays, and those that take the cable are handed its twin, `a` and `b`
exchanged, for the lay from its other end. **Routed lengths change in 0.17.0** on
every routed cable that turns at a ring, goes round a body or hangs. On the
reference rack of #949 each of the sixteen cords is 10.9 to 179.2 mm longer
and seven pass the 0.5 m break (c1 to c3 and c5 to c8 are 1 m cords again).
On one sample of 60 generated racks (1,803 cables,
`spec/tests/js/bend-room-sample.mjs`) a length moves by 113 mm shorter to
297 mm longer, median 14 mm longer, 93 stock sizes up and 34 down; the
corners short of their radius fall from 22,910 to 959, each a bend the kit's
rules found no room for (most at a DAC's or an AOC's head, or a Cat 6A boot,
that ends beside the ring's line).

To change a rack by name rather than by function, use the command core:
`createRackEditor({ doc, chassisOf })` applies `place`, `move`, `patch`,
`remove`, `attach`, `detach`, `frame`, `rename`, `dcim`, `fit`, `field`, the
`side.*`, `zerou.*`, `cable.*` and `bundle.*` commands and the page's own `lengths.routed` as all-or-nothing
batches, with `undo`, `redo` and an `on('change')` event. Each command names
its arguments in `COMMANDS` (`rack/commands.js`), and `rack/queries.js`
answers what a command would need to know first.

### Commands and questions for an agent

`fit` seats, empties or restores one bay or cage, and `field` sets one setting
of one seated part; neither touches the rest of the device. `cable.update`
takes `a` or `b` to move an end and keep the cable, `color` to give the cable
a colour of its own (`null` takes it off), and `cable.route` checks
each new waypoint against the rack. These check what they are given against
the parts lists when the caller loads them: `loadSlots(dist, refs)` fetches
each device's `<ref>.configs.json` and `components.json` once, and
`editor.apply(cmds, { origin, ctx })` and `editor.preview(cmds, { ctx })` lay
that `ctx` over `{ chassisOf }` for the one call. Without it, nothing is
checked, as before.

`inspect(rack, id, ctx)` reads one device whole: its configurations, every bay
and cage with what it holds and what it takes, and its parts' settings. For a
cable it reads both ends, the route, the routed length (with `ctx.route`), the
slack, the pathways it may name, and its loose ends (with `ctx.cableFacts`).
A cable end is `{ item, path, view }`: the port's path, and the device's own
panel that shows it. A port on a card in a bay is `<bay>/module/<part>` on the
bay's panel. A port on the back of what a bay holds (the rear adapters of a
patch panel, the trunk connector of a cassette) is the same form on the other
panel: `{ path: 'bay-1/module/b01', view: 'rear' }`. `freePorts` offers both
by path. An element id of a drawing (`bay-1-rear--b01`) is not an address:
`cable.add` and `cable.update` refuse one and say what to give, and
`freePorts` never offers one. `fit` counts the ports of a part's back as its
ports, so a cable on one stays through a change of part that keeps the port
and is reported as a loose end through one that does not.

Whether such an end lands is answered from the parts lists where they are
loaded: `seatedPort(item, end, ctx)` in `rack/ports.js` reads the item's
swaps, the part in the bay and the parts of its back, and `looseEnds`,
`inspect`, `selectCables` and `suggestMedia` lay its answer over
`ctx.cableFacts` (`settleEnds`). The exports settle the same way when they
are handed the same lists: `cableFindings(rack, ends, parts)`, and `parts` in
the options of `cableScheduleRows`, `cableNotes`, `sheetCableNotes`,
`drawioCables`, `cableBomRows` and `cableImportRows`. Without `parts` an
export has only what the page read, so a page passes both, or hands in ends
it has already settled.

The catalogue answers for less than a drawing shows, and says nothing where
it cannot be sure:

- only for a port the part composes. A port drawn by a skin alone, and every
  port of the device itself, is the page's to read off the drawing.
- only for a bay the item's configuration has. A device may give a bay to
  some configurations only (`only-in` on its entry in `configs.json`); that
  bay is no bay in another configuration, and nothing is answered for it. A
  bay the configuration has and does not list holds its default.
- it does not say whether a bay shows the back of what it holds. An enclosure
  with a closed rear has the rear adapters of its panels all the same: a
  cable on one lands, and is not drawn there. The front and the rear port of
one adapter are two ports, and each takes its own cable; that the glass
joins them is not modelled here.

`selectCables(rack, selector, ctx)` turns `{ item }`, `{ item, path }`,
`{ loose: true }`, `{ purpose }`, `{ media }` or `{ bundle }` into cable ids, for a caller to
expand into plain commands (with `{ loose: true }` and some ends unchecked, the
result also says `unchecked: true`); a `purpose` or `media` must be a name, so
`{ media: null }` is refused rather than matching every cable.
`describe(rack, ctx, { section, offset, limit })` reads one stretch of a long
rack in full: `section` is `items`, `zeroU`, `cables` or `bundles`, and `limit` is capped at
`MAX_WINDOW` (50). A section, offset or limit it cannot read returns
`{ error }`. `catalog(devices, { kind })` finds a
"patch panel" or a "switch" by `rack.json`'s `kind`.

### Beside the rack, and on one rail

A part that stands beside the rack and takes no rack unit (a `rack-side`
part: a vertical cable manager, and next a zero-U PDU) is an entry of
`rack.zeroU`, not an item: `{ id, ref, cfg, label, at, offsetMm, between? }`.
`at` is an attachment point of the frame (`left` or `right` on a two-post,
`left-front` to `right-rear` on a four-post), `offsetMm` its bottom above the
bottom of the rails. `zerou.place { ref, at, ru }`, `zerou.update` and
`zerou.remove` place, move and remove one; it fits by the rack units it states,
not its drawn height, and never overlaps another on the same upright. A
`place` of one is refused. A frame change moves each to its own side of the
new frame, or down to fit, and removes one that no longer fits, saying so.
The lane beside an upright runs through a duct standing there: `laneXAt`
(`rack/route.js`) is its centre line, so a routed length is measured through
it, and `fill` and `capacityOver` count the cables through it (`fill` with
`ctx.zeroUAperture(entry)`, its channel in mm). **Routed lengths changed in
0.6.0** beside a duct, by about 49 mm at each end beside a 138.8 mm one.

A rack-face part narrower than the 450 mm opening (a finger bracket) may be on
one rail: `side.place { ref, face, ru, side }` puts it there, and
`side.set { id, side }` moves it to the other rail or, with `null`, across
both. On one rail it takes its units on that face and rail only, so a bracket
can stand on each rail at one U. A `mount: rack` device that states 225 mm or
less is narrow too, since two fill the opening, and takes the same commands. It is
judged by its rail. The elevation, the 3D view and the cable guides draw it
upright and centred across the opening, not on the rail. Its port points are
placed the same way. The DCIM files state no rail. Nothing is turned, and
`frameNotices` says it does not stand on its rail yet. Every rack-face part is now judged on every
unit it spans, not only its bottom one. `describe` lists the parts beside the
rack and each part's rail, `inspect` reads one (`kind: 'zeroU'`), and the
export data says where each stands (`zeroUNotes`, `zeroUImportItems` for the
DCIM device rows, and `rackNotes(rack, { zeroU: false, chassisOf })`).

### Cables that leave the rack

A cable stored outside the rack file, such as a run to a wall outlet or to the
next rack, is the caller's. The rack file never holds it
([`docs/rack-entries-design.md`](../docs/rack-entries-design.md) section 3).
The kit takes it as input, in the shape of a rack-file cable with the far end
replaced by an exit end:

```js
{ id: 'run-17', a: { item: 'i1', path: 'rear-1', view: 'rear' }, b: { exit: 'top' },
  media: 'cat6a', type: 'cat6a-ftp', purpose: 'Riser', label: 'R17', route: [] }
```

- The near end is a rack end `{ item, path, view }`, as the rack file writes it.
  It has `plug` where the port takes more than one.
- The far end is `{ exit: id }`, the id of an entry of the rack's product. The
  entries are `enclosure.entries`, read from `ctx.frameOf(rack.frame.ref)`.
- `{ exit: 'any' }` takes the nearest `brush`, `cutout` or `open` entry by the
  length inside the rack. A `knockout` is taken only when named.
- `route: []` is the automatic route. Waypoints written there pin it. A `length`
  the caller holds is the whole run's and is not used for the in-rack figure.
- The input is documented here and has no schema. The rack schema does not
  describe it.

`routeToExit(rack, cable, ctx)` in `rack/route.js` takes the route context and
answers `{ inRack, exit, at, waypoints, passes, reason }`, in the rack's units
(mm):

- `inRack` is the length of the route inside the rack, from the port to the
  plane of the entry. It is laid like any cable, with the same plug lead and bend
  rules. It has no end allowance, no stock size and no lead out through the
  entry, since no source states one. The caller adds the rest of the run.
- `exit` is the id of the entry taken, so `{ exit: 'any' }` reports which. `at` is
  where the route ends: the point of the entry's `box` nearest the last waypoint,
  on its plane. An `open` entry with no box is the envelope's plan.
- `waypoints` is the route resolved, and `passes` the rings and ducts it goes
  through. The roof's plane is the top of the numbered rails, since no source
  says how far a product stands off the floor.
- `inRack` is `null`, with one sentence in `reason`, when no length can be given.
  The product may declare no entry. The named id may not be in it. The rack may
  have no product `ref`, or the port may not be on a device.
- A catalogue without the product answers `null` too. So do an `any` with no
  entry it may take, an entry with no box, and a port the drawing does not
  place. Nothing is estimated.
- The cable is never added to `rack.cables`, and the kit writes nothing from it.
  `serialize` of the rack gives the same bytes with and without it.

`ctx.outside` is a list of these cables, on the context a query takes:

- `portFree` (as the `outside` option) and `freePorts` read a port as taken when
  a cable of `rack.cables` or of `outside` has it.
- `fill` counts an outside cable once in each ring or duct its in-rack route
  passes, by its media's diameter. Only the part inside the rack is counted.
  `capacityOver` does not read `outside` yet.
- `outside` absent is not `outside: []`. An empty list says nothing is stored
  elsewhere. Absent says the caller has not looked.
- When `outside` is absent, `describe` ends with one line: cables stored outside
  the rack are not passed in, and the ports they use read free. A list, empty or
  not, leaves the line out.

**A rack opened on its own** shows no cable stored above it. The port reads free,
the manager's fill leaves the run out, and the bill of materials and the DCIM
exports leave it out too. That is the cost of a rack file that never holds
a cable stored elsewhere, and the kit does not guess at it. The description says
so once, as above.

### Bundles

Cables that share part of their route can be combed into a bundle and held
with hook-and-loop straps ([`docs/cable-bundles-design.md`](../docs/cable-bundles-design.md)).
A rack's optional `bundles` holds each one: `{ id, number, label, members:
[{ cable, a?, b? }], route, straps? }`. Membership lives on the bundle only;
`route` is the trunk, stored once and kept; a member's `a` or `b` is the trunk
waypoint where it leaves for that end. `bundle.create`, `bundle.add`,
`bundle.peel`, `bundle.update` and `bundle.remove` make and change them, each
one undo step; `cable.remove`, and `remove` with `cables: 'remove'`, take a
cable out of its bundle in the same step.

What needs the drawings comes in on `ctx.route`, the routing context `route.js`
takes: `editor.apply(cmds, { ctx: { route } })`, and for `inspect` and
`describe` the whole `{ chassisOf, route }`. With it, `bundle.create` works the
trunk out from where its cables run together (refusing a fork, a loop, a
detour or groups that share nothing, by name), and a command's `findings` carry
the size check: the bundle's diameter, `sqrt(sum(d^2) / BUNDLE_PACK)` with
`BUNDLE_PACK` 0.8, against the smaller of 63.5 mm and each pathway's opening.
It warns and never refuses. Diameters come from `ctx.diameterOf` when given
(`loadCableTypes(dist).diameterOf`), else from fill's figures. A duct running up
a rack-face part, and a duct beside the rack (with `ctx.route.zeroUAperture`),
are estimated from their channel and the part's depth, and say so. Without
`ctx.route` a bundle is still made and changed, with a route given by hand,
and is reported not checked.

`resolveRoute` follows the bundle: a member runs its own route to the trunk,
the trunk, then its own route on, and the result names its `bundle`, `join` and
`leave`, so routed lengths, fill and the drawings follow with no change of
their own. A member's own route is the gutter route even for a jumper within
two units, which hangs when it is on its own (`ownRoute` and `autoRoute` take
`{gutter: true}`), and a member whose route still does not meet the trunk
joins and leaves it at the trunk elements nearest its two ports
(`trunkMeasures(rack, cable, trunk, ctx)` measures them for `followTrunk`), so
it never rides to an end its ports are not at. `straps(rack, bundle, ctx)` places the straps, every 12 in unless
the bundle says otherwise, as `{ segment, t, along_mm, point, dir, on }` along
the trunk as its members' paths run ("New in 0.28.0" above), kept off rings. `inspect` reads a bundle (`kind: 'bundle'`) and a member's
`bundle`, `selectCables` takes `{ bundle }`, and `describe` lists them. A
bundle of fewer than two cables is kept and listed, but not drawn.

**The bend check (0.8.0).** Pass `ctx.bendOf` as well
(`loadCableTypes(dist).bendOf`, each cable's installed minimum bend radius in
mm) and a bundle's findings also carry its bend: at each corner of the trunk,
and at each pathway whose guide states a `radius`, the bundle needs the
largest radius among the members present there, so one fibre makes it as
strict as fibre. A member at its own join or peel point makes its own turn and
is not counted there. A pathway's stated radius is the room it has; a corner's
is worked out from its legs, `min(a_in, a_out) / tan(theta / 2)`, each leg half
the way to the next corner or all the way to the trunk's end, and is marked
`estimated`. A trunk that doubles back has no room at all. It warns and never
refuses: "Bundle 2 turns at left-front U10 with room for a 24.5 mm bend; c2
(om4) needs 25 mm, 0.5 mm short." A member with no radius (no type, or no
`bendOf`) is listed as unchecked, never passed. `inspect` gives
`bend: { radius_mm, by, unchecked, points, violations }`, each point
`{ kind: 'corner' | 'pathway', at, waypoint, angle_deg?, legs_mm?, room_mm,
source: 'legs' | 'guide', estimated, need_mm, by, members, unchecked, ok,
short_mm }`, `ok` null where nothing present has a radius; `cornersOf(points)`
is the geometry on its own. A cable outside a bundle, and a member's lead to
its port, are not checked here: each cable's own path is, since 0.17.0, by
`routePath`'s `bends` and `bendFindings` (above).

**Bundles in the exports (0.9.0).** `bundleExports(rack, ctx)` in
`@portrayal/kit/rack/export-data` measures each bundle once, with the same
`ctx` as `bundleCheck`, and gives one record per bundle: `{ id, number, label,
name, members, drawn, checked, length_m, straight, few, every, straps, size_mm, limit_mm,
limit_at, limit_estimated, bend_mm, bend_by, bend_checked, warnings, notes }`.
`name` is what a tag prints (the label, else "Bundle N"), and `number` and
`label` are there on their own for label software. `straps` is the count the
BOM buys, and null when the route could not be read: never a guess. A tie (see
`straps()` above) has `length_m: null`, and the record adds `tie: true` and
`tie_at`, the waypoint it is held at ("mgr-1 ring 3"); `strap_kinds.tie` is 1.
`bundleNotes` reads it "tied at mgr-1 ring 3, 1 strap" where it would give a length.
`bundleNotes(bundles)` is one line per bundle, its members, length, straps,
size and bend ("Bundle 2 (b1): 12 cables (c1-c12), 2.4 m, 8 straps every
12 in; ..."), followed by its warnings and notes.
`strapBomRows(bundles)` is the BOM's one hook-and-loop strap line, every
bundle's straps summed, and `strapBomNotes(bundles)` says what it could not
count. `cableScheduleRows(rack, ends, items, routes, { bundles })` has a
`bundle` column straight after `route` and carries the bundle notes. NetBox's
cables file names a member's bundle first in its description; Nautobot's
cable has no description, so its notes list each bundle's cables. draw.io
draws members one by one and says so.

**NetBox's own cable bundles: the option "NetBox 4.6 or later".** NetBox 4.6
added `dcim.CableBundle`, a `name` unique across the whole instance, and a
`bundle` column on the cable import, by name. A rack's `dcim.netbox` holds the
NetBox version the files are for (`dcimOf`, `withDcim` and the `dcim` command
take it; blank, or older than 4.6, is off, and it is off by default). **Off**,
every file the kit writes is what it was, and the NetBox notes say the file does
not fill a cable's bundle field. **On**, and with a site set
(`dcim.site`), `cableImportRows({ ..., dcim })` also returns `bundleFile`
(`{ columns: ['name'], rows }`, one row for each bundle that holds a cable the
cables file writes), and each cable row has a `bundle` column, filled with the
same name; the description still names the bundle first. Pass the same `dcim` to
`kitReadme`. Take the file names from `netboxFiles(dcim)`: with the option on
they are `1-rack.csv`, `2-devices.csv`, `3-modules.csv`, `4-bundles.csv` and
`5-cables.csv`, and the README's steps follow (the bundles are step 5, the
cables step 6); otherwise they are `KIT_FILES.netbox`. A bundle is named
`<site> <rack> <bundle name>`, since "Bundle 1" repeats from rack to rack. With
no site there is nothing to make a name unique, so the files are as with the
option off and a note says so. A name over 100 characters
(`DCIM_LIMITS.cableBundleName`, NetBox's `max_length`), or one that two bundles
of the rack share, is left out of both files and said in the README's "Not in
this kit"; a name is never cut. The kit cannot see the bundles an instance
already has, and the README says it is unchecked. Nautobot has no bundle object
and is unchanged.

**The rack file is version 3 from 0.7.0.** `parseDoc` reads version 1 and 2
files as they were, and every save writes version 3, which a page or kit
older than 0.7.0 refuses rather than opening and losing its bundles. The
repairs `parseDoc` makes to bundles come back through
`parseDoc(input, { notes })`; hand the same array to `editor.loadDoc(doc, { notes })`
and they are its first `findings`.

**The rack file is version 4 from 0.22.0.** A version-3
file opens as it was and is saved as version 4, which a page or kit that
reads version 3 refuses whole. What the version holds is in
[`docs/format-stability.md`](../docs/format-stability.md) and
[`docs/rack-file-v4-design.md`](../docs/rack-file-v4-design.md).

A rack file is described by
[`rack.schema.json`](https://portrayal.dev/schemas/v3/rack.schema.json), rack file `version` 4.

## Exporting to draw.io and OmniGraffle

Both are the face as a picture, with one invisible shape over every port and
bay, named by its path: a line drawn to a port attaches to `port-12`, not to a
point on a picture. Hand either function the live drawing and a marks document,
and what is seated, lit, highlighted or cropped is what is exported:

```js
import { toDrawio } from '@portrayal/kit/drawio';
import { toGraffle } from '@portrayal/kit/omnigraffle';

const {text} = toDrawio(shell.state.svg, doc);                 // a .drawio to open
const lib = toDrawio(shell.state.svg, doc, {form: 'library'});  // or a library
const {bytes} = await toGraffle(shell.state.svg, doc);          // a .gstencil
```

`readSvg` and `portsOf` in `zones.js`, and `entry`, `library` and
`rackDiagram` in `drawio.js`, build the same files from published faces, many
at once. Reading a face needs a browser - it is parsed and laid out by the DOM
- and so does OmniGraffle's picture, which is drawn on a canvas; writing the
files from zones already read does not.

### Cables in a draw.io file

`rackDiagram` and `toDrawio` (and `diagram`) take a cable list and write each
cable as a draw.io edge whose source and target are two port cells, so its
connectors stay on their ports when a device is moved:

```js
const cables = [{
  id: 'c1',
  a: { item: 'sw-1',  path: 'slot-2/module/p0', view: 'front' },
  b: { item: 'srv-1', path: 'nic-1/p0',         view: 'rear' },
  media: 'os2', purpose: 'uplink', label: 'up-1',
  length: { value: 2, unit: 'm' },              // or a number or a string
}];

const xml = rackDiagram(groups, { cables, cableStyle: { os2: '#C9A400' }, notes: [] });
const { notes } = rackCables(groups, cables);   // the same notes, as a list
const { text, notes: n } = toDrawio(shell.state.svg, doc, { cables });
```

- **Ends.** `item` is a mounted device's `id`, else its `name`; `path` is the
  port's `data-path`, so a port on a seated card is `slot-2/module/p0`. `view`
  is the face, and may be left out. For `toDrawio` and `diagram`, `item` is
  left out or is the drawing's name. An edge ends at the port cell's centre
  connection point.
- **Pages.** Both ends on one page (two racks on one page included) make one
  edge. Ends only on different pages, such as a front-to-rear run when each
  face is a page, make a stub on each page: a short edge from the port to a
  label naming the far end (`→ rack-2 · r740 · rear/nic-1/p0`, from the rack's
  label, the device's name, and the face and path). A draw.io edge cannot
  leave its page.
- **Ends that are not drawn.** An unknown item, a face no page draws, or a
  path with no port cell (cropped away, or not in the drawing) draws nothing
  for that cable: it is listed in the file's notes, an XML comment inside
  `<mxfile>`, with the reason. `notes` adds the caller's own lines to the same
  comment. `toDrawio` also returns them as `notes`.
- **Style.** A cable is stroked in the colour the Rack Builder draws it in
  (`COLORS`, by `mediaColor`; copper by its purpose), so a drawing exported
  here shows each cable as the explorer does. `cableStyle` is a map from
  `media` to a stroke colour, read ahead of that (its `default` is what a
  media the kit has no colour for takes), or a function from a cable to a
  whole draw.io edge style. A cable that carries its own `color` (`#rgb` or
  `#rrggbb`) is drawn in it, ahead of the map; a function is handed the cable
  and reads `color` itself. `CABLE_COLOURS` (dac, aoc, cu, mm, sm, the OM and
  OS grades, the Cat grades and `default`) is exported, and derived from
  `COLORS`: it holds no colour of its own.
- **Identity.** Edge ids are `cable-<id>`, slugged like the other cell ids (a
  stub is `cable-<id>-a` or `-b`, and its label `cable-<id>-a-far`). The edge's
  label is `label` and `length`. `id`, `media`, `purpose` and `length` are kept
  as `portrayal-cable`, `portrayal-media`, `portrayal-purpose` and
  `portrayal-length` attributes, so a cable can still be identified after the
  file is edited and saved in draw.io. The same input writes the same bytes.

## Rack ears

A device is modelled between its ear folds, and a published face has no ears.
Ears built into the face (a blanking panel, a full-width patch panel, any front
480 mm or wider) are part of the drawing and always shown. Every other rack
device can be shown with a generic L-bracket ear each side, reaching the
482.6 mm rack face, sized from `chassis.ears` in `<device>.configs.json` (the
chassis height where it states none), and silver unless `chassis.ears.color`
states another colour (the plan's `color`). It is a viewing choice: the Explorer and
Annotate start with it off, the Rack Builder with it on.

```js
import { earPlan, drawEars, clearEars, faceSize, frontWidthOfText } from '@portrayal/kit/ears2d';

// the front's declared width says whether the ears are built in
const plan = earPlan(meta, faceSize(frontSvg)[0]);  // or frontWidthOfText(text)
drawEars(shell.state.svg, plan, shell.state.view);   // shapes drawn, 0 for none
clearEars(shell.state.svg);                          // the face as published

const viewer = createViewer(el, { dist, ears: true });   // 3D, the same plan
viewer.setEars(false);
```

`plan` is null where the device gets no generic ear: not a `rack` device, a
sheet body, ears stated `behind`, or a front as wide as the rack face. The
overlay is drawn the way `render.py --with ears` draws the ear (the same
shapes, ids and colours, and the viewBox grown to hold them, with
`data-face-w`/`-h` naming the face), as one
`<g data-overlay="ears" pointer-events="none">` after the drawing. It carries
no `data-path` or `data-class`, so it is never picked, selected, listed or
offered as a port. An export of the live drawing (`toDrawio`, `toGraffle`)
carries it as picture, because exports capture what is on screen; so does a
GLB taken while the 3D viewer's ears are on. `drawEars` replaces what it drew
before, so a host calls it again after anything that changes the drawing.
The kit cannot see a device that still places `common/rack-ear@1` of its own,
which no published face draws, so that device gets the generic pair here too.

## Checking a proposal

`@portrayal/kit/proposal` is the one place the kit handles YAML, and it does
not read it either: it hands the text to the library's own Python tools, run in
[Pyodide](https://pyodide.org) (ADR 0001). A **proposal** is a device someone
wants added, written outside the library, as a file set:

```js
import { lintProposal, warmUp } from '@portrayal/kit/proposal';

warmUp({ bundleUrl: '/dist/proposal/' });          // optional: start Python on page open
const r = await lintProposal([
  { box: 'device', path: 'acme/sw-48/device.yaml', text },
], { bundleUrl: '/dist/proposal/' });
// r.problems  [{box, path, line, severity: 'error'|'warning', rule, meaning, hint, message}]
// r.skipped   [{rule, reason}]  - rules a proposal check does not run (L53 and the whole-library rules)
// r.library   {date, commit}    - the library checked against
// r.maturity  'modelled'        - the level the device is linted at, whatever it states
```

A box is `device`, `layout`, `component` or `skin`. A `path` is where the
file would sit in the library, with or without its leading `devices/` or
`components/`. It runs `lint.py --scoped` over the proposal as an overlay on
the library (#1947), and the findings are what the command line prints for the
same files; a test holds the two to each other. `line` is `null` when the
finding names nothing that can be found in its file, and `box` is `null` for a
finding on no file of the set.

**What is the contract.** These exports of `@portrayal/kit/proposal` are the
public contract, held to their documented shapes across minor versions:
`lintProposal`, `expandLayout`, `warmUp`, `renderProposal`, `proposalDist`,
`partsCheck`, `checkParts`, `parsePartsList`, `loadPartsLibrary`, `GROUPS`,
`SHARED_NAMESPACES`, `MARK_SHARED_CANDIDATE`, `MARK_NEW_STANDARD`, `promptTwo`,
`loadPrompts` and `componentBoxes`. Anything
else it exports is internal and may change or go in any release:
`callTools` (how `proposal-render.js` reaches the tools) and `indexLibrary`
(the parts check's index of a loaded library). The modules behind it
(`proposal-engine.js`, `proposal-worker.js`, `proposal-parts.js`,
`proposal-prompts.js`, `proposal-render.js`, `proposal-render-engine.js`,
`proposal-components.js`, `proposal-load.js`) are not exported on their own.

**The bundle is not in the npm package.** `@portrayal/kit` ships the
JavaScript only. The Python tools, the per-component files and the prompts are
the build's `dist/proposal/` folder (`./build.sh`, or
`spec/tools/portrayal/proposal_bundle.py --out library/dist` alone). A page
that installs the kit from npm must host that folder itself, from the build of
the library it checks against, and pass its URL as `bundleUrl` (and
`loadPrompts`'s `bundleUrl`, and the parts check's `distUrl` for the folder
above it): the default, `../dist/proposal/` beside the page, only exists where
the page is served from a Portrayal build.

What it loads: Pyodide 0.28.3 and PyYAML and jsonschema from the jsDelivr CDN
(`pyodideUrl` overrides; under Node it imports the `pyodide` package), and
the build's `proposal/` folder (`bundleUrl`, default `../dist/proposal/`):
the tools, then one file per component the proposal reaches. In a browser it
runs in a module worker; `worker: false` runs it on the calling thread, which
is the default under Node.

**The presenter's fallback.** `tools: { server: 'http://127.0.0.1:8770' }`
sends the file set to `python3 spec/tools/portrayal/proposal_server.py` on a
checkout instead, which runs the same code against the whole library and
answers with the same shape. It binds 127.0.0.1 only: it is for a live demo
from the presenter's own machine, never a service visitors' files go to. It
writes each request's files to disk, so it answers only pages on this machine:
a POST must be `application/json` (415 otherwise, so a plain form or
text/plain POST from any site is refused unread); a request with an `Origin`
is answered only for `localhost`, `127.0.0.1` or `[::1]` on any port, or an
origin given with `--allow-origin` (403 otherwise, preflight included); the
`Host` must be this machine (DNS rebinding); a body over `--max-bytes`
(default 4 MB) is 413. Each request's work folder is removed once it has
answered (`--work` picks the folder; the default temporary one goes at exit).
Every box path is checked before anything is written (`bad-path`, under "New
vendor components"), here and in the browser alike.

A box that does not parse is lint's L0 on its box, at the line YAML stops at,
never a throw; `renderProposal` of a device that does not parse throws an
Error naming that line.

**A layout box.** A proposal may carry a `layout.yaml` (box `layout`) instead
of a `device.yaml`: port blocks for runs of identical ports, longhand for the
rest. `expandLayout(files, options)` runs the library's own `expand.py` on it,
against the library and then the proposal's own new vendor components, and
returns the `device.yaml` it becomes, byte for byte what `expand.py` writes:

```js
const x = await expandLayout(files, { bundleUrl: '/dist/proposal/' });
// x.devices   [{box: 'device', path, layout, text, notes}]  - one per layout that expanded
// x.problems  [{box: 'layout', path, line, severity: 'error', rule: 'expand', meaning, hint, message}]
// x.library   {date, commit}
```

`lintProposal` given a layout expands it first and lints the device it becomes.
A finding on that device comes back against the layout box: at the block that
made the item it names, else at the layout's own line for what it names, else
at no line, with `expanded: {path, line}` on the device.yaml. Findings that
differ only in which expanded item they name, on the same layout line with the
same rule, severity and meaning (one bad ref in a block of 24 ports), fold into
one: the first, with `count: 24` and `expandedAll: [{path, line, message}]`,
every place it was found, the first being `expanded` and `message`. Every
finding handed back to a layout has `count` and `expandedAll` (a lone one has
count 1); a page that ignores them shows one row. A layout that
does not expand is one `expand` error against the layout box, on its block's
line where one block is at fault; it is never thrown.

### The parts check

Before any YAML is written, `partsCheck` sorts a **parts list** against the
published library and returns a **parts answer**. It is plain JavaScript over
the build's `components.json`, `vendors.json` and `standards.json`, with no
Python, and takes a few milliseconds once they are loaded.

```js
import { partsCheck } from '@portrayal/kit/proposal';

const answer = await partsCheck(`vendor: cisco
model: N9K-C93180YC-FX3
- port: sfp | count: 48 | rows: 2 | form: ganged | face: front
- port: qsfp28 | count: 6 | rows: 1 | face: front
- part: cisco/nxa-pac-1100w | count: 2 | face: rear`, { distUrl: '/dist/' });
// answer.format  2
// answer.lines   [{n, text, kind, group, ref, marks, candidateFor, type, note, standard,
//                  count, rows, face, form, forms, choose, candidates, more, reason}]
// answer.counts  {'in-library', 'new-vendor-component', 'shared-candidate', 'unsure'}
// answer.sharedCandidates  [{ref, for, newStandard, lines}]
// answer.newVendorComponents, newStandards, unknownVendors, unread
```

Each line lands in one group: `in-library` (its `ref` is the reference to
write), `new-vendor-component` (written with the proposal, at `ref`),
`shared-candidate` (written with the proposal, at `ref`, and marked for a
maintainer) or `unsure` (ask a maintainer, or choose from `candidates`, a pick
list of at most eight). Nothing in the answer stops a proposal.

**A shared candidate** (ADR 0003) is what a line gets when it needs a shared
part the library lacks: a part named in `std/`, `common/` or `generic/` that
is not there, a port of a registered standard no part conforms to, or a port or
part of a standard the registry does not hold. Its `ref` is in the vendor
namespace of the `vendor:` line (`cisco/fan-120mm@1` for `common/fan-120mm`),
never a shared one, and `candidateFor` names the shared part or standard it
stands in for. It is written and checked as any vendor component is. With no
`vendor:` line the mark stands and `ref` is `null` until there is one.

| `marks` holds | when | also |
|---|---|---|
| `'shared candidate'` | every shared candidate | `answer.sharedCandidates` lists it once, with the lines that use it |
| `'new standard needed'` | its standard is not in the registry | `type: 'other'`, the port type until a maintainer adds the standard; the standard is in `answer.newStandards` |

The marks are set by rule in the parts check. No field of a parts list sets or
clears one: a line may add `reason: <words>`, which comes back as its `note`
and changes nothing else. The answer is returned frozen at every level, so a
page cannot take a mark off the answer it holds; copy it
(`structuredClone(answer)`) to keep working notes beside it.

Format 1 of the answer had a `new-shared-component` group, `blocking` on each
line, `newSharedComponents` and `blocked`. Format 2 has none of them.

Matching is on standard (`conforms:`), namespace and name only. A port
line that says `ganged` or `single` gets that form in `forms`, with the
registry's `pitch` and `rowPitch`; one that says neither gets both forms and
`choose: 'photo'`. A vendor the vendors registry does not hold is listed in
`unknownVendors`. The list format and every field are
documented at the top of `proposal-parts.js`. `{library: {components, vendors,
standards}}` in place of `distUrl` checks against data already loaded.

### The two prompts

A visitor with only a general chat assistant takes part through two prompts.
**Prompt 1** asks the assistant for a parts list in the format above. The build
writes it from the library and the modelling guide, never by hand:
`dist/proposal/prompt-1.txt`, and the same text as `one` in
`dist/proposal/prompts.json` (`spec/tools/portrayal/proposal_prompts.py`). It
lists the port standards the library has parts for and names no component the
library lacks.

**Prompt 2** is assembled from the parts answer:

```js
import { partsCheck, loadPrompts, promptTwo } from '@portrayal/kit/proposal';

const prompts = await loadPrompts({ bundleUrl: '/dist/proposal/' });  // {format, library, one, two}
const answer = await partsCheck(pasted, { distUrl: '/dist/' });
const text = promptTwo(answer, prompts);   // synchronous, plain JavaScript
```

It carries every reference in the answer and no other, the device-writing
rules, the port-block rule (a run of 8 or more identical ports goes in a
`layout.yaml`), the six-face rule, and asks for each file as its own code block
after a heading line `### <box> box: <path>`, where box is one of
`lintProposal`'s boxes and path is where `lintProposal` reads the file:

```
### layout box: cisco/n9k-c93180yc-fx3/layout.yaml
### component box: cisco/nxa-pac-3000w-hv/v1/contract.yaml
### skin box: cisco/nxa-pac-3000w-hv/v1/skins/default.svg (optional)
```

Each prompt stays under 8,000 characters. Prompt 2 says each thing once: lines
the parts check answers alike share one entry (`lines 4, 9 (...)`), and past
four new vendor components their box headings are given once as a pattern. A
list too long even then (tested at 60 distinct lines) loses the port-block
example, then its last PARTS entries, and the prompt names the lines it cut and
tells the assistant to list them under `gaps:`.

A shared candidate is asked for as a vendor component: its PARTS entry gives
its reference and what it stands in for, it gets a component box and a skin box
under the vendor, and the prompt says once that a maintainer may redraw it. A
candidate of a standard the registry lacks is also told to write no `conforms:`
and that its port type is `other`.

### Drawing a proposal

`renderProposal(files, options)` draws the same file set with the library's
own renderer (#1949): a layout box expanded as `lintProposal` expands it
(#1950), then `render.py` over the proposal's device, then
`devices_index.py` and `components_index.py`, as `build.sh --overlay-library`
builds an overlay. It takes `lintProposal`'s options, plus `config`, the
configuration to draw (the device's default when left out):

```js
import { renderProposal, proposalDist } from '@portrayal/kit/proposal';
import { createViewer } from '@portrayal/kit/viewer3d';

const r = await renderProposal(files, { bundleUrl: '/dist/proposal/', config: 'base' });
// r.faces    {front: svg, rear: svg, ...}  the configuration's faces, each with the band
// r.configs  [{name, default, description}] every configuration, for a switcher
// r.config   the one drawn;  r.device  the device's name
// r.missing  ['top', ...]  the six faces the device does not draw (a `draft` proposal)
// r.dist     {path: text}  the proposal's overlay build, the 3D viewer's source
// r.problems [{box, path, rule, ...}]  boxes not used: a bad path, a shared
//            namespace, or set aside for the library's part (see "New vendor components")
// r.library  {date, commit}
const viewer = createViewer(el, { dist: proposalDist(r, '/dist/') });
await viewer.load({ device: r.device, config: r.config });
```

Every face in `faces` carries a **PROPOSAL, not reviewed** band: a red strip
of SVG text above the drawing (the viewBox grows upward, so nothing on the face
is covered), and it stays in the file a visitor saves. The faces in `dist` are
the renderer's bytes with `data-proposal="not reviewed"` on the root and no
band, because the viewer stretches a face's viewBox over the box; label the 3D
view on the page. A face is `missing` by `capability.py`'s test: it has a
size and something on it, or an `empty:` sentence.

`dist` holds every configuration, as a build does, so switching configuration
is `renderProposal` again with another `config` for the faces (it renders
again, well under a second for a small device) and `viewer.load({device, config})` on the same viewer.
A changed proposal is a new result: dispose the viewer and create one over the
new `proposalDist`, because the viewer keeps a device's configs.json by name.

`proposalDist(result, library)` is the `dist` the viewer (and the shell)
reads: a path the proposal built is served from `result.dist` as a `data:`
URL, and every other path from `library` (a base URL, or a path -> URL
function such as `packageDist` returns). `components.json` is read as
`layeredDist` reads it, so the proposal's own parts join the library's.

### New vendor components

A proposal may bring a **vendor component** the library does not have
(#1953): a contract box (`box: 'component'`, `ns/name/vN/contract.yaml`) and,
optionally, a skin box (`box: 'skin'`, `ns/name/vN/skins/<skin>.svg`). Lint
checks the contract with the component rules, and `renderProposal` draws it
with the pasted skin. With no skin box, lint reports the missing skin as it
would in a checkout: L3, an error on the contract's box at its `skins:` line,
whose hint says pasting the skin fixes it. A clean proposal means what it means
in a checkout. Meanwhile `renderProposal` draws the part as its contract's
outline and elements, dashed, labelled "no skin yet", and adds no problem for
it. Three cases come back as problems on the box, from
`lintProposal` and in `renderProposal`'s `problems`, never as a throw:

| rule | severity | when | what happens |
|---|---|---|---|
| `bad-path` | error | the path is absolute, has `..`, `.`, an empty part, a backslash or a drive letter, leads out of the proposal, or is not where its box goes: a device or layout box at `<vendor>/<model>/<file>.yaml`, a component box at `<ns>/<name>/v<N>/contract.yaml`, a skin box at `<ns>/<name>/v<N>/skins/<skin>.svg` (each may start with `devices/` or `components/`) | not written, so not linted or drawn; the rest of the set is |
| `shared` | error | the box's checked path is in `std/`, `common/` or `generic/`, whatever the box | not used: a proposal never writes into a shared namespace. A missing shared part is brought as a shared candidate under the vendor (ADR 0003). A device that names the refused ref gets L5 from lint, and cannot be drawn |
| `library-has` | warning | the library already has the ref | set aside, and the library's part is used (ADR 0002), so the 3D indexes never meet two parts with one ref |
| `unsafe-svg` | error | a skin (any `.svg` of the set) holds markup outside the allowlist | removed before anything is written; one problem per element or attribute, at its line. A DOCTYPE, entity, processing instruction or a skin that does not parse refuses the whole skin, and the part is drawn skinless |

**A pasted skin is a stranger's file.** The assistant that wrote it read vendor
documents, so a prompt-injected page can plant markup in it. Every proposal SVG
passes an ALLOWLIST (`spec/tools/portrayal/proposal_svg.py`) before it is
written, whichever caller writes it: the elements `svg g defs symbol use title
desc path rect circle ellipse line polyline polygon text tspan clipPath mask
pattern marker linearGradient radialGradient stop`, their geometry, paint, text
and transform attributes, `data-*`, and `href`/`xlink:href` only as a
same-document `#id`. No value may hold `javascript:`, `expression(`,
`@import`, a backslash or a `url()` other than `url(#id)`. A clean skin is used
byte for byte. `renderProposal` then refuses (throws) a drawing whose faces or
dist SVG could run or load anything, whatever of the proposal put it there.

The 3D viewer reads face SVG through `@portrayal/kit/svg-inert`
(`setSvg(div, text)`, `inertSvg(text)`, `scrubSvg(root)`): parsed with
`DOMParser` as `image/svg+xml`, scripts, `foreignObject`, embeds, SMIL, `on*`
handlers, `javascript:` and outside hrefs removed, then imported. It also
removes XHTML and MathML elements, the attributes that load (`src`, `srcset`,
`poster` and the like), and any value or `<style>` with a backslash (a CSS
escape) or a function that takes a URL other than `url(#id)`. A host that puts
face SVG into its own page should do the same rather than use `innerHTML`.

`componentBoxes({answer, files, library})` lists the box pairs a page should
offer: one per ref the parts answer marks `new-vendor-component` or
`shared-candidate`, and one per
ref a device or layout box names that is neither shared nor in
`library.components` (the parts check's `components` list). Each entry is
`{ref, from: ['parts' | 'device'], contract: {box, path}, skin: {box, path}}`.

### Building in stages

A device is added one **build stage** at a time, and each stage ends in a
**stage review** by a person (spec #1984, ADR 0004). `createStagedBuild` holds
the proposal while it is built. It has no browser, storage or model in it: a
page or a command gives an agent the open stage's tools and passes each call
through.

```js
import { loadStages, createStagedBuild, replayRecord } from '@portrayal/kit/proposal';

const stages = await loadStages({ bundleUrl: '/dist/proposal/' });   // the build's stages.json
const build = createStagedBuild({
  stages,
  host,                                                              // what the page or checkout answers; below
  lintOptions: { bundleUrl: '/dist/proposal/' },                     // lintProposal's options
});
build.stage();      // {id, title, produces, instructions, tools, checks, review, state, attempts} or null
build.tools();      // [{name, description, inputSchema}] for the open stage
await build.call('set_device', { vendor: 'acme', name: 'sw-48', manufacturer: 'Acme', model: 'SW-48',
                                 form: 'fixed', document: 'sw-48.pdf', page: 1 });
                    // {ok: true, result}  or  {ok: false, refused: 'a sentence the agent can read'}
build.sources();    // the device, the facts, the gaps, the figure, what stops the work and what the person is told
build.stages();     // every stage in order: [{id, title, state: 'approved' | 'open' | 'review' | 'waiting' | 'left-out'}]
build.ports();      // every port by name, with the source the audit cited it from
build.finished();   // how the proposal is finished: {maturity, missing, unchecked, clean, faces}
await build.submit();              // runs the stage's checks: {ok, passed, failures, review, attemptsLeft}
build.review();                    // the open stage review, or null: {stage, passed, failures, shows, attempts}
build.verdict({ approved: true }); // or build.verdict({ notes: 'about 2 mm too wide' })
build.reopen('panel');             // the person opens an approved stage again
build.files();                     // the proposal so far: [{box, path, text}], for lintProposal and renderProposal
build.record();                    // the action record, plain JSON
const again = await replayRecord(build.record(), { stages });        // the same proposal, no model, no lint
```

**The stages are not in the kit.** They are defined once, in
`spec/schemas/build-stages.yaml`: what each stage produces, its instructions,
its tools, its checks and what its review shows. The instructions are a heading
of the modelling guide, and the build (`spec/tools/portrayal/proposal_stages.py`)
writes the section under it into `dist/proposal/stages.json`. The kit
implements each tool by name and each check, and throws on a definition that
names a tool it does not have. Twelve stages are defined: the sources and
the facts, the panel, the ears and the kits, the cutouts, the silkscreen and
the components for the front face; the rear's figure, cutouts, silkscreen and
components; the other four faces; and the audit.

**The sources and the facts** (#1992). Nothing about the device is given when
a build is made. The first stage's tools state it:

| Tool | What it does |
|---|---|
| `list_sources`, `read_page`, `look_at_page` | Read the person's documents through the host. What they return goes to the agent and is not kept in the record. |
| `set_device` | Names the device and says whether it is `fixed` or `modular`. The answer carries `inLibrary` and, when there is something to tell the person, `say`. |
| `set_fact`, `set_gap` | A fact with its `document` and `page`, or a fact no document states. One replaces the other. |
| `choose_figure`, `no_figure` | The figure of the front face, `face-on` or `angled`, or the statement that there is none. |
| `underlay_set_scale` to `underlay_status` | The source underlay's calls (below), on the chosen figure. |

`build.sources()` is `{device, inLibrary, facts, gaps, figure, noFigure,
unchecked, stops, notices}`. `figure.use` is `'measure'` once the figure is scaled,
proved, face-on by `underlay_orthographic` and placed with
`underlay_set_origin`; `'count'` for an angled figure or one the face-on check
fails; `'unsettled'` until then. `unchecked` is the sentence that marks the
front face, starting "Not checked against a drawing", or `null`. `stops` lists
what ends the work before anything is drawn, each `{id, says}`: today only
`'modular'`, a modular chassis. `notices` lists what the person is told and
may carry on past: `'in-library'`, a device the library already holds. The
library wins over a proposal with the same ref (ADR 0002), so the notice says
the library's device will be used in place of theirs. A page shows each `says`
to the person itself. The stage's review carries the notices
(`review.notices`), and approving it is the person's choice to carry on.

The stage's three checks are not lint. `facts` fails for each named fact that
is neither stated nor a gap. `device` fails until the device is named, and for
a modular chassis. A device the library holds does not fail it. `figure` passes for an
aligned figure, a figure marked for counting, or none.

**The ears and the kits** (#1994) follow the panel. `set_ears` says how the
ears are made: `built-in` (one piece with a face 480 mm wide or more),
`separate` (brackets on a narrower body, never drawn on the face), `behind` or
`none`, with the positions the guide names, the span and the colour where they
are stated, and the source. It is refused when the chassis width contradicts
it, and on a device that is not racked. `add_kit` and `remove_kit` list the
kits by ref. The statement is written to `provenance.ears`, and
`chassis.ears` and `chassis.kits` hold the rest. The `ears` check fails a rack
device until the ears are stated; it asks nothing of a device that is not
racked or of a file edited by hand, which the stage's lint check reads. A
`depth` override on a kit has no tool: write it in the file.

**The cutouts** (#1994) follow. `set_cutout` adds one opening to the front
face or replaces the one with the same id, `add_cutout_row` adds equal
openings on a pitch, and `move_cutouts` and `remove_cutouts` take a list of
ids. Positions are millimetres from the face's top-left corner, kept to three
places. Each answer has `face` and `box: {x, y, w, h}`, what a page outlines.
The checks are lint's: no two openings overlap (L39, errors only, because its
warning about an opening nothing fills is the components stage's work), and
each lies on the face (L150). A lint check with `severity: error` counts only
errors of its rules. A stage with no opening at all does not pass (#1995): the
`cutouts` check fails it until the face has an opening or `no_cutouts` says,
with the reason, that it has none. That statement is written to
`provenance.cutouts`, and adding an opening takes it back.

**The silkscreen** (#1995) follows. `set_legend` prints one legend, anchored
on its baseline; `add_legend_row` prints numbers on a pitch, each for the
opening of the same number; `set_mark` prints a line or symbol as path data
drawn from a point; `move_legends` and `remove_legends` take a list of ids.
Every legend and mark says what it is `for`: the id of an opening, a list of
ids, or `chassis`. The `legends` check fails one whose owner is no opening of
the face. Lint adds that nothing is printed inside an opening (L39, errors
only) and that each mark says what it annotates (L42). Lint's own test that a
legend sits beside the part it names (L14) needs the part, so it is a check
of the next stage.

**The components** (#1995) close the front face.

| Tool | What it does |
|---|---|
| `check_parts` | Runs the parts check on a parts list through the host and keeps the parts answer. Each call replaces the last. |
| `set_group` | Declares a group: `term`, `role`, the number it counts from, and what its members share. |
| `fill_cutouts` | Places one library part in each named opening, centred, under the opening's id, numbered in the order given. |
| `place_component` | Places one part. With no `x` and `y` a library part is centred in the opening of the same id. |
| `build_component` | Opens the side run that builds a component the library lacks: a new vendor component or a shared candidate of the parts answer. |
| `move_components`, `remove_components` | Take a list of ids. |

A part is placed only by a ref the parts answer gives: a settled line's ref,
a port line's form, or one of an unsure line's pick list. Centring uses the
host's `component` answer, `{size: {w, h}, opening?}`: a part that composes its
opening is centred by that opening, as L39 compares it.

A shared candidate (ADR 0003) travels with the proposal: once built,
`build.files()` holds its contract box and skin box beside the device.
`build.candidates()` lists `{ref, for, newStandard, marks, built}`. The answer
of `check_parts` and of `build_component` carries `say`, and the stage's review
carries `review.candidates` and a notice with id `shared-candidate`: a
candidate may be redrawn after the proposal is submitted. A page or a skill
tells the person once.

**A component the library lacks is built in a side run** (#1997). The parts check
answers such a part as `new-vendor-component` or `shared-candidate`. Both are
drawn parts in the vendor's namespace, so both are built the same way: inside
the components stage, through stages of their own, each with a stage review.
A shared candidate used to be handed in as two whole files; it goes through
the run now, and keeps its marks.

- `build_component({ref})` opens the run. From then on `build.stage()` is the
  run's open stage, with `part` (the ref) and `run` (`component`) on it, and
  `build.tools()` are that stage's. A tool of the device is refused with a
  sentence until the run ends. `build.stages()` gives the stage that opened
  the run the state `paused`.
- The run's stages are defined beside the device's, under `side-runs` in
  `build-stages.yaml` and in `stages.json`: `{id, title, opens, stage, stages}`.
  `submit`, `review`, `verdict` and the attempt limit work on them unchanged.
  A review carries `part` and `run`. A lint check of a run's stage counts only
  a finding on the files of the part being built.
- Approving the run's last stage answers `built: {part, run}` and
  `next: 'components'`. The part is then placed by its ref. With no `x` and
  `y` it is centred by its own size, or by the one opening it draws.
- `build.runs()` lists every run: `{part, run, group, for, marks, state: 'open'
  | 'left' | 'built', files, stages: [{id, title, state}]}`. `files` is where
  the part's contract and skin sit.
- `build.part(ref)` is the part as its tools hold it, for `reviewContent`.
- An action made inside a run has `part` on it. A verdict that ends a run has
  `built`.

| Stage | Tool | What it does |
|---|---|---|
| `part-body` | `set_part_body` | States the class, the size of the face, the source of the size, and whether the part is placed or seated. Writes the contract. |
| | `set_part_element`, `remove_part_elements` | An element is a box inside the face with an id. |
| `part-face` | `draw_part_shape` | A rectangle, an ellipse or a path, drawn in the order first made. |
| | `print_part_text` | Printed words, kept in the skin's `silkscreen` group. |
| | `move_part_drawing`, `remove_part_drawing` | Take a list of ids. |
| | `plain_part_face` | Says the face is a plain plate, with the reason. |
| both | `drop_component` | Gives the part up. Nothing of it stays in the proposal. |

The skin is written from the first call: the bare plate at the part's size,
with each element as a plain box under its id. So the body's review already
has a picture, and lint's L3 and L4 hold from the start. A shape with an
element's id is that element's drawing, and one with the id `body` replaces
the plate.

Leaving and going back. The person reopening a stage of the device while a
run is open leaves the run as it stands (`left`), and `build_component` goes
back into it. `build.reopen(stage, {part})` reopens an approved stage of a
built part. It is the person's to do, and it is refused unless the stage that
opened the run is the open one. The run's later stages are kept and checked
again, as the device's are.

A file of the part written by hand comes in with `submit({files})`, as the
device does. It stands in place of what the tools write, and the part's tools
are refused from then on. An approval pins the text of the files the stage
owns (`output` in its definition), and `check` and every later `submit` fail
when one changed without the stage being reopened. The kit writes these files
itself, so this needs no `outputs` from the caller.

Not built by tool: composing a library part into the new one (`parts:`),
`mates` with its connection point, relief, fields and power figures. The
skill writes those in the contract by hand.

The stage's checks, beyond the file's own: the `parts` check (every part
placed is one the parts check answered, and a part the library lacks is built
before it is placed); L39 in full, so a part with no opening and an opening left empty both
fail here; L150; L17 and L18; L14 and L21 for the legends; and L26. A lint
check may say `unless: new-standard-needed`. Then a finding on the files of a
part the parts check marked "new standard needed" does not fail it. That is
how L26, which lint raises on an opening backed by no standard, is allowed
for those parts and for no other.

`build.pointable()` lists what on the face a person can point at: each
opening, legend and part as `{kind, id, face, box, says}`, in drawing order.
`box` is in the face's millimetres, for a page to lay a hit area over, and
`says` is the name and figures the agent knows the thing by.

**The rear face** (#1996) is built after the front, by the front's stages
again. A stage says which face it builds (`face: rear` in the definition,
`stage.face` and `review.face` in the kit), the rear's stages offer the
front's tools with `same:`, and a tool writes the face of the stage that is
open. Every answer says which (`face`). Nothing of the front can be changed by
a rear stage: the front's stages are approved, and a tool is refused in the
words of the stage of the face being built.

| Stage | What it adds to the front's |
|---|---|
| `rear-panel` | The rear has a figure of its own: `choose_figure`, `no_figure` and every `underlay_*` tool work on the rear's underlay. `leave_face_out({face: 'rear', reason, note, wanted})` says no document shows the rear at all. |
| `rear-cutouts`, `rear-silkscreen` | The front's tools, writing `views.rear`. A rear with no opening says so under `provenance.rear-cutouts`. |
| `rear-components` | `set_bay({id, x, y, w, h, accepts, default?, group?, number?})`: a slot a supply or a fan tray slides into, filled from the library. Every ref in `accepts` is one the parts check answered, and `default` is one of them. `move_components` and `remove_components` take bay ids too. The front's components stage offers `set_bay` as well. A module the library lacks is built in its side run first: the rear's stage offers `build_component` too, the run pauses whichever stage opened it, and the `parts` check holds a bay to it as it holds a placement. |

`build.sources().faces` is `{front, rear}`, each `{figure, noFigure,
unchecked, leftOut}`; `figure`, `noFigure` and `unchecked` at the top are the
front's, as before. The parts check is kept for each face, so a rear parts
list does not replace the front's answer. `groups` is the device's: the rear
adds groups of its own, `set_group` refuses to rewrite one the front made, and
`groups` is the output of the last stage that writes it, `rear-components`.

**A rear no document shows is left out.** After `leave_face_out` for the rear
the device writes no `views.rear` and lists a gap (`what: rear-face`, with the
reason, the note and what is wanted). The rear's other three stages are then
passed over: `build.stages()` gives them `state: 'left-out'`, the next stage
to open is the four other faces, and a tool of theirs is refused with that
reason. Reopening `rear-panel` and choosing a figure takes it back.

**The other four faces** (#1996) are one stage, `faces`. `state_face({face,
empty})` states the top, bottom, left or right face: its size comes from the
chassis, and `empty` is the sentence, 40 characters or more, that says where
the face was looked for. `leave_face_out` leaves one out as a gap. The `faces`
check fails for each of the four that is neither.

**The audit** (#1996) closes the build.

| Tool | What it does |
|---|---|
| `cite_ports({face, ids, document, page, where?})` | Names the source of the listed ports. A port is a part placed on a built face in a group whose role is `traffic`, `fabric`, `management` or `stack-control`; its name is the group's `term` and its number. |
| `finish_proposal({maturity, missing?})` | Says how the proposal is finished and writes `maturity`. `modelled` is refused while a face is left out. A `draft` with no face left out has to say what is `missing`. |

The `ports` check fails while a port has no source. The `proposal` check
fails until the proposal says how it is finished, and on **every error lint
finds, of any rule**: a clean proposal lints with no error at maturity
`modelled`. A warning does not fail it. `build.ports()` is `[{face, id, name,
group, ref, source}]`. `build.finished()` is `{maturity, missing, unchecked,
clean, faces}`: `clean` is true once the audit passed at `modelled`, `missing`
lists each face left out and what the agent said, `unchecked` each built face
that was not checked against a drawing, and `faces` what became of each of the
six (`built`, `stated`, `left-out` or `waiting`). The audit's review carries
both, as `review.ports` and `review.finished`.

**The host** is the page or the checkout. `createStagedBuild({host})` takes
async functions for what the kit cannot know: `known(device)` (the library's
`{ref}` or `null`), `figure({document, page})` (`{width, height, dpi}` of the
rendered page), `list()`, `text({document, page})`,
`look({document, page, box})`, `parts({list})` (the parts answer, from
`partsCheck`) and `component({ref})` (a library part's
`{size: {w, h}, opening?}`, or `null`). A tool whose function is missing is refused
with a sentence, and one that throws refuses with its message. The answers of
`known`, `figure`, `parts` and `component` are kept on the action as `host`,
so a replay asks nobody.

**A tool is defined in one stage.** A later stage offers it again with
`same: <name>`: the panel stage has `underlay_measure` and `underlay_status`,
so measuring stays a tool after the alignment is approved and protected.

**What is refused.** `call` never throws on what an agent sends. It answers
`{ok: false, refused}` for a tool no stage has, a tool of a stage that is not
open yet, a tool of an approved stage, any tool while the stage waits for its
review, and arguments that do not fit the tool's `inputSchema`. A refused call
changes nothing and is still written to the action record.

**When a review opens.** `submit` runs the open stage's checks. A `lint` check
lists rule codes, and a finding of one of them, error or warning, fails it.
`lint` is `lintProposal` unless the caller gives its own
(`createStagedBuild({lint})`, a function from a file set to `{problems}`).
When the checks pass, the stage review opens. When they fail, `submit` returns
the failures and `attemptsLeft`. After the number of failed submissions the
definitions give as `attempts` (3), the review opens anyway with the failures
listed, so a person is never left watching an agent loop.

**The verdict.** `verdict({notes})` sends the stage back to open, and the
attempts start again. `verdict({approved: true})` closes the stage and protects
it: its tools are refused from then on. An approval is refused while the
review's checks fail.

**Reopening.** `build.reopen(id)` opens an approved stage again. It is the
person's to do, as a verdict is, and no stage has a tool for it. It answers
`{ok: true, reopened, closed, kept}`: `closed` is the stage whose waiting
review was closed, or `null`, and `kept` the approved stages after the
reopened one. Those stay approved and protected. The reopened stage's tools
work again and its output is no longer pinned. When it is submitted and
passes, the checks of each kept stage run again on the same files, from the
same one lint answer, and the review lists them:
`review.later` is `[{stage, passed, failures}]`. An approval then answers
`{ok: true, approved: true, next, returned}`, where `returned` names the
stages that failed. Only they come back to review; each keeps what it built.
This is also how the source underlay's alignment is corrected after the
sources stage was approved: reopen `sources` and its `underlay_` tools work.
It is refused for a stage that is not approved.

**The action record** is `{format: 3, device, actions}`; `device` is what
`set_device` last named, or `null`. The format (`RECORD_FORMAT`) goes up
whenever a recorded call would build a different proposal than it did, so a
record of another format does not replay: `replayRecord` throws, and
`recordRefusal(record)` gives the same reason as a sentence, or `null` for a
record this version reads. Format 3 is the facts written into the device file
(below). Each action is
`{stage, type: 'call', tool, args, ok, result | refused, host?}`,
`{stage, type: 'submit', passed, failures, review, later?}`,
`{stage, type: 'verdict', approved, notes, returned?}` or
`{stage, type: 'reopen', reopened}`, in the order they happened. A reopening
is recorded in the stage that was open when it was made (`null` when every
stage was approved).
`replayRecord` makes each call again with the host's recorded answers and
takes submissions and verdicts as recorded, so it needs no lint and no host. A
refused call and a reading tool are kept as recorded and not run. It throws when a call no longer answers as the
record says.

**What the documents said is written into the device file.** The sources
stage holds the facts, the gaps and where each was read, and `build.files()`
carries them wherever the device format takes a fact as the document states
it:

| What the stage holds | Where it is written |
|---|---|
| each part number in the `part-numbers` fact | a key of `part-numbers:`, with its document and page |
| a document `cite_document` called the datasheet | `datasheet:` (`title`, and `url` when a link was given) |
| every other document the build cites | `references:`, by title, or by the file's name when none was given |
| every fact as stated, with document, page and place | `provenance.facts.note` |
| a weight given in kilograms | `chassis.weight-kg`; any other weight, `attrs.physical.weight-note` |
| an airflow given as one direction | `chassis.airflow`; any other, `attrs.thermal.airflow-note` |
| the power as stated | `attrs.power.power-note` |
| each gap | an entry of `gaps:`, `reason: vendor-silent` |
| how each built face was checked: its figure and scale, or "Not checked against a drawing" | `provenance.front-face.note`, `provenance.rear-face.note` |
| the source `cite_ports` gave each port | `provenance.port-sources.note` |

The width, height, depth and rack units are the panel stage's (`set_panel`),
which states its own source. A power figure is not turned into `power-max-w`
and a device sold in two airflows gets no `configurations`: a maintainer
writes those. After a hand edit the file is the hand's, and a fact stated
later is in the record only. `build.sources().documents` lists every cited
document, `[{document, kind, title, link?}]`.

**A file edited by hand.** The procedure does not fix how an edit is made: a
page calls tools, a skill may edit `device.yaml`. `submit({files})` takes the
edited file set, `[{box, path, text}]` with this build's device box in it, and
it is the proposal from then on. The record gains
`{stage, type: 'edit', files}` before the submission, so a replay gives the
same files. **A hand edit is never dropped.** A tool that writes the device
file writes the whole of it from what the tools hold, so after a hand edit
such a tool (`set_device`, `set_panel`, `set_ears`, the kit and cutout tools)
is refused with a sentence that says to make the change in the file. A tool
that writes no file, such as `underlay_measure` or `underlay_shift`, still
runs. A file handed in exactly as the tools wrote it is not an edit.

**An approved stage is protected from a hand edit too.** A stage's definition
lists the keys of `device.yaml` it owns as `output:` (the panel:
`chassis.width`, `chassis.height`, `chassis.depth`, `chassis.ru`,
`chassis.mount`, `views.front.size`). Give the build `outputs`, a function
from a file set to `{<stage id>: {<key>: value}}`, and a submission that
passes records the stage's output (`review.output`, and `output` on the
record's submit action); the approval pins it.
`await build.check({files})` then answers
`{ok: true, passed, failures, approved}`: a failure for every key of an
approved stage that changed, each with `check: 'approved-output'`, the `stage`
and a `message` that names the key and both values. With no `files` it
compares the build's own. A check asks no lint and writes nothing to the
record. An approved stage whose output was never recorded fails the check
with that reason. In a checkout, `outputs` is `proposal_stages.py --outputs`;
a page that only calls tools needs none, because the tool is refused. With
`outputs`, `submit` runs `check` too, so a stage is not submitted over a
changed output of an approved one. The sources stage owns `name`,
`manufacturer`, `model` and `profile`, pinned before any file is drawn.
`build.pins()` is `{format: 1, device, approved: {<stage id>: output}}`: what
each approved stage's review showed, with nothing of the machine in it.
`python3 -m portrayal.proposal_stages --check pins.json --library library`
gives the same answer as `check` from that file alone, with no record and no
Node, and exits 1 on a change. Nothing commits the pins, so CI does not run
it.

**In a checkout** the same module runs as `node spec/tools/stage.mjs`
(`definition`, `start`, `status`, `call`, `submit`, `verdict`, `reopen`,
`files`, `check`, `pins`, `review`). It reads the definitions from the two source
files, runs the library's lint as Python, and keeps the build as an action
record in the file `--record` names. As the host it answers `known` from
`library/devices` and `figure` from the PNG or JPEG named with `--figure` on
the `choose_figure` call; it holds no documents, so the reading tools are
refused there. `submit --from <library folder>` submits
the device as it was edited there, `check --from <library folder>` exits 1
when an approved stage's output changed, and `review --out <page.html>` writes
the local page of the open stage review (below).
`replay --record <unzipped>/record.json --proposal <unzipped> [--out <library
folder>]` takes in a proposal the Add a device page zipped: it replays the
record with no model and no document, compares what it builds with the zip's
files, and exits 1 naming each file that differs.

**Facts a page and a checkout both ask of the kit.** Each is stated once here,
so a host does not retype it:

| Export | What it is |
|---|---|
| `knownDevice(devices, {vendor, name, manufacturer, model})` | The library's entry for a device, `{ref}` or `null`. `devices` is `[{ns, name, manufacturer, model}]`: the build's `devices.json` on a page, the device files in a checkout (`libraryDevices()` in `stage.mjs`). A device is held when its folder is, or when one of the same maker and model is under any folder. A host answers `known` with it, so both stop at the same devices. |
| `citedAt({document, page, where?}, name?)` | A citation in words: `sheet.pdf, page 3, table 2`. `name` marks the file name up for a reader that wants it marked. The device file, a stage review and the page's `SUBMISSION.md` all word a citation with it. |
| `agentRules(stages, stage?)` | What every agent connection tells its AI: `{rules: [{id, says}], rear}`. It reads `agent` of `stages.json`, which `build-stages.yaml` states beside the stages (ADR 0004). `rear` is the sentence a stage with `face: rear` adds, and `''` otherwise. A connection adds only how its own AI loops and answers. `stage.mjs status` prints the same sentences as `rules`. |
| `RECORD_FORMAT` | The format of the action record. A page that saves a record keeps this number, not a copy of it. |

**The rear has no ears stage.** The spec runs the panel to the components again
for the rear, and the definitions run four of those five. The ears and the kits
belong to the chassis, are written under `chassis`, and are stated once by the
front's `ears` stage. The rear's size is the chassis's too, so `rear-panel`
proves the rear's own figure and writes no size. `build-stages.yaml` records
this in its own comment.

`createStagedBuild`, `replayRecord`, `recordRefusal`, `RECORD_FORMAT`, `loadStages`, `knownDevice`, `citedAt`
and `agentRules` are part of the contract
of `@portrayal/kit/proposal`, with the shapes above. `proposal-stages.js`, the
module behind them, is not exported on its own.

### The source underlay

A **source underlay** is a face-on figure from the sources, scaled to
millimetres, that a proposal is built over (#1987, spec #1984). The scaling
code was written in the site and lives here since #1993, so the Add a device
page and a checkout's local review page use one copy.

```js
import { createUnderlay, callUnderlay, CALLS, underlayLayer, underlayTree, markup } from '@portrayal/kit/proposal';

const u = createUnderlay({ width: fig.width, height: fig.height });   // the rendered figure, in pixels
u.setScale({ fit: [{ a, b, mm }], proof: { a, b, mm } });             // points in figure pixels
u.setOrigin({ x, y });                                                // the pixel at the face's top-left corner
u.status();     // {width, height, pxPerMm, rescaled, proof, orthographic, measurable, why, placement}
const g = underlayLayer({ href, placement: u.placement(), grid: 10 }); // <g class="source-underlay">, DOM
const text = markup(underlayTree({ href, placement: u.placement() })); // the same group as SVG text
```

Every call takes and returns plain JSON, and one that cannot do what it was
asked answers `{ok: false, error}`; none throws. `CALLS` maps each name to a
line saying what it is for, and `callUnderlay(u, name, args)` runs one by name.

| Call | Arguments | Returns |
|---|---|---|
| `setScale` | `{fit: [{a, b, mm}, ...], proof: {a, b, mm}}` | `{ok, pxPerMm, residuals, proof: {mm, measured, error, errorPct, allowed, ok}, error?}` |
| `measure` | `{a, b}` | `{ok: true, mm, dx, dy}` |
| `orthographic` | `{box: [x0, y0, x1, y1], width, height}` | `{ok, verdict: 'measure' \| 'count', pxPerMm: {x, y}, disagreementPct, message}` |
| `setOrigin` | `{x, y}` | `{ok, placement}` |
| `shift` | `{dx, dy}` in mm | `{ok, placement}` |
| `rescale` | `{factor, about?}` | as `setScale`, plus `placement` |
| `status` | none | the status above |

- The scale is one px/mm for both axes, least squares through zero over the
  fitted features. It is proved on a second known size the fit did not use:
  inside 1% of that size, and never tighter than two pixels.
- `measure` is refused until a scale is set and its proof passes, and again
  once `orthographic` has said `count`. The verdict turns at 2%, as Gate 1 of
  the modelling guide does.
- `placement()` is `{x, y, width, height, mmPerPx}`: the figure's box in the
  model frame, which is millimetres from the face's top-left corner. A face is
  drawn in the same frame, so a model laid over the group lines up.
  `toMm(pixel)`, `toPx(point)` and `state()` (which `createUnderlay` reopens)
  are on the object too.
- The drawing is made once, as a tree of `{tag, attrs, kids}`
  (`underlayTree`). `underlayLayer` and `underlaySvg` make DOM nodes of it and
  take `document` as an option; `markup` makes text. The grid is
  `<g class="underlay-grid">`: a `<line data-mm-x>` or `<line data-mm-y>` every
  `grid` mm, class `major` on every fifth with its millimetres as text. The
  page styles the lines.

Opening a PDF or an image and rendering it to pixels is the page's work and
stays in the site.

### What a stage review shows

`build.review().shows` lists what a stage review puts in front of the person.
`reviewContent` makes those things, for the page and for a checkout alike:

```js
import { reviewContent, stagePicture } from '@portrayal/kit/proposal';

const content = await reviewContent({
  review: build.review(), files: build.files(),
  render: renderProposal,                              // (files, options) => the renderProposal result
  sources: build.sources(),                            // the facts and the figure
  href,                                                // the front's figure as this page can show it, or null
  hrefs,                                               // {front, rear}: each built face's figure, where it has one
  part: build.part(build.review().part),               // for a review of a side run's stage
});
content;   // {stage, face?, passed, failures, attempts, shows: [{id, says, ...}], later?, part?, run?}
```

| `shows` id | What the entry gains |
|---|---|
| `facts-table` | `facts`: `[{name, value, source}]`, the device and each fact, `source` being "document, page N". `gaps`: `[{name, note}]`. `stops`: the sentences that end the work. `notices`: the sentences the person is told and may carry on past. |
| `figure-alignment` | `figure`: `'under'` with `picture` (the figure in millimetres, with `<rect class="face-outline">` where the face lies), `'beside'` with `beside: {href}` for a figure used for counting only, or `'none'`. `note` is the "Not checked against a drawing" sentence, or `null`. `figures`: where the figure is from, its scale, its proof and what it is used for. |
| `panel-over-underlay` | `picture`: one `<svg class="stage-picture">` as text, the front face over the underlay. `figure`: `'under'`, `'beside'` or `'none'`. `beside: {href}` and `note` when the figure is not under the model. |
| `panel-figures` | `figures`: `[{name, value}]`, the chassis width, height, depth, rack units, mount and source. |
| `ears-and-kits` | `figures`: how the ears are made (built into the face, separate, behind, none, or that the device is not racked), the span, each position, each kit and the source. Read from the drawn device, so a file edited by hand shows what it says. |
| `ears-face`, `cutouts-over-underlay` | As `panel-over-underlay`. |
| `cutouts-count` | `figures`: the number of openings, then each one's shape, size and place by id. |
| `part-outline`, `part-drawing` | For a review of a side run's stage. `picture`: one `<svg class="stage-picture part-picture">` as text, the part's skin alone in its own millimetres. `figure` is `'none'`. |
| `part-figures`, `part-shapes` | `figures`: what the part states (class, size, source, elements), and each shape and text of its face in drawing order. Needs `part: build.part(review.part)`. |
| `legends-over-underlay`, `components-over-underlay` | As `panel-over-underlay`, with the printing drawn. |
| `legends-list`, `components-list` | `figures`: each legend and mark; each part, each bay with the module in it, each group and each shared candidate. |
| `faces-list` | `figures`: the top, bottom, left and right faces, each with its size and its `empty:` sentence, or why it is left out. |
| `ports-by-name` | `ports`: `[{face, id, name, part, source}]`, `source` being "document, page N, where" or `null`. |
| `faces-beside-sources` | `faces`: one entry for each built face that is drawn, `{face, model, figure, source?, beside?, note}`. `model` is the face alone. With `figure: 'matched'`, `source` is the figure cut to the same box, so the two pictures hold the same millimetres. `'beside'` hands the figure back as it is, and `'none'` has only the note. |
| `device-3d` | `three`: `{device, config, dist}`, what `proposalDist` and the kit's viewer take. `missing`: the faces the proposal does not draw, and `note` saying so. |
| `proposal-state` | `figures`: how the proposal is finished, what is missing, and each face with the "Not checked against a drawing" sentence where it has one. |
| any other | `undrawn: true`. Say so on the page; never show an empty box. |

- `reviewContent` asks `render` for the drawing with
  `{without: ['silkscreen']}`, because the panel is compared bare. In a
  checkout that is `proposal_render.py --without silkscreen`, and in the
  browser `renderProposal` leaves it out the same way.
- **A review is of one face** (#1996). `review.face` is `'rear'` for a rear
  stage, and every picture and list is then the rear's, over the rear's own
  figure (`hrefs.rear`). The audit reads both.
- The figure goes under the model only when the sources stage settled it for
  measuring (`sources.figure.use` is `'measure'`). A figure that may only be
  counted on comes back `'beside'`, and with no figure `figure` is `'none'`;
  either way `note` is `sources.unchecked`, which starts "Not checked against
  a drawing".
- `later` is `review.later`, for a stage that was reopened: what each approved
  stage after it answered when its checks were run again. A page says which
  of them an approval will send back.
- Without `sources`, `underlay: {href, status}` gives a figure directly and
  `status.measurable` decides.
- `stagePicture({face, underlay: {href, placement}, grid})` is the picture
  alone. The face is nested at its own viewBox, the underlay group is drawn
  before it, and the picture's box holds both. It is text; a page parses it or
  sets it as markup, and styles `.stage-model` (the fade) and the grid.

The local page a checkout writes (`node spec/tools/stage.mjs review`) wraps
this content in one HTML file that loads nothing but the figure.

## three.js

`viewer3d.js` and `share.js` import `three` and `three/addons/` as bare
specifiers, and nothing here resolves them — supply either an import map:

```html
<script type="importmap">
{ "imports": {
  "three": "https://unpkg.com/three@0.161.0/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.161.0/examples/jsm/"
}}
</script>
```

…or a bundler that can. It is a peer dependency, and an optional one: the 2D
half (`shell`, `marks`, `states`, `relief`) does not touch three.

## Status

Lives in the Portrayal repo for now. It has no dependency on anything outside
`dist/`, so it can move to its own repository whenever that is wanted — that is
what the artifact contract and `spec/tests/test_artifact_sufficiency.py` exist
to keep true.

Apache-2.0, same as the rest of the repository.
