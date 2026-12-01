### Fixed
- Add a device: every box path in a proposal is checked before anything is
  written (`bad-path`, an error on the box): no `..`, no absolute path, no
  backslash or drive letter, inside the proposal, and where its box kind goes.
  A shared namespace is refused by the checked path whatever the box.
- `proposal_server.py` answers only pages on this machine: JSON POSTs only,
  a loopback or `--allow-origin` Origin, a loopback Host, a request-size limit
  (`--max-bytes`), and each request's work folder removed once answered.
- A device or contract that does not parse is L0 on its box and line, not a
  crash: `lint.py --scoped` and `lintProposal` no longer stop on it, and
  `renderProposal` throws an Error naming the line.
- The parts check puts a part that conforms to a new standard with the new
  shared components (blocking, no ref), so prompt 2 no longer asks for it.
- `lintProposal`, `expandLayout` and `renderProposal` reject with an Error
  whose message says what failed, never a bare object that prints as
  "[object Object]"; a worker sends the stack too.
