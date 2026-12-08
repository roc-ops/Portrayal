# Portrayal

Portrayal is a framework for drawing network hardware from declarative files: the kit that does the work, and demo tools on portrayal.dev that show how to use it.

## Language

### Devices and proposals

**Device**:
A piece of hardware in the library: its `device.yaml` has been locked, exported, logged in the changelog and reviewed.
_Avoid_: model, finished device

**Maturity**:
How far a device has been taken, which sets the standard lint holds it to: `draft` (still being drawn), `modelled` (every face drawn, or stated to have nothing on it, and sourced), `verified` (nothing estimated).
_Avoid_: "draft" for anything except this level; addressable, complete

**Proposal**:
Device files (a `device.yaml` or `layout.yaml`, plus any vendor components they bring) written outside the library and not yet reviewed. No lint result turns a proposal into a device.
_Avoid_: draft (that is a maturity level), submission, candidate

**Clean proposal**:
A proposal that lints clean at maturity `modelled`, so all six faces exist and the 3D object builds.
_Avoid_: valid device, finished device

### Components

**Component**:
A part a device places or seats (a cage, jack, PSU, fan tray, line card, label), referenced as `<namespace>/<name>@<major>`.
_Avoid_: part (in prose about the library), module

**Shared component**:
A component in `std/`, `common/` or `generic/`, used across vendors. A new or changed one always arrives through its own pull request, never with a proposal. A proposal that needs a missing one brings a shared candidate (ADR 0003).
_Avoid_: standard component (only `std/` is tied to a standard)

**Vendor component**:
A component in one manufacturer's namespace, such as a line card or a PSU sold only for that vendor's devices. A new one may arrive with the proposal that first uses it.
_Avoid_: proprietary component, custom component

**Shared candidate**:
A vendor component brought with a proposal that the parts check judges likely to be useful beyond its vendor. A maintainer later replaces it with a shared component, so it may be redrawn after the proposal is submitted.
_Avoid_: temporary component, placeholder (it is a finished, drawn part)

**Ganged**:
Ports or cages that touch their neighbours in one block with no metal between them, drawn with the `-ganged` form of the component (`std/rj45-ganged`, `std/sfp-ganged`). The opposite is a **single** port, with metal all round.
_Avoid_: bundled, clustered; "stacked" means rows, not ganging

**Port block**:
A run of identical ports described once by count, rows, pitch and gang in a `layout.yaml`, which expands into the device's placements.
_Avoid_: port array, port group

### Adding a device from outside

**Parts list**:
Every component a planned device needs, written before its `device.yaml`.
_Avoid_: bill of materials, BOM (those name orderable products, not drawn parts)

**Parts check**:
Sorting a parts list into four groups: in the library; new vendor component (built with the proposal); shared candidate (built with the proposal and marked for a maintainer); unsure (ask a maintainer). Nothing in the list stops a proposal: a port with a new standard is drawn with a shared candidate and marked, and a new vendor is flagged.
_Avoid_: preflight (already names the pre-PR gate), readiness check

**Parts answer**:
What the parts check returns for the assistant: the exact component references to use, the ganged or single form of each port line, and the new vendor components to write.
_Avoid_: resolved parts, BOM

### Building a proposal in stages

**Build stage**:
One part of the work on a proposal, built and checked before the next begins. The front is built first: sources, panel, ears and kits, cutouts, silkscreen, components. The rear follows with its own figure, cutouts, silkscreen and components, then the other four faces, then the audit. The rear has no ears stage: the ears and kits belong to the chassis and are stated once, with the front.
_Avoid_: step, phase, layer (a layer is what a stage draws)

**Stage review**:
The stop at the end of a build stage, where the person building approves it or says what is wrong. An approved stage is not changed by a later one.
_Avoid_: gate (a gate is a check a tool runs), approval step

**Side run**:
A short run of build stages inside a stage of the device, with stage reviews of its own. A component the library lacks, a new vendor component or a shared candidate, is built in one from the components stage, and the work returns there to place it.

**Source underlay**:
A face-on figure from the sources, scaled to millimetres and shown beneath the proposal while it is built.
_Avoid_: overlay (a proposal overlay is something else), trace, background image

### Using proposals on the site

**Proposal overlay**:
The proposals held in one visitor's browser, read by the site's tools as a **fallback root** under the public library. The library beats it on a shared ref (ADR 0002); a real overlay library clashes instead.
_Avoid_: local library, private overlay (that is an overlay library)

**Rack package**:
A zip of a rack file plus the source files of every proposal the rack uses. Opening one loads its proposals into the browser's proposal overlay.
_Avoid_: rack bundle, project file
