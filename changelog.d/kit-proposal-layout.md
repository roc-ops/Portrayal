### Added
- `expandLayout(files, options)` in `@portrayal/kit/proposal` (#1950): a
  proposal's layout box, a `layout.yaml`, expanded by the library's own
  `expand.py` in the same Pyodide that lints, into the `device.yaml` that
  `expand.py` writes for it. `lintProposal` now takes a layout box: it expands
  it and lints the device it becomes, and findings on that device point back at
  the layout (the block that made the item, or the layout's own line) with the
  expanded file and line beside them. A layout that does not expand is an
  `expand` error against the layout box. `proposal_server.py` answers
  `POST /expand` for the presenter's fallback.
- Findings on a layout's expansion that differ only in which expanded item
  they name, on one layout line with one rule, severity and meaning, fold into
  one problem with `count` and `expandedAll` (every expanded place and its own
  message): one bad ref in a block of 24 ports is one row, not 24.

### Changed
- `expand.contract_for` takes a list of library roots as well as one, read in
  order; the command line is unchanged.
