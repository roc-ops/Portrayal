### Fixed
- The `test` extra pins pytest-xdist below 3.9. Version 3.9.0 fails
  `test_an_xdist_group_reaches_the_scheduler` under pytest 9.1.1 and 9.2.0, and
  main's nightly full run had been red since 2026-12-12 because of it.
