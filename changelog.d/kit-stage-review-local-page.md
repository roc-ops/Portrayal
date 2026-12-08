### Added
- A stage review in a checkout (#1993, spec #1984). `node spec/tools/stage.mjs
  review` writes a local page for the open stage review: the proposal, drawn by
  the library's renderer, over the source underlay. The modelling skill writes
  the page, stops and waits for the verdict in the chat.
- `reviewContent` and `stagePicture` in `@portrayal/kit/proposal` make what a
  stage review shows, for the page and for a checkout alike.
- The source underlay is in the kit: `createUnderlay`, `callUnderlay`,
  `gridLines`, `CALLS`, `underlayLayer`, `underlaySvg`, `underlayTree` and
  `markup` in `@portrayal/kit/proposal`. The scaling code moved from the site
  unchanged. `node spec/tools/stage.mjs underlay` keeps one in a file.
- A file edited by hand goes into a staged build with `submit({files})`
  (`stage.mjs submit --from <library folder>`).
- A build stage lists the keys of `device.yaml` it owns as `output:`.
  `build.check({files})` (`stage.mjs check --from <library folder>`) fails when
  an approved stage's output changed.
- `proposal_render.py` runs as a command and leaves silkscreen out with
  `--without silkscreen`.

### Changed
- The modelling skill builds in stages: it reads each stage from
  `stage.mjs status` and holds no stage instructions of its own. The Submit
  steps are unchanged.
