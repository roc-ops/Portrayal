### Changed
- The npm packages are published by themselves: every green `gates` run on main, after a merge or
  the nightly suite, starts `release.yml`, and the `npm` environment no longer waits for an
  approval. A red main publishes nothing until it is green again. The button still runs a dry run
  or a release on request.
- New npm packages are rationed to 25 in any 24 hours and a minute, counted from the creation times
  npm reports, so a release can run any number of times a day. Updates are never held back. A
  timer starts a release every two hours, from the last commit main's gates passed, so each day's
  new packages go out soon after their slots free. The index waits while any new package is held.

### Removed
- `@portrayal/index` no longer carries `devices.lock.json`, the build's version lock, and its JSON
  files are written without indentation. It had reached 46.8 MB of the 50 MB package limit; on the
  last published index the two changes take 36.1 MB to 23.0 MB. A reader that fetched
  `devices.lock.json` from the index reads each device's version from `packages.json` instead.
