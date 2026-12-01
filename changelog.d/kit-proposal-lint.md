### Added
- `@portrayal/kit/proposal` with `lintProposal(files, options)` and `warmUp`
  (#1948): a proposal, a file set of `{box, path, text}`, linted with the
  library's own `lint.py --scoped` in Pyodide, in a background worker in a
  browser and in-process under Node. It returns the findings by box and line
  with each rule's meaning and fix hint, the rules it skipped, the library's
  date and commit, and the maturity it linted at (`modelled`). With
  `tools: {server: url}` the same call goes to
  `spec/tools/portrayal/proposal_server.py`, a local server running the same
  code on a checkout, the presenter's fallback.
- `build.sh` writes `library/dist/proposal/`: `tools.zip` (the tools, the
  schemas and the library's L62 vocabulary facts), `library.json` (date and
  commit) and one JSON file per component version, which the kit fetches only
  as a proposal names them.
