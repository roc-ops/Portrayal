### Added
- Two build stages, the silkscreen and the components (#1995, spec #1984), in
  `spec/schemas/build-stages.yaml`. The silkscreen stage prints legends and
  marks, each for an opening of the face. The components stage places library
  parts through the parts check, centred in their openings, in groups.
- A shared candidate can be placed: `add_candidate` hands in its contract and
  skin, `build.files()` carries them, and `build.candidates()` lists them. The
  review of the components stage carries a notice that a candidate may be
  redrawn after the proposal is submitted.
- `build.pointable()` in `@portrayal/kit/proposal`: each opening, legend and
  part on the face with its box, for a page to let a person point at one.
- Check kinds `cutouts`, `legends` and `parts`, and `unless:
  new-standard-needed` on a lint check: L26 is allowed on a part the parts
  check marked "new standard needed" and on no other.
- Host functions `parts` and `component`. The checkout command answers them
  from `library/dist` and from the part's contract
  (`proposal_stages.py --component`).
- `renderProposal(files, {without: ['silkscreen']})` leaves silkscreen out in
  the browser too: the option now reaches the Pyodide engine, the worker and
  the local server.
- `reviewContent` draws `legends-over-underlay`, `legends-list`,
  `components-over-underlay` and `components-list`, and returns the review's
  `notices` and `candidates`.

### Changed
- The cutouts stage fails with no opening at all. A face with none says so
  with `no_cutouts` and the reason.
- The components stage fails on every L39 finding, so a part with no opening
  and an opening with nothing in it both hold the stage back.
