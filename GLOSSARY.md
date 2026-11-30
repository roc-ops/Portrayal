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
A component in `std/`, `common/` or `generic/`, used across vendors. A new or changed one always arrives through its own pull request, never with a proposal.
_Avoid_: standard component (only `std/` is tied to a standard)

**Vendor component**:
A component in one manufacturer's namespace, such as a line card or a PSU sold only for that vendor's devices. A new one may arrive with the proposal that first uses it.
_Avoid_: proprietary component, custom component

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
Sorting a parts list into four groups: in the library; new vendor component (built with the proposal); new shared component (stops until its own pull request merges); unsure (ask a maintainer). A new standard stops the check; a new vendor is flagged but does not stop it.
_Avoid_: preflight (already names the pre-PR gate), readiness check

**Parts answer**:
What the parts check returns for the assistant: the exact component references to use, the ganged or single form of each port line, and the new vendor components to write.
_Avoid_: resolved parts, BOM

### Using proposals on the site

**Proposal overlay**:
The proposals held in one visitor's browser, read by the site's tools as a **fallback root** under the public library. The library beats it on a shared ref (ADR 0002); a real overlay library clashes instead.
_Avoid_: local library, private overlay (that is an overlay library)

**Rack package**:
A zip of a rack file plus the source files of every proposal the rack uses. Opening one loads its proposals into the browser's proposal overlay.
_Avoid_: rack bundle, project file
