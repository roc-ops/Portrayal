### Added
- `lint.py --scoped`, with `--only-root`, lints a proposal against the library
  and reads only the components the proposal names and what those compose
  (#1947). The proposal's own files get the same findings as the full overlay
  lint. The library rules (L55, L68, L89, L103, L111, L123, L124) and the lock
  check (L53) read the whole library, so a scoped run does not run them, and
  its output names each one as skipped, not passed. A ref in neither the
  library nor the proposal is still error L5. On the overlay-example fixture
  the run takes about 1.0 s where the full overlay lint takes 2.7 s. The build's
  overlay lint is unchanged.
