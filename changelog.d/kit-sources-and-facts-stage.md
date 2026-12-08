### Added
- The first build stage, the sources and the facts (#1992, spec #1984), in
  `spec/schemas/build-stages.yaml`. Its tools name the device, state each fact
  with the document and page it was read on, list what was not found as a gap,
  choose the face-on figure and align it as the source underlay.
- `build.sources()` in `@portrayal/kit/proposal`: the device, the facts, the
  gaps, the figure, the sentence that marks a face "Not checked against a
  drawing", and what stops the work (a device the library holds, a modular
  chassis).
- `createStagedBuild({host})`: the page or the checkout answers what the kit
  cannot know, such as whether the library holds a device and the size of a
  figure in pixels.
- Check kinds `facts`, `device` and `figure` beside `lint`, and `same: <name>`
  for a tool a later stage offers again. The panel stage keeps
  `underlay_measure` and `underlay_status`.
- `reviewContent` draws `facts-table` and `figure-alignment`, and takes
  `sources` and `href`.

### Changed
- A staged build is made with no device. `set_device` names it, and the action
  record is `format: 2`; a format 1 record does not replay.
- The source underlay is part of the staged build. Its calls are tools of the
  sources stage, refused outside it and kept in the action record.
- `submit` fails a stage when an approved stage's output changed.
- `stage.mjs start` takes no device, and `stage.mjs call --figure <png>` names
  the figure for `choose_figure`.

### Removed
- `stage.mjs underlay` and `stage.mjs review --underlay`. The underlay is in
  the record.
