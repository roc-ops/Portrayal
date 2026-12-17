# library

Content library for Portrayal: component contracts + skins, device manifests, NOS
listings, and sanitized device dumps. Compiled SVGs are build artifacts
(`dist/`, gitignored) — render with `spec`.

```
components/{std,common,<vendor>}/<name>/v<major>/{contract.yaml, skins/*.svg}
devices/<vendor>/<model>/{device.yaml, device.lock.json, dumps/}
devices/<nos vendor>/<model>/{listing.yaml, listing.lock.json}
```

**Listings.** A white box is sold by the company that made it and again by
every NOS vendor that lists it on its compatibility list - which is how NetBox
and Nautobot file one: `UfiSpace/S9510-28DC`, `Arrcus/S9510-28DC`,
`IP Infusion/S9510-28DC`. The hardware is modelled once, under its maker. Each
NOS vendor's entry is a `listing.yaml` under that vendor's namespace, pointing at
the device (`hardware: ufispace/s9510-28dc`) and carrying only what the vendor
changes: what the NOS calls each port (`interfaces`, with breakout), how its
component tree joins the drawing (`entity-map`), the vendor's own model name and
catalogue family, and its own part numbers per configuration where it has them.
It draws nothing. The NOS vendor's namespace is registered in
`spec/schemas/vendors.yaml` with `role: software`, and every listing cites the
published compatibility list that puts the box on it. How to write one:
[`docs/listing-a-nos.md`](../docs/listing-a-nos.md).

Reference device: **Edgecore AS7726-32X** (32× QSFP28 Trident 3 white-box switch),
built from its datasheet facts (per-field provenance; no datasheet copies in-repo)
and a live ArcOS `show components` dump from a lab unit (serials/MACs redacted).

## What `dist/` publishes

Build artifacts, gitignored, rebuilt by `./build.sh`. They are also the PUBLIC
CONTRACT: a consumer holding only these files can draw a device, inspect it, and
export it to a DCIM without a checkout of this repository.

