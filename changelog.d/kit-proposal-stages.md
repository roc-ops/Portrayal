### Added
- The staged build of a proposal (#1986, spec #1984). `createStagedBuild` in
  `@portrayal/kit/proposal` holds a proposal while it is built one build stage
  at a time: the open stage's tools, a `call` that refuses a tool whose stage
  is not open, a `submit` that opens the stage review only when the stage's
  checks pass or after three failed attempts with the failures listed, and a
  `verdict` whose notes keep the stage open and whose approval closes and
  protects it. `record()` is the action record, and `replayRecord` rebuilds the
  same proposal from it with no model. The stages are defined once, in
  `spec/schemas/build-stages.yaml`, with their instructions taken from the
  modelling guide by heading; the build writes them to
  `dist/proposal/stages.json` (`loadStages`), and `node spec/tools/stage.mjs`
  runs the same module from a checkout. Only the panel stage is defined so far.
