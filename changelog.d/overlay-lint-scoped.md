### Added
- `lint.py --scoped`, with `--only-root`, lints a proposal against the library
  and looks up only the components the proposal names and what those compose
  (#1947). The proposal's own files get the same findings as the full overlay
  lint, less the rules it skips. It skips the lock check (L53) and the library
  rules L68, L103, L111, L123 and L124, because their answers need the whole
  library. Its output names each one as skipped, not passed. L55 and L89 are
  about the proposal's own folder and still run. L62's vocabulary and the
  accept list of a slot or bay that names an `interface` (L6, L114) are still
  read from the whole library. A ref in neither the library nor the proposal
  is still error L5. On the overlay-example fixture the run
  takes about 1.0 s, against 2.7 s for the full overlay lint. The build's
  overlay lint is unchanged.
