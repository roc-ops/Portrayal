### Added
- `partsCheck(partsList, options)` in `@portrayal/kit/proposal` (#1951): a
  parts list, one port or part per line, sorted against the published
  components index in plain JavaScript into in the library, new vendor
  component, new shared component (blocking) and unsure. Port lines get the
  ganged or single form with the registry pitch, or both forms and "choose from
  the photo" when they do not say; unclear matches get a pick list; a new
  standard blocks and an unknown vendor is flagged. The parts answer's shape
  and the list format are documented in `kit/proposal-parts.js`.
- `registry_index.py` publishes the standards registry as
  `dist/standards.json`, which the parts check reads.
