### Added
- A side run (#1997, spec #1984): a part the library lacks is built inside the
  components stage through two stages of its own, the part's body and the
  part's face, each with a stage review. `build_component` opens it for a part
  the parts check answered as `new-vendor-component` or `shared-candidate`.
  The built part is placed by its ref and travels with the proposal as a
  contract and a skin.
- `side-runs` in `spec/schemas/build-stages.yaml` and in `stages.json`, and two
  sections of the modelling guide that are the run's instructions.
- `build.runs()` and `build.part(ref)` in `@portrayal/kit/proposal`, the stage
  state `paused`, `part` on a review and on an action made in a run, and
  `built` on the verdict that ends one. `build.reopen(stage, {part})` reopens
  an approved stage of a built part.
- `reviewContent` draws `part-outline`, `part-figures`, `part-drawing` and
  `part-shapes`: the part alone at its size, and what it states.
- The checkout command runs the same side run: `status` lists the runs,
  `submit --from` reads a part's files written by hand, and
  `reopen <stage> --part <ref>` reopens a stage of a built part.

### Changed
- A shared candidate is built in the side run, like a new vendor component.
  **`add_candidate`, which took its contract and skin as two whole files, is
  gone.** A record that holds an `add_candidate` call does not replay.
- A new vendor component can be placed once it is built. The components stage
  no longer refuses it.
- A hand edit is kept file by file. A device handed in as the tools wrote it
  stays the tools' to write, when only a part's file was edited.
