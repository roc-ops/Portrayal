### Changed
- The npm packages are published by themselves: every green `gates` run on main, after a merge or
  the nightly suite, starts `release.yml`, and the `npm` environment no longer waits for an
  approval. A red main publishes nothing until it is green again. The button still runs a dry run
  or a release on request.