| file | what a consumer gets from it |
|---|---|
| `<device>.<config>.<view>.svg` | the drawing, with `--` DOM ids and `/` data-paths; its `<metadata>` names the source it was drawn from by `source-sha256`. **Written once per distinct drawing**: configurations that draw a face identically share one file, named after the first of them, so find a configuration's face through `configs[].files` in `<device>.configs.json`, never by building the name |
| `<device>.<config>.<view>.elements.json` | beside every drawing, under the same name: each element it draws as one row (address, class, ref, media, speed, group, lamp states, owners, inner), with its box and connection points in the face's millimetres and its `parent` in the Explorer's tree, so a server can read the tree without a DOM. The shape is in `docs/format-stability.md` |
| `<device>.source.json` | the whole source manifest, every view of it — once per device; the digest in each drawing is of these exact bytes |
| `<device>.configs.json` | the device's configurations — each with its `kind` (base, orderable, example, model), its `airflow` (front-to-back, back-to-front, side, passive, top-to-bottom, or `null` where unstated), part numbers, bays, view bindings, and `files`: which drawing each face of it is |
| `devices.json` | the portfolio index: identity (with `aliases`, the other names a box is sold or listed under), capability, gaps, search blob, and `listings` - which NOS vendors list it |
| `components.json` | the lean component index, one entry per component major (`major` is the `vN` directory, `@N` in a ref; one row of [CATALOGUE.md](components/CATALOGUE.md)) — identity, size, skins, attrs, parts (with each part's `group`), the component's own `groups` and `cages`, and the catalogue's derived columns, counted by the same code: `seats` (how many devices seat it: a placement or bay places it, a bay accepts it or a configuration puts it in one), `composed-by` (how many other component majors name it, the reverse of `parts`), and `interface` / `mates` beside `conforms` when the contract states them (`mates` is one interface, or a list of them for a part that seats in more than one kind of receptacle) |
| `components-detail.json` | the same refs with `provenance` and `relief`, split out because they were 88% of the bytes and no viewer reads them |
| `kits.json` | every rail, bracket and slide kit (`kind: kit`), as its contract states it, with its parts as refs. A kit is named from `chassis.kits` and never placed, so it is not in `components.json`. `{"kits": []}` while the library holds none. The shape is in `docs/format-stability.md` |
| `rack.json` | the rack catalogue: what a rack tool needs of every device without opening it (rack units, depth, how it mounts, cable capacity, pass-through ids, solids and trays). The shape is in `docs/format-stability.md` |
| `labs.json` | rack layouts: each lab's devices, every placement with its position resolved (`ru`, `face`, `mount`, `host`, `unit`), and its links. The shape is in `docs/format-stability.md` |
| `gaps.json` | what this library admits it does not know |
| `vendors.json` | corporate lineage and NOS-vendor registry — what turns `arrcus` into "Arrcus" |
| `listings.json` | every NOS vendor's listing, whole - `hardware`, names, part numbers, `terms`, `interfaces`, `entity-map` - with its `manufacturer` resolved |
| `proposal/` | the browser bundle `@portrayal/kit/proposal` lints a proposal with (#1948): `tools.zip` (the library's own Python tools and schemas, and what each library file gives lint's L62 vocabulary), `library.json` (the date and commit of the library, which the Add a device page shows as "library as of"), and `components/<ns>/<name>/v<N>.json`, every file of one component version, fetched one at a time as a proposal names them. Not in the npm packages |

The last two exist because the DCIM exporter used to read them off the source
tree, which made "export a NetBox document" a task that needed the development
environment rather than the artifacts. `spec/tests/test_artifact_sufficiency.py`
is what keeps them published and whole.

**On npm.** `spec/tools/portrayal/npm_packages.py` splits a build into the
packages it ships as, under `library/packages/`. There is one package per
device, because the CDN serves at most 50 MB per package and a vendor or a
family has no upper bound:

| package | holds |
|---|---|
| `@portrayal/<vendor>-<device>` | `<device>.configs.json`, `<device>.source.json` and every file `configs[].files` names, each with its `.elements.json`. The default configuration's `<device>.<view>.svg` copies, and their elements files, are left out |
| `@portrayal/components` | every file under `components/` |
| `@portrayal/index` | the library-wide JSON above, and `packages.json`: which package and version holds each device, and a vendor → family → device tree |

A package has its own version. The device's version is recorded in its
`package.json` under `portrayal`, but it cannot be the package's version:
rendered output is not in the device lock, so a re-render changes a device's
files without changing its version, and npm refuses new bytes under an old
version. With `--from-registry`, a run compares a digest of every package
with what npm holds now. An unchanged package is skipped. A changed one is bumped
by the largest thing that moved: a dist `contract` change is breaking, a
device's own version bump carries its level, and anything else is a fix.
Below 1.0 a breaking change is a minor bump and everything else a patch. A
package's first version is its device's; the components and index start at
0.1.0. `--publish` (which requires `--from-registry`) publishes what changed,
the index last, so it never names a version npm does not have yet. A plain
run, as `publish.sh` makes, compares against nothing: it lays the packages out
and fails on one over the size limit, and publishes nothing.

**Packs, if you want them.** A consumer that serves a build from a file server
that limits the number of files can make the drawings into a few files per device
with `spec/tools/dev/dist_packs.py --dist library/dist --out <new folder>`. The
packs are an optional, derived form of the files above. They are not part of
`dist/` or of the npm packages, `build.sh` and `publish.sh` do not make them,
and the tool never writes inside the dist it reads. `kit/dist.js` `packedDist`
and `fetchDist` read them (`kit/README.md`).

**Ports in the drawing.** Every port is a `<g data-class="port">`, and the
facts about it (`data-media`, `data-speed`, `data-group`, `data-group-role`)
sit on that element. A composed port, such as `common/rj45-eth@1` around a
`std/rj45` or `common/qsfp28-cage@3` around a `std/qsfp-ganged`, draws its core as a
second `data-class="port"` element nested inside the first. The core carries
`data-inner="1"`, and only the generic housing's attrs. To count or audit
ports, select `[data-class=port]:not([data-inner])`. A port on a module seated
in a bay carries the module's own group and role, from the component's
`groups:`.

Rules of the road (see spec/DESIGN.md for the full set):
- Real millimeters everywhere; origin top-left, y-down, per view.
- Physical IDs follow the silkscreen; NOS naming lives in the NOS vendor's listing.
- No vendor logos in community skins (contracts may reserve a logo-zone).
- No datasheet copies or conversions — transcribed facts with provenance only.
- Dumps must be sanitized (serials, MACs, IPs, hostnames, communities).

## Which NetBox and Nautobot the exports need

The DCIM exports under `library/exports/` need **NetBox 4.5.7 or later**. The
reason is in the docstring of `nested_bays_for` in
`spec/tools/portrayal/dcim_export.py` (the passage that begins "IT NEEDS
NETBOX 4.5.7"): the nested bay tokens in a module type's port names rely on
position templating on a bay, which arrived in NetBox 4.5.6, and on the single
token's leaf rule, which arrived in 4.5.7. On an older NetBox the install forms
refuse a card whose token count is not the depth of the bay tree, and the REST
API fills the one token with the root bay's position.

The exports were tried on running instances, NetBox 4.7.2 and Nautobot 3.2.6.
That is recorded in `docs/rack-file-v4-design.md` (the opening note and section
13, item 47), in the notes of `kit/rack/dcim-rules.js` and in
`docs/optical-paths-design.md`. This README states no Nautobot floor: none is
recorded in the repository.

**The rule.** An export may carry a feature that needs NetBox 4.6 or later.
Every such feature is listed here, with the NetBox it needs and what an older
NetBox does with a file that carries it. A feature that is not listed here
does not need more than 4.5.7.

| feature | needs | what an older NetBox does with a file that carries it |
|---|---|---|
| `port-mappings` on a NetBox module type (`library/exports/netbox/module-types/`, the 63 types with front ports: FS.com, Fibrain, Smartoptics) | 4.6 | the key does not exist before 4.6, so the front-to-rear binding is not read from the type; whether 4.5.x ignores the key or refuses the file has not been tried |

The mappings are the rows of the type's fibre map in `library/exports/fibre-maps/`,
one for one. On a NetBox older than 4.6 that file is what binds the front ports
to the rear ports. Nautobot types do not carry the key and are not affected.

Tried on a running NetBox 4.7. A module-type file that carries `port-mappings`
imported as a new type and created one template mapping per row (24 for the
FS.com FHD-FAP12LCDXSMF). The run imported a copy with its model name changed
(to FHD-FAP12LCDXSMF-p856), because the file's own type already existed on that
instance. An instance of
that new type got the same number of instance-level mappings. Importing the
file again over an existing type, with or without an instance of it, was
refused. The message was "Module type with this Manufacturer and Model already
exists". Nothing was duplicated or changed. A type that already existed without mappings
kept none after the refused import. Deleting a type and importing it again was
not tried. A second run on NetBox 4.7.2, with a copy of the FS.com
FHD-1MTP6LCDOM4U file, gave these results. Installing a module of a type
that carries the mappings creates its instance-level mappings by itself, one
per row. Applying the fibre map to that module afterwards was refused row by
row and created no duplicate. The message was "Port mapping with this Front
port and Front port position already exists". On a type imported without
mappings, applying the fibre map created the mappings at instance level, as
before. A script that applies the fibre map to NetBox 4.7.2 should treat that
refusal as already done. Nautobot 3.2.6 is unchanged: an install sets each
front port's rear port and position from the type, and a repeated import is
refused.

The rack kit has one other feature that needs NetBox 4.6 or later: its export
option "NetBox 4.6 or later" writes NetBox's own cable bundles
(`kit/rack/dcim-rules.js`). It is off unless the option is set, and it is a
feature of the kit's files, not of `library/exports/`. A change that adds such
a feature adds its row to this table in the same change.

Licensed Apache-2.0, same as the rest of the repository. See `../LICENSE`, and
the Licence section of `../README.md` for why the data is not under a separate
content licence.
