# Modelling a device

## Start here

This page is long. Read this section first. Then read each stage's section as
you reach it.

**The order of the stages.** A faceplate is made in a fixed order, and you model
it in that order. Do not start a stage until the previous one has been checked
against the reference.

1. [Before you draw anything: sort the sources](#before-you-draw-anything-sort-the-sources)
2. [Stage 1: the panel](#stage-1-the-panel)
3. [After the panel: the ears and the kits](#after-the-panel-the-ears-and-the-kits), for a rack device
4. [Stage 2: the cutouts](#stage-2-the-cutouts)
5. [Stage 3: the silkscreen](#stage-3-the-silkscreen)
6. [Stage 4: the components](#stage-4-the-components)
7. [Gate 4b: every port is usable](#gate-4b-every-port-is-usable)
8. [Gate 5: audit against the source, twice](#gate-5-audit-against-the-source-twice)

**The sentence Gate 5 asks for.** A model that cannot produce it is not
finished, however green it lints. Gate 5 states it:

> I put the render beside the reference at matched scale, and here is what it
> showed.

**The maturity levels.** The table is in
`.claude/skills/portrayal-model-device/SKILL.md`. Claim the lowest level that is
true.

- `draft`: anything still being drawn, including a face with no source yet. A
  draft is welcome.
- `modelled`: every face is sourced. Each figure has provenance, and each face
  is drawn or says it has nothing on it.
- `verified`: no `estimated` value anywhere in the assembly, components
  included.

**The finishing steps.** A device that lints is not done. The finishing steps
are in [`AGENTS.md`](../AGENTS.md) and in the Submit table of
[the skill](../.claude/skills/portrayal-model-device/SKILL.md).
[CONTRIBUTING](../CONTRIBUTING.md) has the commands. When a figure or a lint
warning behaves oddly, [modelling-pitfalls.md](modelling-pitfalls.md) probably
already explains why.

A faceplate is made in a fixed order: the sheet metal is sized, it is punched,
it is printed, and only then are the parts installed. Model it in that order,
and do not start a stage until the previous one has been checked against the
reference. Every serious defect this library has shipped came from skipping
that check: terminals drawn where breakers were, fifty-four ports that all read
"SFP module", a chassis twelve percent too wide because a page margin was
measured as metal.

You will produce `library/devices/<vendor>/<model>/device.yaml` in the
canonical shape at the end of this page, linting clean at `maturity: modelled`,
and one sentence: *I put the render beside the reference at matched scale, and
here is what it showed.* A model that cannot produce that sentence is not
finished, however green it lints. [CONTRIBUTING](../CONTRIBUTING.md) has the
commands; this page is the method. When a figure or a lint warning behaves
oddly, [modelling-pitfalls.md](modelling-pitfalls.md) probably already explains
why.

Each lesson here is written as a rule and the check that holds it. Where a
measured table or a named example appears, it is there for one of two reasons.
A table of measurements keeps its sources, because a number nobody can trace
is a number nobody can use. An example marked *Illustration* is a case where
the bare rule would read as over-caution; you do not need to know the device
to follow the rule above it.

## Before you draw anything: sort the sources

Each kind of source may answer only certain questions. Mixing their roles is the
most repeated error in the library.

| source | authoritative for | never use it for |
|---|---|---|
| **datasheet / spec table** | overall dimensions, RU, weight, port counts, the box's own power figure | positions; per-module power, which it almost never carries |
| **install guide figure** | *what* is on a face and *how it is arranged*; port order; legends | absolute geometry: these figures are schematic and their aspect is wrong |
| **install / reference guide appendix** | per-card and per-fan-tray power, and the ambient each figure assumes | anything the datasheet answers better |
| **mechanical drawing** (vendor's, or hand-built from the hardware) | size and placement of every feature | colour, legend text |
| **vendor 3D model** (GLB/glTF, STEP, USDZ) | size and placement of every feature, at CAD truth | which of two adjacent lamps belongs to which port, and anything the geometry does not name |
| **photograph** | colour, finish, construction, confirmation of everything above; counts | measurement, unless something of known size is in frame |
| **standards registry** (`spec/schemas/standards.yaml`) | cage and connector sizes | anything vendor-specific |

Write the source list into `provenance:` first, before a single number. Every
number you write afterwards names its source at the moment you write it. That is
what makes `maturity` honest, and what lets the next person know which figure
to re-measure when something is wrong.

An entry is `{confidence, note}`, not a sentence. The `note` is the prose - what
you read and out of which figure - and `confidence` is the word, so that a rule
can ask what previously only a reader could answer. The eight words, used
verbatim: `datasheet`, `drawing`, `measured`, `photo-measured`, `registry`,
`borrowed`, `estimated`, `known-wrong`. Anything `estimated` keeps the device out
of `verified`, and L15 now reads both the word and the note, so burying
"estimated" in the middle of a paragraph no longer hides it.

**Omit `confidence` rather than guess at it.** It is optional for exactly this
reason: a figure whose standing you do not know is a figure whose standing
nobody has written down, and L93 counts those so they can be worked through. A
word chosen to make the count go down is the one outcome this field is against.

### A vendor 3D model outranks every figure. Look for one first.

Product pages increasingly embed a 3D model to drive an in-page viewer, and it
is often an export of the actual CAD: one mesh per physical part, at millimetre
scale. Where one exists, port pitch, lamp positions, cage depths and screw
locations come off it directly and the panel gate below does not apply, because
there is no projection to be wrong about. Look on the product page for `.glb`,
`.gltf`, `.usdz` or a `model-viewer` element before concluding you only have
figures. `spec/tools/intake/glb_parts.py` lists a model's parts with their
world-space boxes.

Expect the datasheet's overall dimensions to disagree with the CAD body, and
read the shape of the disagreement. If the three deltas are unequal per axis,
they are protrusions and mounting furniture outside the metal (handles, jack
noses, feet) and the CAD body is what you model. If they are equal, you have a
scale or unit error and must stop.

What CAD cannot tell you is anything with a name rather than a shape: which of
four adjacent lamps serves which cage, what an unlabelled boss is for. Geometry
has no labels. Those stay `vendor-silent` gaps no matter how good the mesh is.

### The figures are already in the documents you hold. Extract them first.

Before searching the web, and before declaring a vendor silent about what a face
looks like, pull the figures out of the PDFs you have staged. Two vendor lines
and some 250 components were modelled here before anyone did, and the documents
turned out to hold over two thousand captioned figures: faceplate elevations
with every port numbered, isometric drawings showing ejectors and rails, LED
callout tables sitting under the drawing that names them.

`spec/tools/intake/extract.py` converts a PDF into `working/images/<stem>/`
with each figure beside its caption, page and section. Use it rather than
`pdfimages`: a figure without its caption is an image; a figure with "Figure
27: 1-Port 100-Gigabit Ethernet Modular Port Adapter with CFP2" is evidence.

Two habits that keep the extraction honest:

- **Save every picture first and classify second.** A filter that drops
  pictures by size is shaped like the last vendor you looked at. A 1RU
  faceplate is too short for a figure and too wide for a banner, so a size
  filter drops it, and a datasheet that then returns zero figures reads exactly
  like "this vendor published no pictures". Keep the rejects on disk and look
  at a sample of what you dropped.
- **A negative answer is only as good as the extraction's coverage.** Count
  `^Figure \d+:` in the document's text and compare it with what you captured.
  "No figure for this part" means something very different at 62 of 62 than at
  39 of 62.

### A vendor stencil is a diagram symbol, not a drawing of the product

Visio stencils are vector, they carry connection points, and they are the
fastest thing in the box to measure. They are also drawn to be legible at
rack-elevation size in someone's network diagram, and they are simplified in
ways that look complete. Get a product photograph or a vendor render and check
the stencil against it before you place anything.

A stencil drops repeated features (one vent drawn of several), moves lamps to
where they read well, and rounds the outline, and each omission shifts
whatever sat beside it. None of that is visible without the photograph: a model
built from a stencil alone renders plausibly and passes every gate.

What a stencil is good for: marks it shares with the photograph (brand, model,
hazard symbols) confirm its scale, and its connection points show whether
adjacent cages abut, which is the difference between composing ganged cages
and composing single cages that overlap. Use it as a second opinion and as the
source of connection points; never as the only thing you looked at.

Find the datasheet dimensions first; they settle the scale of the stencil.
Check the axis labels rather than trusting them: a size row can be transposed,
and the rack-unit height says which of the three numbers is the height.

*Illustration.* The Smartoptics DCP-404 was first built from its stencil. It
came out with one vent feature of seven, a single status lamp far right where
the unit has two lower left, traffic lamps under the cages where the unit has
them beside the Tx/Rx captions, the port block 16 mm off because the stencil
dropped the vent column that pushes it right, and a face height of 41 against a
real 44, so every y was six percent short. The stencil still agreed with the
photograph on the brand, model and hazard marks to a millimetre. The datasheet
for the same unit reads "Size (WxDxH) 44 x 205 x 270mm", which is transposed.

### A figure's own aspect tells you whether to trust it

Before taking any fraction off a drawing, measure the drawing against something
you already know, usually the part's own outline against its contract size.
These three were measured, and each keeps its source:

    Casa BDM      figure aspect 12.54   real 11.34      10% out
    Casa PEM      isolated part drawings                10% out
    Cisco SPA     plate against subslot band             4% out

At four percent you can take fractions along the good axis. At ten you cannot
take absolute scale at all, and you should say so rather than quietly using it.

A round feature that reads two different sizes is measuring the drawing, not
the feature. A lamp 15 px across and 17 px down is not two candidate diameters;
it is one drawing twelve percent out in aspect. Leave the diameter alone and say
why. Take proportions on the axis you can anchor, and only that one: where a
contract holds a trusted height and no equally trusted width, fix the y, leave
the x, and say which is which.

### Use every image you have, not the first one that answers

Guide art is often a mock-up rather than a finished unit and shows placeholders
where the real part has hardware. On one router the guide drew plain diamonds
along the rear where the real chassis has rivet heads, and two more where the
real device has a two-hole grounding plate under an earth symbol. Vendor stock
renders are a third source again and may show a different SKU: a stock rear
showed an AC supply where the unit in hand was DC.

Check the guide figure, the vendor's stock renders and the photographs of the
real device before drawing anything. Where they disagree, the real device wins,
and say so in provenance. Where they differ because they are different
variants, model both, usually as skins of one shell. A photograph with a ruler
in it is a measurement: two close-ups of that router had a tape measure lying
beside the part, which turned two estimated depths into measured ones.

**Measure pitch from flat features, never from projecting ones.** In any image
with perspective, a feature that stands out of the face is seen at a different
angle in each repeat, so its drawn width shrinks across the frame while a
feature painted flat on the same face does not. Five identical modules gave
handle widths of 10.4, 8.8, 6.6, 5.0 and 4.7 because the handles project 25 mm;
the flat badges beside them held constant width and gave a pitch of 52.49
against 52.45 from a second image. The monotonic shrink is the tell: if a
repeated feature's measured width slides in one direction across the frame, you
are measuring the projection. Switch to a badge, a legend, a lamp, a screw head,
and corroborate in a second image.

**Measure the repeating features twice, from two different images.** Edge
detection can take the internals of a feature for its outline (the bars of a
grille for the edge of the fan), and a row that is evenly spaced then measures
uneven. A second image of the same face, such as the photograph of another
power variant, shows the even layout at once. Check that every image you
staged for a face has been opened before you accept an odd spacing.

**A figure in the right document can be a picture of the wrong product.** Where
a vendor ships near-twin models, its documents get illustrated with whichever
artwork existed first. One guide's port figures, its datasheet's views and all
three product renders lettered the faceplate with the sibling's model number,
while the dimensions, port table and LED table in the same guide were written
for the device on the cover. Read the model name printed in the artwork and
check it against the document you found it in. When they disagree, the text is
usually the device you want and the geometry may or may not be; say which parts
you took from which.

**Implausibility is a failed check, not a finding.** If a measurement produces
a layout no real device has (staggered fans, an off-centre lone port, a slot
pitch that changes halfway) re-measure before you write the provenance
sentence. An uneven fan row has survived every gate here because the provenance
asserted it confidently. A confident sentence is what makes an error permanent.

### Before you write "no document states this", run two searches

"Not in the document I looked in" and "not in anything I hold" are different
claims, and the second is much stronger. Writing the second while having checked
only the first happened seven times in one vendor's set here, every one found
later by somebody searching differently, and every one had a well-written
paragraph of provenance explaining a silence that was not there.

- **Search every document for the field name, not the part number.** Searching
  for a card by its part number finds release notes. Searching for `Power
  consumption` finds the data sheet for that card, with the dimensions, depth
  and weight a component had been carrying as "not stated anywhere". Do the
  same for `Physical dimensions` and for any wattage figure; the answer is
  usually in a document about a different part.
- **Check whether an older revision carries a table the current one dropped.**
  Vendors delete content between revisions. One line-card installation guide
  replaced its entire per-part dimensions table with a sentence pointing at a
  URL; the older revision of the same guide still has the table. And note how
  that one defeats a search: the newer guide still has a section headed
  "Ethernet Line Card Physical Dimensions". When a heading promises exactly
  what you are looking for, read the section rather than trusting the heading.

Then record which searches you ran, not just the conclusion. "Table 35 has no
row for any 5th-generation card, and no data sheet carries one either" is a
statement somebody can check and overturn. "No document states this" is not.

### Before you write "the artwork prints no X", render it

Text extraction finding nothing and the drawing printing nothing are different
claims, and outlined glyphs make the first look exactly like the second. One
master printed all twelve of its port numerals as outlined glyphs and the
extractor returned none of them, so a first draft asserted the card numbered no
ports. Render the master and look at it before any claim about what a drawing
does or does not carry. What the extractor missed is usually recoverable once
you know it is there: numerals as small dark boxes, indicators as triangles,
lamps as stroked circles that appear in no filled-shape list.

Reference material stays in `working/`, which is gitignored. Transcribe facts;
never copy a datasheet, stencil, photograph or CAD file into the library.

## Stage 1: the panel

Establish `chassis.width/height/depth` and each view's `size`.

- **The rack face is not the chassis.** The modelled body is the metal between
  the ear fold lines, and ears are never drawn on the face, neither bolt-on
  ones nor integral flanges. A viewer that wants ears asks for a generic pair,
  which is sized from `chassis.ears` (see the step after this stage). A
  19-inch / 482 mm figure includes them; so does a spec table
  that calls the chassis 19 inches, and a body modelled wearing its flanges
  passes every other gate. Measure between the folds, record
  the ear extent in provenance, and subtract it before laying anything out.
  Lint L43 warns when a front or rear face lands between 480 and 487 mm.
  A `mount: rack-face` part is the exception: it is a pair of ears and what
  hangs off them, so its ears are drawn and its face is the full 483.
- **How it mounts is `chassis.mount`:** `rack` (the default), `rack-face` (on
  the rail face at a rack unit, projecting outward: a lacer panel, a 5U finger
  bracket), `rack-side` (on the side of an upright, beside the rack, outside
  the rails: a full-height vertical cable manager), `din-rail`, `wall`,
  `ceiling` (fixes to a ceiling or hangs below it, its front facing down),
  `strand` (clamps to the support strand or cable of an aerial plant),
  `pedestal` (mounts on a pedestal or rod) or `desktop`. The first three
  state `ru`; the others do not (L125). A
  `rack-side` part is drawn as it stands, its front `w` across the rack's face
  direction and `h` the height it runs, so its front is portrait (L152).
  Which side of the rack it stands on is the lab placement's to say
  (docs/vertical-cable-managers-design.md).
- **Ears that carry parts are drawn.** When a flange holds a connector, a
  button or a lamp, the front is the 482.6 rack face and the flanges are part
  of it (#865). Check: a part is seated in the outer 25 mm of that face, which
  is what stands L43 down, and no generic ear is drawn for a front 480 mm wide
  or more.
  *Illustration.* The front of the Dell R740xd is the rack face, because its
  flanges hold a VGA connector and the power button.
- **A part that reaches beyond the rack face is a placement, and the reach is
  stated.** Place it at negative x, or past the width of the view, on a
  rack-face front, and state the reach as `chassis.overhang: {left, right}`
  (#865). Check: L150 refuses a part outside its face that the figure does not
  cover, and L151 warns when no part reaches it. Optional placements are not
  checked, and decor never is, since the renderer clips it to the face.
  *Illustration.* The end rings of the FS CMH-6DR1U cable manager reach 43 mm
  past each ear.
- **A body as wide as the rack, with its flanges folded back behind it, says
  `chassis.ears: behind`** (or `ears: {behind: true}`). Its 482.6 is the part,
  and `chassis.width` says so (#865). Check: L43 stands down, and the device
  gets no generic ear.
  *Illustration.* The FS USCMH-SFDABSB2U is a duct as wide as the rack, standing
  in front of the rails on flanges folded back behind it.
- **A plate whose ears are built into its face is drawn whole.** When the
  body itself is as wide as the rack (`chassis.width` of 480 mm or more), there
  is no narrower body to draw, so the front is the full plate with its rail
  holes. Check: L43 stands down only when `chassis.width` is that wide; a
  narrow body under a 482.6 front still warns.
  *Illustration.* A 1U blanking panel is one sheet, 482.6 mm wide, and its
  ears are the ends of that sheet.
- Take proportions from a figure only as fractions of a dimension you know from
  the datasheet. Two figures in one guide can disagree by twelve percent on
  absolute scale.
- Panel decor (vents, grooves, bezels) goes in `panel.decor`. It is what the
  metal *is*, never what is *installed on* it. If a rectangle has an identity a
  person could put a part number to (a cover, a door, a filler, a blank), it is
  a component in a bay, not paint. A rear cover drawn as a bare white decor
  rectangle is a box nobody can identify, because it appears in no component
  list.
- A cover says what it hides. A cover is a removable part that hides others (a
  bezel over drives, a filter cover over PSUs); its placement lists them in
  `hides: [...]`, beside any `for:`, and the compiler writes
  `data-hides="<id> <id> ..."` on its group. That attribute is how a consumer
  tells a cover from a screw or a ground stud, which carry `data-for` too. Name
  the placements and bays on the same face that the cover lies over, by id.
  Check: L196 refuses an id that names nothing on the face, one on another face,
  and one the cover does not overlap.
- A vent says it is one: `pattern: vent`, or `vent: <mm>` on a plain rect
  (the sheet's thickness, 1 if nothing states it). A dark rectangle with
  neither is a plate, whatever its colour. The declaration is what the lint
  rules about parts and legends sitting on air read (L44, L64), and it is
  what puts the opening on the INSIDE of the chassis in 3D: where an interior
  well (`relief: {walls: inside}`) has a side within 3 mm of a face, that side
  shows the face's declared vents, so with the cover off you can see where the
  air leaves. Undeclared, the wall is blank from inside.
- A vent whose openings no fixed tile draws (slanted slots, alternating
  chevrons) is `pattern: motif`. The face states the tile: `pattern-pitch` is
  its size in mm, and `pattern-cells` are the dark cells in it, each a closed
  polygon of points measured from the tile's top-left corner. Read one period
  of the vent off a straight-on source, not a guess at a lattice; `vent:`
  still makes it an air aperture, and the renderer refuses a point outside the
  tile.

**Gate 1: prove a figure can be measured before you measure it.** Render the
guide page at 400 to 600 dpi (`pdftocairo -png -r 600`), find the panel in it,
and compare its pixel aspect with the datasheet's width and height. If they
agree to about a percent the figure is orthographic and carries geometry, and
you can work off it at a known px/mm. If they do not, the figure is schematic
and you may take only fractions from it.

Photographs almost never pass this gate. A camera slightly above or to one side
foreshortens the face; a near-straight-on shot of a 2RU router measured 5.43 to
5.77 against a true 5.06 depending on where the edge was placed. Derive px/mm
on a photo twice, once across from the known width and once down from the known
height: if they agree the face is near-orthographic and you can measure it; if
they diverge you are looking at perspective.

When two drawings disagree, measure both against something that repeats. A
hand-built drawing and a vendor figure of the same chassis gave aspects of
0.694 and 0.758; counting slot pitch across each settled it in one step, because
the widths agreed to one percent and the heights differed by eight. A repeated
feature of known pitch is a ruler already in the picture.

Then render your own panel (`render.py --without silkscreen`) and overlay it. If
the aspect is wrong, stop; nothing downstream survives a wrong panel.

## After the panel: the ears and the kits

With the body sized, say how it attaches to a rack. This step is for a `rack`
device only (L125). The keys and what reads them are in
[rack-mounting-design.md](rack-mounting-design.md).

Read the rack-mounting section of the installation guide, the rail or
mounting-kit guide, any rail sizing matrix and the accessory table. Then write
two keys under `chassis`. This is an example, and `acme/rack-kit@1` is a
made-up ref: the library holds no kit yet.

```yaml
chassis:
  ears:
    h: 43.5                       # only when the ears do not span the chassis height
    y: 0.15
    positions:
      - {name: flush, at: 0, default: true}
      - {name: mid, label: mid-mount, racks: [2-post], part: {kit: acme/rack-kit@1, part: mid}}
  kits:
    - {ref: acme/rack-kit@1, supply: in-box}
```

Each of the twelve rules below has its check.

- **A position is written as the guide names it, and `at` only when a source
  measures it.** `name` is `flush`, `recessed`, `mid`, `rear` or `proud`, and
  the words of the vendor go in `label`. `at` is millimetres from the front of
  the faceplate back to the plane the ears bolt to, positive when the ears are
  behind the faceplate. Check: every `at` has a figure or a chassis drawing
  behind it, cited in provenance. A position the guide names without a number
  is written without one.
- **Two positions with the same name are told apart by `label`.** Check: L165
  is quiet.
- **The shipped position is the `default`, and there is at most one.** Take it
  from the figure that shows the ears as they come in the box, and cite that
  figure in provenance. Check: L160 passes, and the default sits beside that
  figure at Gate 1b.
- **A restriction the source states is written; one it does not state is not.**
  `racks` limits a position to `4-post`, `2-post` or `2-post-centre`. A
  position that needs a part other than the shipped ears names it as
  `part: {kit, part}`: the ref of a kit the device lists, and the id of a part
  of that kit. Check: L162 passes.
- **`h` and `y` are written only when the ears do not span the chassis
  height.** Without them the generic ear runs the full height. `color` is
  written only when the ears are not silver. Check: L164 is quiet, and the
  photograph shows ears shorter than the body, or of another colour.
- **Every kit the device takes is listed, and a kit is modelled once.** Each
  entry under `kits` has a `ref` and `supply: in-box` or `optional`, and
  `variant: reversed` for a kit that mounts the box ports to the hot aisle.
  A kit already in the library is referenced, never copied, because one rail
  serves many chassis. A kit that is not there is written as a `kind: kit`
  contract under the vendor namespace
  ([library/components/README.md](../library/components/README.md#rail-kits)),
  with its parts as ordinary components. Check: the accessory table has no
  kit SKU that `kits` lacks, L161 passes, and a search of the library for the
  kit SKU and its ranges finds no second copy.
- **A kit is listed, never placed.** It does not go in a view, a bay or a
  `parts:` list. Check: L5 and L10 pass.
- **A range that differs for this device is an override, not a second kit.**
  When the matrix gives this chassis another range, write
  `depth: {config, range}` on the reference. `config` is the id of the kit
  configuration, and `range` replaces its `depth` whole, so it has the same
  shape: one `[min, max]`, or the same hole types. Check: L163 passes.
- **A range comes from the newest source that gives it.** Convert inches to
  millimetres and keep the printed figures in provenance. Check: the
  provenance of the kit names every source that gives the range, with its
  date, and says which one lost.
- **The ears are not drawn, and `common/rack-ear@1` is not placed on a new
  device.** The face stays the metal between the folds. A generic ear is
  drawn from `ears.h`, `ears.y` and `ears.color`, or from the chassis height,
  only when a viewer asks for it. Check: `./build.sh --device <model>` output
  has no ears, and `render.py --with ears` shows one pair for a device that
  gets one. A device that
  still places `common/rack-ear@1` drops those placements, and states
  `chassis.ears`, in the change that next takes it to a major (#910).
- **What nothing draws or exports stays in provenance:** screw sizes, torque,
  install order, load ratings and the racks a vendor tested. Check: none of
  them is a key under `ears`, under `kits` or in a kit contract; the schema
  admits no such key, so L1 refuses one.
- **A guide that names no position and no kit leaves both keys out,** and the
  device opens a gap saying where you looked. Check: the gap names the
  document and the section.

**Gate 1b: the default position is the one in the figure.** Lint the device
(`./build.sh --device <model>`); L125 and L160 to L165 are clean, and so are
L155 to L159 for a kit you wrote. Then put the `default` position beside the
rack-mounting figure it came from, and each kit range beside the newest
source that gives it.

## A box that opens in two halves

A node that mounts on a strand or a pedestal opens like a clamshell: a base
that stays where it is bolted, and a lid that swings on a hinge. Say so under
`chassis` once the body is sized, and draw the open box as a view of its own.
The rules are L200 to L203 and what they check is in
[lint-rules.md](lint-rules.md); the format and what the build publishes are in
[format-stability.md](format-stability.md).

A two-half box, written out. The closed box is 200 wide, 100 high and 120 deep;
the base reaches 50 from the back to the seam and the lid 70 from the seam to
its own outer face, so the two add up to the depth:

```yaml
chassis:
  width: 200.0
  height: 100.0
  depth: 120.0
  halves:
    base: {outer: rear, stands: 50.0}
    lid: {hinge: top, angle: 110.0, stands: 70.0}
provenance:
  halves.base.stands:
    confidence: datasheet
    note: >-
      the maker's name for the document, its revision and the page that gives the base's depth
  halves.lid.angle:
    confidence: drawing
    note: >-
      the figure that shows the lid open, and the angle read from it
views:
  open:
    size: {w: 200.0, h: 230.0}
    components:
      bays:
      - {id: lid-bay, at: [20.0, 30.0], size: {w: 60.0, h: 50.0}, accepts: [acme/card@1]}
      - {id: base-bay, at: [20.0, 140.0], size: {w: 60.0, h: 50.0}, accepts: [acme/card@1]}
    regions:
    - {id: lid-half, half: lid, at: [0.0, 0.0], size: {w: 200.0, h: 110.0}}
    - {id: base-half, half: base, at: [0.0, 120.0], size: {w: 200.0, h: 110.0}}
```

- **Exactly two entries, `base` and `lid`.** The base states `outer`, the face
  that faces away from the lid (`front`, `rear`, `left`, `right`, `top` or
  `bottom`, as the views are named); the lid states its `hinge`, a face
  perpendicular to the axis of the base's `outer`, so not the face the halves
  stand along and not the back of the lid. `angle` is the opening in degrees,
  0 to 180. Every figure is a bare number. Check: L200 is clean.
- **`stands` is the depth of each half along the `outer` axis,** read from the
  maker's section drawing, not from the closed face. The two add up to the
  chassis dimension on that axis, depth for a front or a rear `outer`, width
  for a left or a right, height for a top or a bottom, within 2 per cent. Check:
  L203 is silent, or `provenance` says why the closed box is taller than its two
  shells.
- **The open drawing is a view of its own,** with a region for each half that
  states `half`. A bay belongs to the half of the one region whose box holds
  the bay's centre, and nobody writes it on the bay. Check: L201 and L202 are
  clean; in the build, each bay's group in the open view carries `data-half`.
- **A figure keeps its source in `provenance`, keyed by its path:**
  `halves.base.stands`, `halves.lid.stands`, `halves.lid.angle`. Check: each
  figure has an entry that names the document and the page.
- **A box that does not open states none of these keys,** and a closed drawing
  states no `half`.

What the lock asks for is in [format-stability.md](format-stability.md): stating
the halves on a released device is a minor, changing the base's `outer`, the
lid's `hinge` or the half a bay is in is a major, and a corrected `angle` or
`stands` is a patch.

## A housing with a stepped end

A cast or extruded housing whose end is not a rectangle (a narrower upper
casting, a flange across the whole depth, a narrower lower casting) states that
end once as `chassis.section` and draws its six faces as usual. The section is a
closed list of `[x, y]` points in millimetres in the right face's frame: x across
the depth from the front, y down the height from the top. It is the outline of
the whole housing, so the top and bottom edges run along the highest and lowest
things that stand on the casting. Write it clockwise as the right face looks on
the page, every edge horizontal or vertical, touching all four sides of the
`depth` by `height` box, with one edge on the top and one on the bottom. The
rules are L204 to L207 and what they check is in [lint-rules.md](lint-rules.md);
the format and what the lock asks for are in
[format-stability.md](format-stability.md).

```yaml
chassis:
  width: 600.0
  height: 288.0
  depth: 281.0
  mount: strand
  section:
  - [14.0, 0.0]
  - [250.0, 0.0]
  - [250.0, 132.0]
  - [281.0, 132.0]
  - [281.0, 155.0]
  - [253.0, 155.0]
  - [253.0, 288.0]
  - [28.0, 288.0]
  - [28.0, 155.0]
  - [0.0, 155.0]
  - [0.0, 132.0]
  - [14.0, 132.0]
provenance:
  chassis.section:
    confidence: drawing
    note: >-
      the maker's name for the document, its revision and the page with the end view,
      and how the profile was turned to the way the device is installed
```

- **The right face is the polygon and the left face is its mirror.** Each is drawn
  with the casting's outline and the corners the profile leaves empty are
  transparent. Draw the art of an end face inside the outline, one rectangle for
  each step is enough. Check: the build's right and left faces are paths, not
  rectangles, and the picture shows the steps.
- **Parts stay on the casting.** A part on an end face lies wholly inside its
  outline; a part on the top or bottom does not straddle a step of the body. Check:
  L207 is silent.
- **The box is still the box.** `width`, `height` and `depth` are the housing's
  bounding box and what the rack fit and the exports read. Check: the section
  touches all four sides, so L205 is silent.
- **Not with the other body keys.** A housing with a `section` is not racked and
  states none of `bevel`, `rounded`, `shell: sheet`, `ears`, `overhang` or `kits`.
  It may state `halves`; see "A housing that opens" below. Check: L206 is silent.
- **State where the profile came from.** `provenance` keyed `chassis.section`
  names the document and page, and says so when the drawing had to be turned to the
  way the device is installed.

**In 3D** the viewer builds the body as the section extruded along the width. Each
side facet takes the drawing of the face it looks toward, projected flat: a facet
facing up or down shows the top or bottom drawing, one facing the front or rear
shows that drawing at its own height. Check: look at the box from above, below,
the front and either end in the viewer; the steps stand out of the casting and
each end is its outline with clear corners. A part on the front or rear face stands
at the depth of the casting under the row of its centre; a part on the top or
bottom face at the height of the casting under the column of its centre; relief
`out` is measured from there. A part on an end face is not moved, the ends being
flat. Check: a plug on a recessed casting touches it from the side, and does not
hang in front of it. A front or rear part that runs across a step (for example the
flange) has two depths under it and takes the one under its centre row; lint does
not refuse it, so keep such a part wholly on one level.

### Ribs on the housing: `chassis.fins`

A housing whose casting carries thick ribs on its top or bottom states them as
`chassis.fins`, a list of rib fields on the section. A field is on the one edge of
the section that lies on the top or the bottom of the box (`on`; write the key
quoted in YAML, `'on': top`, because a bare `on` is read as true). It runs along
the length from `span[0]` to `span[1]` in millimetres from the left end and puts a
rib `rib` thick every `rib` plus `gap`, the first at the start of the span.

```yaml
chassis:
  section: [...]            # the twelve points above
  fins:
  - 'on': top
    span: [20.0, 587.0]
    core: 29.0
    rib: 7.0
    gap: 7.0
  - 'on': bottom
    span: [20.0, 587.0]
    core: 48.0
    rib: 7.0
    gap: 7.0
    steps:
    - {span: [20.0, 190.0], height: 48.0}
    - {span: [190.0, 420.0], height: 32.0}
    - {span: [420.0, 587.0], height: 48.0}
provenance:
  chassis.fins:
    confidence: estimated
    note: >-
      the maker's document and page with the end and side views, and which size
      figure the ribs are inside
```

- **`core` is the tallest rib's height.** It is the distance from the section's edge
  in to the casting's own surface, and the section's edge is the tip line of the
  tallest rib. So the box and every size stay as stated, and the ribs are inside
  them. Check: the section is at least as wide as its edge from the edge in to the
  core (L214 is silent).
- **The casting is cut back to its core, everywhere along the length.** In the end
  margins before the first rib and after the last one there are no ribs, and no
  casting above the core either. Check: from the right end the band between the
  core and the edge is drawn in a rib tone, standing for the first rib seen behind
  the cap.
- **`steps` set a stepped tip line.** Each step is a span and the height of the rib
  tips above the core surface in it. They tile the span exactly, and one is as tall
  as the core. A rib takes the height of the step whose half-open span `[from, to)`
  holds its centre. Check: L211 is silent; the front and rear outlines follow the
  steps, and the gaps between ribs are filled in the silhouette.
- **A rib is not a mounting surface.** A part on the front or the rear does not lie
  above a step's tip line or between the edge and the core (L216). A part on the top
  or the bottom stands on the rib tops, and the section rule judges it as before.
- **One inside field to an edge, at most 400 ribs a device.** Fields on one edge do
  not overlap; a field that cuts the casting back has the edge to itself. A leftover
  part of a pitch at the end of a span is a warning (L213).
- **Ribs that stand outside the stated size.** Where the maker's size does not
  include the ribs, a field states `outside: true`, a `height` and no `core`. The
  section's edge is then the casting's own surface and the ribs stand out of it by
  their step heights, up to 60 mm beyond the box. The box and every size read stay
  the casting's; the picture, the 3D scene and the camera fit include the ribs.
  Choose the reading by what the maker's figure includes, and say which in
  `provenance`. An outside field may not share an edge with an inside one.
- **Art stays inside the outline.** The front and rear outlines follow the steps,
  so a drawing painted across the whole rectangle covers the cut-back casting. Paint
  the art inside the outline and the compiled ribs over it.

**In 3D** the body is the section cut back to the core, with each rib a slab
standing on it up to its step height, all merged into one buffer. A part that slips
onto a field is read at the core line, where the casting's wall is. Check: look at
the box from the rear above, from the end and from below; the ribs read as thick
ribs on a casting, the ends are cut back, and the lower step lies below the tip line
of its neighbours.

### A housing that opens: `chassis.section` with `chassis.halves`

A housing with a section may state `halves` as a box does (the rules above, L200
to L203, still apply) and then opens in 3D as the stepped body in two parts, with
the ribs on the half they stand on.

```yaml
chassis:
  section: [...]            # the twelve points above
  fins: [...]
  halves:
    base: {outer: top, stands: 144.0}      # the seam is 144 down, inside the flange
    lid:  {hinge: rear, angle: 180.0, stands: 144.0}
views:
  lid-open: {...}           # drawn by hand, with a region for each half, as for a box
```

- **The base is the top or the bottom, the hinge a long face.** `base.outer` is
  `top` or `bottom` and `lid.hinge` is `front` or `rear` (L217). The housing is an
  extrusion along its length, so only a seam parallel to the length leaves each half
  a cut of the same end profile, and only a hinge on a long face is a line parallel
  to it.
- **`stands` places the seam.** The seam is the plane `base.stands` from the base's
  `outer` face, so the seam is that many millimetres down the section from the top
  (`top`) or up from the bottom (`bottom`). Put it where the maker's housing splits.
  Check: it lies in the flange, the widest part, or L218 warns; and it cuts the
  section in two parts that each have outline, so not outside the section, not
  exactly on a horizontal edge of it and not in the stretch the ribs cut back (L219).
- **The lid turns about the hinge-side edge at the seam.** The line is parallel to
  the length, at the seam, at the section's rearmost edge in that row for `rear` and
  its foremost for `front`. With a flange that is the flange's edge, which is where
  a maker's hinge is drawn. `angle` is 0 to 180 degrees and 180 when not stated.
  Check: open the box in the viewer at the angle the maker draws and see the lid
  turn about that edge.
- **What the open state shows.** Each half is a plain shell of the stepped body on
  its side of the seam, ribs and ribs that stand outside the box included, seen from
  both sides. The cut face is not drawn: you look into the shell through it, as with
  a box half. **The inside of a half, its rim, gasket groove, bolt lugs and the
  modules, is not drawn from the section; it is the authored open drawing's job**
  (the `lid-open` view and its regions), as for any box that opens. Bays appear as
  stand-in plates on the half that holds them. The camera frames both parts.
- **A device without a `section` is unchanged:** its halves are the two boxes they
  were.

**What is not there yet.** Relief taken from a rib and a section that varies along
the length come in later changes, so a modeller should not look for them.

### The housing seen from above: `chassis.plan-outline`

The section is one end profile run the whole width, so the housing seen from above is
always a rectangle. A cast housing has rounded corners and lobes. `chassis.plan-outline`
states the outline seen from above (a top view, not a bay's plan) as a list of bands:
each is a range of heights down from the top and a polygon in the top face's frame (x
from the left, y down the drawing, the rear at the top), clockwise with y down. The
bands tile the height from 0 to `height`, and one band `[0, height]` is a housing whose
outline is the same at every height. A rounded corner is its arc in short straight
steps; a lobe is its points. The section is the most the housing can be and the plan
only removes from it.

```yaml
chassis:
  section: [...]
  plan-outline:
  - heights: [0, 132]               # the upper casting, inset from the flange
    points: [[20, 43], [21.61, 37], ...]
  - heights: [132, 155]             # the flange, with a lobe on an end
    points: [[0, 32], [1.83, 22.82], ...]
  - heights: [155, 288]
    points: [[32, 37], [33.21, 32.5], ...]
```

Check: lint L220 to L225 (it needs a section; it is not on a rack device or with
`bevel`, `rounded`, `shell: sheet`, `ears`, `overhang` or `kits`; the bands tile; each
polygon is clockwise, simple, has no edge under 0.1 mm and lies inside the box; the
caps) and L226 to L234, which cut each band against the section. The key is shape, so
stating it on a released device is a major.

**What is left of the body.** A band's polygon is cut to the section's rows at the
band's heights: the plan only removes. A point within half a millimetre of a side of the
box or of a wall of the section is moved onto it before the cut, so a run measured a few
tenths inside a wall is the wall; L232 names each move over a hundredth of a millimetre.
The body that is left has to reach all four sides of the box (L226), so a lobe whose tip
stands where the section has no body does not count and the warning L231 names the lost
point. Where two bands meet at a height that is not a row of the section and their
outlines differ, the wall has a ledge in it (L233); a stretch of the section that no x of
the plan reaches is named by L234.

**How the faces follow it (2D).**

- **Top and bottom.** The faceplate is a path of the union of the bands' polygons, the
  corners transparent, with the same id `chassis-faceplate`. The bottom is its mirror in
  x, wound the other way so it stays clockwise. The step between bands is a line inside
  the outline, in a group `chassis-plan` painted over the art, so the face's own art has
  to stop at the outline: a rectangle of art across the whole face would paint the
  corners.
- **Rib stripes.** Each rib's rectangle is cut to the pieces of every band it crosses and
  joined into one path, with no clip element. A rib in several pieces gets ids `fin-3-a`,
  `fin-3-b`; a rib the plan removes is not drawn and keeps its number; L230 warns.
- **Front and rear.** The outline is the fins' silhouette cut to the x-extent of the body
  at each row of the section: an inset casting is narrower than the flange, and a rounded
  corner narrows the outline only at a row whose depth lies inside the corner. Where a
  row has several runs of x the outline keeps each, and does not close over the gap.
- **End faces.** An end face stays the section's silhouette (with its fins). The part of
  it where the plan leaves no cap, which is where a casting is inset from the end, is
  shaded in the plain tone, so you can see where a part cannot stand.
- **Parts (L227).** A part on the top or bottom stands wholly on one level inside the
  outline (not across a step or a rounded edge); a part on the front or rear lies where
  its wall is present at its heights; a part on an end face lies on a cap.
- **A housing that opens (L228, L229).** Each half's rim, the band on its side of the seam
  cut to the section there, is one piece and not empty, and reaches the line where the
  hinge face meets the seam, so the lid turns on the body.

The cut is portrayal/plan.py; its answers for small cases are worked by hand in
`spec/tests/fixtures/plan_outline/sweep-cases.json`, which the kit's version (`kit/plan.js`)
reads too, and `body-cases.json` holds what plan.py computes for two made-up boxes.

**The 3D body follows the key (the closed state).** The viewer builds the closed housing
as the section cut band by band, so the corners are round, the lobes stand, and a casting
inset from the flange is narrower than it in every view. In 3D:

- **Top and bottom facets** at every height where the section or a band changes: the part
  of the body that looks up shows the top drawing and the part that looks down the bottom
  drawing, each placed by where it is along the length and the depth. Where the two sides
  of a height are the same there is no facet; where a lower band is narrower the ring it
  leaves is a ledge.
- **Walls of the section.** The front and rear walls the section itself has keep the
  front and rear drawings, so an inset casting's front wall still carries its parts. A plan
  edge within half a millimetre of such a wall is that wall, so nothing is drawn twice.
- **Plan walls are plain.** A wall that comes from an edge of the plan, a rounded corner,
  a lobe's flank, the end wall of an inset casting, is the plain housing colour (the
  faceplate's fill) and shows no drawing, because a drawing laid flat on a wall at an angle
  would be smeared along it. Nothing is picked on one except the long face it is on.
- **End caps.** A cap at either end of the box is the section's profile cut to what the
  plan leaves at that end: it can be several pieces, or none where a casting is inset from
  the end.
- **Ribs** are cut to the plan band they stand in: a rib the plan removes is not drawn, a
  rib it cuts is cut, and the 400-rib limit counts the ribs before that.

The body is one closed mesh, with no gap or doubled face where two bands meet.

**The open state follows the key.** A housing that states `section`, `halves` and a plan
outline opens as two halves that are each the body the plan leaves of them on their side of
the seam, not the section extruded:

- **Each half shows its rim as the plan outline.** The corners are round, the lobes stand
  and a casting inset from the flange is as narrow as it is. The rim is the half's own cap:
  the polygon of the band on that half's side of the seam, cut to the section's width
  there, plain and facing the other half. A seam exactly on a band edge gives the two
  halves two different rims (bands are half-open, `[from, to)`), so draw the band edge where
  the maker's rims differ. The rim is drawn in the open state only; the closed body is one
  mesh and has no cap in it. A rib the seam happens to cut keeps its section hidden.
- **The lid turns about the same line as before**: where the seam plane meets the hinge
  face's outline of the section at the seam row. Its lobes and rounded corners swing with
  it. Nothing models the lid meeting the base, so at some angles a lobe passes through the
  other half. The camera frames each half's own extent, lobes included.
- **The groove is not drawn.** The o-ring groove line inside the rim is art in the authored
  open drawing; the 3D halves show the rim outline only. No key delivers the groove.
- **A part stands on what the plan leaves under it.** A part on the top or bottom is seated
  on the highest or lowest body at its own place across the width and the depth: over a
  lobe or a rounded corner the flange's top, not the casting's the extrusion would put
  under that depth. A part on the front or rear stands on the wall at its own place and
  height, which is an arc's chord at a rounded corner. Where the plan leaves no body under
  the point the seat is 0, the flat plane, as for any point off the body (lint already
  refuses a part there).
- **Exports.** The GLB of the open state carries the halves with the plain slot; the USDZ
  of any body with several materials (a box's six faces, a stepped or plan body, an open
  half) is written one mesh a material, where it used to hold no geometry.

A housing without the key opens and seats exactly as before. The site has re-vendored the
kit, so a device may state the key; the EN8100 and EN8400 do.

**The 2D exports** were checked in Chromium on the top face of a synthetic box. The PNG
export keeps the alpha: the corners are fully transparent, and the `background` option
fills them. The draw.io export embeds the face as an SVG image whose path faceplate
carries the same transparent corners, and the OmniGraffle stencil holds a PNG with its
alpha. None of them paints a background of its own.

## Stage 2: the cutouts

Declare every hole in `panel.cutouts` before choosing what goes in it.

```yaml
panel:
  cutouts:
  - {id: p1,  at: [46.0, 12.0], size: [14.25, 10.4], shape: rect}
  - {id: sys, at: [9.5, 31.5],  size: [3.0, 3.0],    shape: circle}
```

- One cutout per opening in the metal. A 48-port block is 48 cutouts on a
  measured pitch, not one rectangle.
- Standard openings come from the registry; `conforms:` on the component you
  will place there tells you the size. Do not eyeball an SFP aperture.
- The pitch of a ganged block is a lookup too. Read the entry in
  `spec/schemas/standards.yaml` before measuring a pitch off an image, and use
  the image only to count and to anchor the block. The entry says it in one of
  three ways:
  - An explicit `pitch` is read with its `pitch-kind`. `target` is the value
    to use (`qsfp-ganged`, 19.0). `floor` is a minimum to clear, not a value
    to place at (for example `xfp`, `cfp2`, `mpo-adapter` and
    `keystone-opening`); the pitch itself still comes from the device.
  - With no `pitch` key, read the notes of the entry. `sfp-ganged` abuts at
    its `w` of 14.25. `rj45-ganged` has a `w` of 12.7 and states its pitch,
    13.97, in its notes.
  - Stacked rows read `row-pitch` where the entry has one (`sfp-ganged`,
    15.0).
- Positions come from the mechanical drawing. If you only have a guide figure,
  derive pitch and count from it and anchor to a datasheet dimension.
- Name a cutout after the thing that goes in it. That identity is what ties the
  two together in the rules and in the tree.

A cutout is a promise that something is there. If you punch one and neither
place a part in it nor draw anything inside it, the render shows a dark empty
hole, as four rocker-switch cutouts with nothing in them once did on a rear
face. Either seat something, draw the thing as decor, or do not punch the hole. L39
reports openings nothing fills, checks that no two overlap, that each matches
the standard its occupant conforms to, and that no legend is printed on one. It
says nothing about a panel that declares no cutouts at all.

An opening that holds several replaceable units is a frame, not a bay. A
power shelf, a fan band or a card cage is one cutout with a bay of its own
for each unit inside it. L39 counts the opening as filled when its bays cover
half of its area, so the cutout needs no placement of its own id. Do not fold
the bays into one bay named after the opening; each bay id is published. Make
a bay of the opening itself only where the opening takes one unit and no bay
stands in it.

**Gate 2.** Render and overlay again. Every hole lines up with the reference.
Count them. This is the last cheap moment to fix a pitch error; after
components are placed, moving 48 holes means moving 48 parts and 48 labels.

## Stage 3: the silkscreen

Everything printed on the panel goes in `silkscreen[]`, and each mark says what
it belongs to.

```yaml
silkscreen:
- {at: [53.1, 30.0], text: '1',   for: port-1}
- {at: [90.0,  8.0], text: 'PSU 1', for: psu-1}
- {id: branch-1-leader, path: 'M 169 10.4 H 199.9 V 46.6 H 195.7', for: [breaker-1, branch-1]}
```

- `for:` names the placement or bay the mark annotates. A legend with no owner
  (the model name, a warning) omits it. A mark that joins two things, such as a
  leader line between a breaker and its terminal, lists both.
- Legends that sit under where a module will go are invisible on the real
  device, and the renderer paints them under too. If your label vanishes when
  the component is placed, the label is in the wrong place.
- Text printed on a module's own faceplate is not chassis silkscreen. It
  belongs in that component's skin, inside `<g id="silkscreen">`.
- Use `text:` for words and `path:` for lines and symbols. Exactly one.
- **Printing that runs sideways is drawn rotated** (decided 2026-10-18). See
  "Rotated printing" below for the one form to write.
- **Label what the panel labels.** Every port, lamp and button that carries a
  printed legend on the hardware gets one here. Missing labels are the single
  most repeated review finding: a face that renders correctly and says nothing
  passes every gate, because lint can check a mark that exists and cannot ask
  for one that does not.
- **Anchor a mark to the centre of what it names**, not a corner of it. L14
  checks that a `for:` target is nearby; nothing checks alignment.
- **One gap per lamp block.** Measure the lamp-to-label distance once from the
  photograph and reuse it for every lamp in that block.

### Rotated printing

A legend is turned when the space for it is narrower than the word is long: a
6.4 mm gap between two jacks on a 14.5 mm plate, a fan tray's edge. About 290
component skins already do this, so the form below is what the library does,
not a new rule. One `<text>` carries the turn; the glyphs are not converted to
paths.

```svg
<g id="silkscreen">
  <text x="22.82" y="7.25" transform="rotate(-90 22.82 7.25)" text-anchor="middle"
        font-family="sans-serif" font-size="3.1" font-weight="bold" fill="#333333">10Gb</text>
</g>
```

- **Direction.** SVG turns clockwise on screen. `rotate(90 ...)` reads top to
  bottom (2,104 uses in the skins); bottom to top is `-90` (262 uses) or `270`
  (19 uses, all Juniper skins, e.g. `juniper/scb-mx/v3`). They draw the same
  thing. **Write `-90` for new work.** It is the only bottom-to-top spelling
  a device's own silkscreen marks use (`rotate: -90`, e.g.
  `celestica/ds2000`), the placement checks in lint name it (`90, 270, -90`),
  and the renderer emits it as given. Lint's `_svg_rot` accepts any
  `rotate(` form, so it holds nobody to a spelling and no existing skin was
  changed; a rotation of 270 is not a defect.
- **Pivot.** The text's own `x y`, written twice: `x="22.82" y="7.25"
  transform="rotate(-90 22.82 7.25)"`. Two skins pivot elsewhere
  (`commscope/cc3008`, `eaton/g4-outlet-labels`); do not copy them. With
  `text-anchor="middle"` (the usual choice) `y` is the middle of the word along
  the plate and `x` is the BASELINE. At `-90` the capitals rise to the left of
  the baseline, so the ink centres about `x - cap-height / 2`: to centre a
  label at card x 21.7 with 3.1 mm type, put `x` about 1.1 mm to its right.
  Measure the ink, then add the half capital back.
- **Font.** `font-family="sans-serif"`, the size from the reference: a
  capital's height in a vector master is the extent across the turned glyphs
  (2.25 mm there, so 3.1 mm type at about 0.72 em). `fill` is the reference's
  glyph colour. Add `font-weight="bold"` when the reference's
  strokes are visibly heavy, as Dell's lettering is; otherwise leave it off.
- **Where it sits.** Inside `<g id="silkscreen">` (lint L38; Juniper names it
  `<g id="...-silkscreen">`, which the sweep also takes). Lint's box for a
  rotated text is the upright box turned about the pivot (L50), and it
  estimates 0.6 em a letter, so allow it a little extra room.
- **Contract.** The contract does not record skin printing as `elements:`. A
  rotated label is a skin node and nothing else: no box, rotated or upright,
  appears in the contract. If a number on the label is data (the PSU's
  `watts`), the contract holds the attr and the text carries `data-from`.
  Say where the position was measured in `provenance`, in the key that
  explains the printing.

**Gate 3.** Render with silkscreen, compare to the reference. Every legend is
present, spelled as printed, next to its cutout. L14 tests each `for:` against
the parts placed on the face, so it can pass only once stage 4 has placed
them: make it pass there, before Gate 4.

## Stage 4: the components

Now populate. Reuse before building.

**Every port on a device must be usable: anything that takes a cable, cord,
plug, lug or pluggable is modelled as a connector part, and the library holds
something that plugs into it. The change that adds a connector adds its mate.
If no mate can exist, the connector says why in a sentence.** The worked
example and the three ways to meet it are under
[Every port is usable](#every-port-is-usable), after the placements below;
Gate 4b checks it.

1. **Search `library/components/` first.** `std/` and `common/` hold cages,
   jacks, lamps, PSUs and fans that conform to registry standards. A port is
   `std/sfp@1`, not a new rectangle. The
   [components README](../library/components/README.md) says which namespace a
   new part goes in and how it is named.
2. **Build a new component only when nothing fits and you have a source for
   its dimensions.** A new component with `estimated` size is a last resort and
   must say so. Reuse applies inside a component too: a module's faceplate
   carries standard hardware, an inlet, a jack, a lamp, and the component
   composes those through `parts:` rather than redrawing them. A PSU here once
   got a hand-drawn "IEC C13" that was not one; `std/c14-inlet` as a `parts:`
   entry was both correct and shorter.
3. **Bays are for things that seat into an opening; everything else is a
   placement.** If the guide has a replacement procedure for it, it is a part,
   not decoration, but that does not make it a bay. Ask how it is held on: it
   slides into an opening (PSU, fan, line card), so a `bay` with `accepts:`,
   whose dark opening shows when it is out; or it bolts onto the outside (an
   air filter, a cable manager, a bezel), so a `placement`, painting over the
   panel. Getting this wrong is visible: a non-rectangular part in a bay leaves
   the bay's opening showing around it.
4. **An indicator declares what it belongs to**: `{id: led-p1, ref:
   std/led-arrow@1, for: port-1, group: sfp28-leds}`. Never rely on naming.

   **A light whose colour the user chooses** (per port, VLAN or speed, from a
   controller) is marked `programmable: true` on the lamps' group, or on one
   placement, which wins over its group's and may say `false`. Put the maker's
   own name for the feature, for example Ubiquiti's Etherlighting, in
   `programmable-note`, as text only: the mark says the colour is the user's,
   not which colours there are, and a figure is never put in the note. The build
   draws a neutral ring round the port the lamp's `for` names, and the device
   index and the DCIM export say the device's ports light up, so nothing else is
   stated at device level. Use it only where the maker's documents say the
   colour is user-set, and draw the ring only if the maker's figure shows a
   light around or beside the port: the mark on a lamp the figure does not show
   is a claim the figure does not support.
5. **Every placement and bay carries `group:` and `rel-pos:`**, and every group
   is declared under top-level `groups:` with its `term` (the vendor's word:
   Port, Slot, Bay), its `role` and `index-origin`. That is what gives the tree,
   the exporter and any DCIM their numbering.

   `role:` is the one thing the drawing cannot work out for itself. A PSU bay,
   a fan bay and a line-card bay are all the same hole with a module in it, so
   nothing reading the compiled SVG can tell which is why the box exists and
   which two keep it alive. `traffic` is the work the box is bought to do;
   `fabric` is the cell or chassis interconnect of a distributed chassis (the
   ports only; a fabric card is still `service`);
   `management` is how you reach and discipline it (OOB, console, craft,
   timing); `service` is what keeps it running (PSUs, fans, filters);
   `indicator` is what you read; `furniture` is what you neither connect to nor
   read; `stack-control` is the control and sync links between the units of a
   stack, never user traffic (the stack's data ports stay `traffic`).
   A group's `role` is the one thing a consumer may rely on; the group's name
   promises nothing. L37 warns at `modelled` and fails at `verified`.

   Declare a group when you populate it, not before. One group per port
   family, named for the family: `sfp28`, `qsfp28`, `qsfpdd-400g`, with the
   speed appended where the media token alone does not fix it. Where one
   family serves two roles on the same face, the role follows the speed:
   `qsfpdd-400g-service` and `qsfpdd-400g-fabric`. Fabric port groups take the
   suffix on every distributed-chassis box, even where nothing else on the face
   shares the family, so the name reads the same wherever it appears. The block then
   declares `attrs: {media, speed}` once (L22 checks that promise against the
   members). A speed is the highest native rate the port runs at, spelled from
   the closed set in `spec/schemas/speeds.yaml` (L110): a 10/100/1000 jack is
   `1g`, not `1000base-t`. A USB port's generation is `usb: '3.0'`, not a speed.
   Not `sfp-ports`, which names only the cage; not `row-top`, which
   names only where it sits. If a block spans media because the vendor treats
   it as one thing, a management cluster, a timing block, say so in `mixed:`
   and name the job they do together (L23).
   ESD jacks go in a group named `esd` (term `Point`, role `furniture`), not in
   `grounding`: a wrist-strap point is not where the chassis is earthed, and
   sharing a group with the studs gives two unlike things one numbering (L144).

   **A card's ports take the card's groups.** A port on a module seated in a
   bay (a routing engine's console, a line card's QSFP28) is not a device
   placement, so the device's `groups:` cannot reach it. The component
   declares its own `groups:` in the same shape (term, role, index-origin,
   mixed, attrs, description) and each port part joins one with `group:`.
   Group names are local to the component, and a device never overrides a
   card's groups: the device bay keeps its own group (`re-slots`, role
   `service`) and the card's ports keep theirs (`mgmt`, role `management`).
   Wherever the card is drawn, at any depth, each grouped part carries what a
   device placement in that group carries (`data-group`, `data-group-role`,
   the group's attrs and description), with the part's own attrs winning, and
   a cage in the group offers its seated optic the same attrs. L17, L22, L23
   and L37 read component groups too, as warnings for now; once a component
   declares any group, every port part on it should join one.
6. **`rotate:` pivots a placement on its own pre-rotation centre**, so after
   turning a part recompute `at`; the landed box is not where the unrotated one
   sat. Look at the render. L39 compares the landed box with the hole; for a
   part that composes its opening (a cage bezel around a `std/` core), it
   compares that opening, not the part's whole footprint.
7a. **Ports on an angled surface sit `on` a facet.** Some faceplates carry
    their connectors on a housing or sawtooth angled off the panel. Declare
    the surface once, as a relief feature with `facet: {deg, facing}`, and
    declare its node in `elements` at its front-view footprint. Then give
    each part on it `on: <node>`. Keep measuring `at` in front-view
    millimetres. The part keeps its registry size, and the renderer
    foreshortens it and builds it along the slope in 3D. Do not declare `out`
    or a profile on the facet; it is derived (L117). An angle read off a 3D
    figure is `estimated`. A sawtooth is two facets per tooth: the face the
    port sits on and the return that closes the tooth back to the panel,
    each its own node. A port's depth runs back along the slope, so without
    the return, or at the wrong angle, the cage comes out of the tooth in
    3D; that is a geometry error to fix, not something to hide. A surface set
    into the plate, such as teeth behind a window or in a recess, is a sunk
    facet: give it a negative `lift` (its root that far below the plate) and
    declare the recess around it as a `pocket` at least that deep (L117).
    When the windows are cut through a thin plate, write the pocket as
    `{depth, wall}` with the plate's thickness as `wall` and fit the pocket to
    the drawn windows: a cage near a window's end may then run back under the
    plate's edge below the wall, and L117 refuses one that leaves the box above
    it.
7. **Cable management that is part of the product is declared, and drawn
   where it is a part**: a lacer panel and its rings, a tray, a slack spool, a
   bend-radius bracket. A ring declares where cables pass (`guide:` on its
   contract, with its opening's `depth`, `sill` and `aperture.at`), a floor
   declares where they lie (`tray:` on the part's contract, or `trays:` on
   the view), and the tie slots cut in a plate are drawn as the plate they
   are cut in and declared as the tray's `ties`. **Accessories added in the
   field are not drawn**: loose ties, hook-and-loop straps, cord-retainer
   bails. They are not panel facts. Note them in provenance instead.
   (docs/cable-lay-design.md section 6.)
8. **A row of indicators and buttons sharing one baseline on the real device is
   modelled on one centreline.** A schematic's few-millimetre scatter is
   noise. Record the deviation if you align them, and the drawing's scatter if
   you do not; on some devices the stagger is real.
9. **Every bay gets a `default:`, or it renders as a hole.** A chassis whose
   bays name no occupant draws as an empty frame: nothing in it is clickable
   or addressable, and the 3D viewer finds nothing to extrude. One chassis
   family sat like that across 121 bays, while 104 components existed and were
   never seated. Seat a cover where the vendor makes one and the real part
   where it does not; an empty slot in a shipped router has a blank filler in
   it, and power, fabric and fan bays are never empty in a working chassis. If
   the vendor requires a filler and no component exists for it, that is a
   missing component, not a missing decision: leave the default off and record
   the sentence that says the filler is required.

   **An opening for a module the library does not hold states its class.** A
   chassis with an optional module window, a socket or an I/O bay has a fact
   to state even with nothing to seat: what kind of module the opening takes.
   Declare the bay with `interface:` set to a key registered in
   `spec/schemas/connectors.yaml` whose note says what the opening takes and
   cites the document, and give it neither `accepts` nor `default`. L6 does not
   ask such a bay for a default while no part mates the key; the day a part
   mates it, L6 asks again. The device type's export lists the bay with its
   name and position and a description saying what it takes, and no port. A
   `base` configuration states each such bay of a `traffic` group empty with
   `''`, as it does any traffic bay. A new
   key is a registry change: state it in the pull request as one. The gap that
   names the missing module drawing stays.
9a. **An open-frame chassis says so on the face: `open-frame: true`.** A
    mid-plane chassis whose slots are two guide rails and nothing between them
    is seen straight through wherever a slot is empty (the CommScope CH3000 is
    the worked example in the library).
    Left to itself, every empty bay compiles to a pocket as deep as its deepest
    occupant, walls, floor and back, and the chassis reads in 3D as a row of
    closed tubes. Declare `open-frame` on each face whose slots open into the
    interior (front and rear for a mid-plane box): every bay on it becomes a
    see-through mouth with no walls, a seated module is drawn over it, a pulled
    one leaves the frame open, and the kit lines the inside of the box. If the
    faceplates stand a gap apart that is clearance and not metal, give each bay
    an `opening` of the full pitch so an empty span reads as one hole.
10. **A carrier is a module with bays of its own.** A modular line card holding
    adapters has those bays in its component contract, with `accepts` and a
    `default` exactly as a chassis bay does. Check an occupant is actually
    seatable before listing it. An occupant two slots wide, such as a
    dual-slot PCIe card, says `slot-width: 2`, and only a bay whose `span`
    names the bay it covers accepts it ([pcie-two-slot-bays-design.md](
    pcie-two-slot-bays-design.md)). A device bay cannot span yet.
11. **Read the guide's LED section for count and arrangement, and expect them
    to differ per port family.** On one router the QSFP-DD ports carry a
    stacked pair outside each block, the QSFP28 ports four above each column,
    and the SFP28 ports one each.
12. **Transcribe the spec table, into sections.** `attrs` is not a flat bag:
    `physical / performance / power / thermal / environmental / platform /
    features / management / compliance / lifecycle`, plus `other`. A key keeps
    its own prefix (`power.power-max-w`, not `power.max-w`) because every attr
    leaves the manifest as `data-<key>` on the SVG root, and keys are unique
    across sections (L25). Do not restate what the structure already says:
    `ports: 28` beside 28 placements is two sources for one fact, and the
    prose one is the one no tool can use. `other` is for facts that fit no
    section and it is counted (L24); use it honestly, not to avoid choosing.
13. **Transcribe compliance, and do not tidy the wording.** `nebs: 'NEBS Level
    3 (pre-test; certificate by request)'` is a materially different claim
    from "NEBS Level 3", and shortening it would turn a hedge into a
    certification.
14. **Search for an end-of-life announcement.** Two minutes, and nearly always
    public. Found: `lifecycle: {eol: announced, eol-announcement: <url>,
    end-of-sale: ..., end-of-life: ...}`. Searched and found nothing:
    `lifecycle: {eol: none-announced}`, because absent means nobody looked.

Occupants (a transceiver in a cage) use `mate-to:` and carry no position of
their own.

**An occupant turns with its host, and may turn further on a seat that allows
it.** A configuration's `occupants:` value can be a mapping, and its `turn:`
is how far the occupant is turned on its seat, in degrees, relative to the
seat: `occupants: {ground-stud-1: {ref: generic/ring-lug@1, turn: 90}}` leads
the lug's wire to the face's left on an upright stud. The turns a seat allows
are its interface's `turns` in `spec/schemas/connectors.yaml`, narrowed by the
`turns` on the part's presented connection point: a ground stud allows 0, 90,
180 and 270, because the direction of a lug there is the installer's choice; a
barrier block's terminal screw allows 0 alone; a cage allows 0 alone. L146
holds a `turn:` to the list and the build refuses any other. Leave `turn:` out
and the build chooses: the wire goes down, then toward the nearer side edge of
the face, then the other side, then up, taking the first direction in which
the whole lug crosses no part, no bay and no other seat. Running past the edge
of the face is allowed; a printed legend is avoided where a direction allows
it. The choice is published per view as `seat-turns` in configs.json, and the
explorer seats by it. State a turn only where a source shows the installed
lug (docs/connectors-dc-terminal-design.md, section 13.4).

A placement that presents **more than one interface** says so with
`interfaces:`. A Compact SFP (CSFP) cage is the case that needs it: the module
fits a standard SFP cage and carries two independent BiDi fibre connections,
so a 24-cage switch has 48 interfaces. They belong on the host cage, not the
optic, because the switch's silicon has both whether or not a module is
seated - `{ref: std/sfp-ganged@1, id: csfp-1-3, interfaces: [port-1, port-3]}`.
The DCIM export lists each interface and not the cage. The ids must be unique
in the view and must not be a placement's or bay's id, and only a port can
present them (L105). Breakout is different and stays a description on one
interface: it is a mode a port is configured into, not two ports that always
exist.

A box that ships with its maker's own operating system says what that system
calls each port, in a top-level `interfaces:` block shaped like a
[listing's](listing-a-nos.md):

```yaml
interfaces:
- {physical: 'port-{n}', name: 'Ethernet1/{n}', range: '1-54'}
- {physical: mgmt-rj45, name: mgmt0}
- {physical: mgmt-sfp, name: mgmt0}
```

The hardware's own DCIM device type then names each interface by its rule, and
by its faceplate id where no rule names it. Two connectors of one interface
take one name and export once. Cite where the names are stated, as for any
other fact, and leave the block out where nothing states them. A name is what
a DCIM holds after import, so changing one is a major bump. A white box that
runs other vendors' systems has no block; each NOS vendor's listing names its
ports.

The same rules also name a device's power outlets by their printed labels. A
placement id cannot spell `A1`, so a rack PDU maps each outlet to the label
printed beside it - `{physical: 'outlet-a{n}', name: 'A{n}', range: '1-7'}` -
and the power outlet exports under that name. An outlet no rule names keeps its
placement id. The Eaton EVMI2130X is the worked example in the library.

A line card says the same thing on a part: a cage part that presents two
interfaces carries `interfaces: [port-1, port-2]`, and the module type exports
every one of them. On a component, the ids must not be another part's,
element's or bay's id. L105 checks both. The worked example in the library is
the FELT-B, which numbers the ports of its 18 cages 1 to 36: a CSFP takes both
ports of a cage and an SFP only the odd one, and the module type exports 36.

### A component the library lacks: the side run

The parts check sorts a component the library does not hold into one of two
groups. A `new-vendor-component` is one only this vendor makes, such as its own
power supply. A `shared-candidate` stands in for a shared component or a
standard the library lacks (ADR 0003). Both are drawn in the vendor's namespace, held
to the vendor component rules, and both are built the same way: in a **side
run**, a short run of stages inside the components stage.

1. Start the run for the part by the ref the parts check wrote. The components
   stage waits while the run is open.
2. Build the part in its own two stages, the body and then the face. Each ends
   in a stage review, as a stage of the device does.
3. When the face is approved the work is back in the components stage. Place
   the part by its ref like any library part. It travels with the proposal as
   a contract and a skin.

A shared candidate keeps its marks through the run. The person is told once
that it may be redrawn after the proposal is submitted.

Build one part at a time. A part started by mistake is dropped with its reason,
and nothing of it stays in the proposal. Only the person reopens an approved
stage of a part.

#### The part's body

The body is the contract: what the part is, how large its face is, and where
that size was read. Nothing is drawn yet. The review shows the bare outline at
its size, so a wrong size is caught before anything is drawn on it.

1. **State the class.** It is one word from the closed list in
   `spec/schemas/power-roles.yaml`: `port`, `psu`, `fan`, `led`, `blank` and
   the rest. Do not invent one.
2. **State the size of the face in millimetres, with its source.** Width and
   height are the faceplate as it shows in the panel. Depth is how far the part
   goes into the chassis. Read each from a dimensioned drawing or measure it on
   the aligned figure. A size nobody states is `estimated` and says so.
3. **Say whether it is placed or seated.** A part that bolts on or is punched
   into the panel is a `component`. A part that slides into an opening and can
   be swapped, a power supply or a fan tray, is a `module`.
4. **Name each element a device or a person addresses.** An element is a box
   inside the face with an id: the `opening` of a cage, a lamp, a latch. Every
   element is drawn in the next stage under the same id.
   The class `cutout` is for the opening a plug goes into, and an opening is
   backed by a standard. So it belongs on a shared candidate the parts check
   marked "new standard needed", where no standard exists yet. A vendor part
   that carries a standard connector composes the library's part for it
   (`parts:`), which is written in the contract by hand.
5. **A receptacle names its `interface`.** Leave it out for a part nothing
   plugs into. What an occupant `mates`, and the point it aligns on, is written
   in the contract by hand.

The stage does not pass until the part states its class and size, the contract
fits the schema, the class is a known one and the size has a source.

#### The part's face

The face is the skin: what the part looks like from the front, drawn in
millimetres from its own top-left corner.

1. **Draw what the source shows, in order from the back to the front.** The
   body is already there as a plain plate. Add the recesses, the frames and
   the lamps as shapes, each with an id.
2. **Draw every element under its own id.** An element the contract names and
   the skin does not draw fails the stage.
3. **Print the words the part prints.** Printed text is kept apart from the
   shapes, as the panel's silkscreen is. Spell a legend as the part prints it.
4. **Do not draw a maker's logo.** A product name in plain text is fine.
5. **Say so when the face is plain.** A blank filler has nothing on it. State
   that with the reason, so an empty drawing is never taken for a finished one.

Colours are plain fills. A finish a buyer chooses is a field of the contract,
not a second skin, and it is written by hand after the run.

### Every port is usable

A connector is a part that presents an interface, and the part that plugs into
it is another part that names the same interface in `mates:`. Take a chassis
ground. `common/ground-stud@1` is class `ground` and presents `terminal-stud`.
Its mate is `generic/ring-lug@1`, class `port` with `mates: terminal-stud`: the
lug that clamps to the stud. The cable that joins them is a ground wire, a
cable of media `ground` in the Rack Builder. The stud, the lug and the wire are
three things the library holds, so a modeller who lays a ground wire to the
stud finds an end to land on at each side. A stud drawn as a grey circle in
`panel.decor` is none of the three, and nothing can be laid to it.

A new connector meets the rule in one of three ways:

1. **Its mate is in the library.** Say nothing more; place the connector and
   the check finds the mate.
2. **The change adds the mate.** Draw it from a source. Where no source gives
   its size, set `size-confidence: estimated` and write a `provenance` sentence
   that names the drawing wanted, because a component has no `gaps` list to say
   it in.
3. **No mate can exist.** The part, or the interface's entry in
   `spec/schemas/connectors.yaml`, or a pluggable family's rate in
   `spec/schemas/pluggables.yaml`, says why in an `unmated:` sentence of at
   least 40 characters. A sentence where a mate could exist is a gap, not a
   sentence: it hides a missing part behind words, and it is a reviewer's call
   to refuse it.

A connector that cannot be modelled as a part in this change is not drawn as
decor to get past it. L197 warns on a decor `kind` that names a connector
(`console-opening`, `earth-hole`, `inlet-housing`; the list is
`spec/schemas/connector-decor-names.yaml`). The list is a floor of names, not a
proof: decor kinds are free text, and a connector under another name passes it.
A decor that is not a connector is renamed for what it is, `case-screw` and not
`earth-screw`; a connector becomes a part.

### Power figures

Every module you place or build gets its power figure, and the key says which
way the power goes. Chassis power depends on what is in the chassis, so the
figure belongs on the module's contract: a module that **provides** power
(`psu`, `power`) states `power-output-w`; a module that **consumes** it
(`line-card`, `supervisor`, `fan`, `cooling`, `transceiver`) states
`power-draw-max-w`, with `power-draw-typical-w` beside it where the vendor
gives one. They are opposite signs of one unit and must never share a key.
L28 is an error on the old `watts` and on device-level spellings used on a
module. Numbers, not strings.

Vendors publish per-card power in the install or reference guide's
specifications appendix, not the datasheet. Such a table often gives one figure
per card per ambient, and `power-draw-max-w` takes the highest. Find the
ambient before deciding a low figure is safe, because the spread can be most of
the figure.

*Illustration, kept with its source because the numbers are the point.* The
Cisco ASR 9000 table gives the RSP-440 as 285 W at 25 C, 350 at 40 and 370 at
55. The ASR 9912 fan tray in the same table is 290 W at 25 C and 1800 W at 55.

If no document you hold states it, write nothing and leave L27 standing. That
warning is the record that the figure is missing, and while it stands the
chassis total is a floor rather than a total. An estimated figure is the same
number minus the warning, and it will be summed by somebody who cannot see that
you guessed.

Capture what a figure measures, not just its value. Three questions every time:
**which measure** (typical, maximum; if unqualified, file it as `max` and say in
provenance that the vendor did not qualify it), **which scope** (card alone or
with its paired module, bare or configured chassis, at what ambient; use
`power-envelope` on a device), and **which side of the meter** (a number under
"Power Consumption" is not automatically consumption: one chassis datasheet
prints 4000 W there, and its install guide shows that to be the AC input to
provision for a 3600 W load).

When two documents give different numbers, work down this list and stop at the
first that fits. Different measures (typical against maximum): record both.
Different scopes: not comparable; the qualifier belongs with the figure. Same
measure, same scope, different value: only now is it a conflict, recorded in
`gaps:` as `reason: sources-disagree` with both figures and their sources.
Reaching for `sources-disagree` early manufactures a finding that is not there.

Transcribe the vendor's chassis figure as the vendor's figure and do not
reconcile it against your module total. Never add module draw to it, and do not
treat the total exceeding it as an error. They are two facts with two
provenances.

### Every face

Model six views, even where a face has no detail. Size them from the spec table
so a rack elevation and the 3D box are right. A face with nothing documented on
it says so in an `empty:` sentence that names what you searched; a missing view
is indistinguishable from an unfinished one, and an empty view that states why
is not. [deliberately-empty-faces.md](deliberately-empty-faces.md) is the
reasoning.

**Gate 4.** `lint.py` clean. Render both with and without silkscreen. Open the
viewer: the tree reads chassis, then groups in tier order, every row `id -
model`, indicators nested under what they indicate. Set `maturity: modelled`
and lint again; L15 will tell you if the provenance is not good enough. Read
the capability level and its `blocked:` reason before calling it done. Lint
after every structural addition, not just at the end: rules see what is
declared, so a collision is only visible once both sides exist. Adding the rear
bays to one router immediately surfaced fifteen rivets sitting on the fan
modules.

## After the front: the rear face

The rear face is built once the front is finished, in the same order and to
the same gates: its outline, its cutouts, its silkscreen, then its components.
Nothing of the front is changed while the rear is built.

The rear has no ears step. The ears and the kits belong to the chassis, not to
a face, and were stated once after the front's panel. The rear's size is the
chassis's too, so its first step proves the rear's figure and sets no size.

- **The rear has a figure of its own.** Find the face-on rear view, scale it on
  features of known size and prove it on one more, exactly as the front's was.
  The front figure's scale proves nothing about a figure on another page.
- **The rear is drawn as you see it standing behind the unit.** Its width and
  height are the chassis width and height, measured from the top-left corner of
  the face as it is seen from behind. The supply on your left is the one the
  front calls the right-hand one, so number parts as the rear's own legends do.
- **A slot a supply or a fan tray slides into is a bay, not a placement.** Give
  the bay the slot's measured place and size, the modules it `accepts`, and a
  `default:` for the module the unit ships with (rule 9 of the components).
  A bay is drawn with its module in it, so it needs no cutout under it.
- **A fixed power inlet, a ground stud and a label are placements**, each in an
  opening of its own where the metal has one.
- **A rear no document shows is left out, and the device says so.** Do not
  copy the front, and do not draw a rear from memory of a similar model. The
  device is then `draft` and not `modelled`, with a gap that says the rear has
  no source and what kind of source would close it.

## Gate 4b: every port is usable

After the build, run the scan over the devices the change touches. It asks the
four port-usable codes of the part-conformance runner, C19 to C22, in every
configuration, with no cable laid:

```sh
python3 spec/tools/dev/part_conformance.py --dist library/dist --scan --refs <model> --out scan.json
python3 -m pytest spec/tests/test_port_usable_records.py -q
```

- **Every finding has a record.** The record is a mate in the library, an
  `unmated:` sentence (the part's, the interface's or the family's rate), or a
  row in `library/conformance-exceptions.yaml` that names the change closing
  it. A row also raises `cap:` there, so it is a reviewer's call and not a way
  to pass.
- **`test_port_usable_records.py` passes.**
- **The pull request states the scan's counts**: the findings per code before
  the records and after.

This gate covers C19 to C22 and their records only. The runner's other codes
are not part of it, and a device that passes here is not thereby audited.

## Gate 5: audit against the source, twice

A device that stopped halfway and a finished one are indistinguishable to every
automated check. Several models built in parallel here were interrupted
mid-task; some had written a `device.yaml` that lint passed, carried six views,
said `maturity: modelled` and rendered plausibly, and one carried a defect a
reviewer had caught by eye on a different device an hour before. Nothing in the
files separated them. So the completion signal is a statement about what was
done: *I put the render beside the reference at matched scale, and here is what
it showed.* If you are reviewing someone else's, ask for that sentence before
you believe the file.

### By name

Go back to the guide's overview figure and walk its numbered callouts one by
one. For each, name the id in your manifest that satisfies it. Then do the same
for the spec table. Write the audit down; a dozen lines of "callout 13,
grounding point → `ground-point`" is enough. On the first device built with
this method, every gate passed and the model still had no grounding point,
because callout 13 was never looked for.

Then walk the L27 and L29 warnings the same way. They name every module in the
device with no power figure. For each, either the source states it and you
missed it, or no document you hold says and the warning stays. What must not
happen is the list going unread.

When you audit your own files, ask a structural question, not a string one. A
search of your provenance for the words you expect to have used measures your
recall, not your files. "Does any figure lack a provenance key that could carry
its source?" is a question the structure can answer.

### By eye, at matched scale

A name audit proves things are present. It says nothing about whether they are
right. Put your drawing next to the reference at the same scale:

```sh
# reference px/mm = reference panel width in px / real width in mm
# cairosvg is optional (pip install cairosvg); CI does not need it. Any SVG
# rasteriser that takes an output width does the same job.
cairosvg out.svg -o mine.png --output-width <panel_px>    # same px/mm
# crop the identical millimetre range from both and view them side by side
```

Rendering to the reference's scale is what makes the comparison work: the same
feature lands in the same place in both images. When something looks off, crop
that feature alone at four or five times from both and confirm before claiming
it. This is the check that catches a part drawn the wrong way up: on one
faceplate four of six RJ45 jacks were upside down, because a stacked ganged
jack mirrors its rows and the component draws one orientation. Nothing in the
manifest was wrong and nothing would ever have linted.

Do this for every face the vendor photographed, not just the front. The rear is
where the fans, the inlets, the ground stud and the airflow tags live. If a
face has no reference image, say so in the pull request rather than letting a
short list read as a clean result.

### A rule you applied to part of a face must reach the end of it

The commonest defect that survives lint is a right feature that stops early: a
numbering scheme printed under fifty ports and not the last four, per-port lamps
carried across one block and not the next. It happens because the rule is
derived where the evidence is strongest and the tail of the face is a different
block, finished later. For each rule you applied, find the last element it
covers and check what comes after it. If the rule stops, the file must say
which is true: the rule really stops there (say so, in provenance or a gap), or
it was not carried to the end (carry it). Do not assume the answer is "carry
it"; real faceplates stop rules all the time, and printing ink that is not on
the device is the one thing silkscreen must never do.

### A negative reading off a coarse image needs a control in the same image

At low resolution, "this area carries no printing" and "this image cannot
resolve the printing here" produce an identical pixel field. Find something in
the same image, at the same scale and contrast, whose printing you know is
there, and check that it survives. If it resolves and the questioned area is
uniform, the silence is a reading. If it has also dissolved, you have learned
the image's limit and nothing about the device. If no control exists in any
image you hold, the honest output is a gap saying the area is unresolved.

### Against a second party, for completeness only

If the device is in NetBox Labs NDX (`netboxlabs.com/ndx/<vendor>/<model>/`),
walk their field list and account for anything they have that you do not. It is
a free second reading of the same public datasheet. Use it for completeness,
never correctness: almost no failure here has been a wrong number; they have
been categories nobody looked for. A disagreement sends you back to the vendor
document, not to their number, and finding that we have more than they do is
the normal outcome. Do not ingest their enrichment layer.

## The canonical shape

Key order is fixed and linted (L16). A view reads top to bottom in the order the
part is made.

```yaml
format: 1
kind: device
name: <slug>
version: 0.1.0
maturity: draft | modelled | verified
manufacturer: <Vendor>
model: <Model>
description: >-
  one paragraph
provenance:
  <key>:
    confidence: <one of the eight words>   # omit it rather than guess
    note: >-
      <where, precisely: which document, which table or figure, at what scale,
      and what you rejected on the way>
attrs:
  physical: {...}      # sections, not a flat bag; omit any with no data
  performance: {...}
  power: {...}
  thermal: {...}
  environmental: {...}
  platform: {...}
  features: {...}
  management: {...}
  compliance: {...}
  lifecycle: {eol: none-announced}
  other: {...}         # counted, not free
chassis: {width: , height: , depth: , ru: , color: ,
          ears: {positions: [...]}, kits: [...]}   # ears and kits: rack devices, after the panel
groups:
  sfp-plus: {term: Port, role: traffic, index-origin: 1, attrs: {media: sfp-plus, speed: 10g}}
  sfp-plus-leds: {term: LED, role: indicator, index-origin: 1}
  mgmt: {term: Port, role: management, index-origin: 1, mixed: <the job these ports share>}
views:
  front:
    size: {w: , h: }
    panel:
      decor: [...]
      cutouts: [...]
    silkscreen: [...]
    components:
      bays: [...]
      placements: [...]
    regions: [...]        # author-drawn callout boxes; last, optional
configurations: {...}
gaps: [...]               # what you could not find, and why
```

For a device with long repeated rows, `layout.yaml` plus
`spec/tools/portrayal/expand.py` generates the placements from a pitch. The
layout is the file you edit, and `device.yaml` is what it expands to. A layout
holds two kinds of block, and each is placed in the face's lists by a
`{block: <id>}` marker:

- **A port block** (no `kind`) repeats one port part over `count`, `rows`,
  `pitch`, `gang` and `gutter`. It gives each port an id, a numbering, a
  cutout, a numeral and one or more lamps. The pitch is `registry` where the
  standards file states one.
- **An outlet run** (`kind: outlet-run`) repeats a strip PDU's outlets. A run
  is `segments`, each one outlet kind on one `pitch` from an `at`, and `banks`,
  which repeat the segments moved by a `shift`. Each outlet gets its
  placement, a bezel moulding in the face's `decor`, a numeral and a lamp
  that is `for` it. The block also carries `fed-by`, `states` and, per bank,
  `through`, so a switched, breakered strip needs no longhand outlet. Numbering
  and the moulding ids carry on across segments and banks. A bezel that is not
  the pitch repeated says so in the moulding's `by-pos` list, and the
  expander stops on a key it does not know. A strip whose outlets alternate
  (a C13, then a C39) gives its segment a `pattern` in place of a `ref`: the
  kinds in the order they repeat, each with the `shift` of its own seat from
  the pitch. A bank may carry an `id-format` of its own, for a strip whose
  sections are lettered and whose outlet ids carry the letter.

What a block cannot say stays longhand beside it: the meter, the network
interface, the breakers and anything else that is not repeated.

**`whole-numbers: true`** is an optional key at the top of a `layout.yaml`, level
with `views`. The expander computes every coordinate it writes, so a position of
14 comes out as `14.0`, where a device written by hand says `14`. The two parse
equal, but the compiled source is hashed as JSON, so the source hash and every
face compiled from it change although the drawing does not. With the key, an
`at` or a `size` that the expander computes and that is a whole number is
written as an integer; `14.0` becomes `14` and `17.6` stays `17.6`. Use it
when a layout reproduces a hand-written device and a whole number would
otherwise change its hash. The key touches only the numbers the expander
computes: longhand items, the non-view keys, and a block's own figures such as a
numeral's `font-size` are copied as written. It is not written to `device.yaml`,
it must be `true` or `false`, and a layout without it expands exactly as before.
