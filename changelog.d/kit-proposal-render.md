### Added
- `renderProposal(files, options)` and `proposalDist(result, library)` in
  `@portrayal/kit/proposal` (#1949): a proposal drawn by the library's own
  `render.py`, in Pyodide like `lintProposal`. It returns an SVG for every
  face of the chosen configuration (`options.config`, else the default), each
  with a "PROPOSAL, not reviewed" band drawn as SVG text above the face, the
  device's configurations, the faces a `draft` proposal does not draw, and the
  proposal's overlay build. `proposalDist` serves that build over the library's
  for the kit's existing 3D viewer. `proposal_server.py` answers
  `POST /render` for `tools: {server: url}`.
