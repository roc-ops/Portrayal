### Added

- `@portrayal/kit/proposal`: `agentRules(stages, stage?)`. The rules every
  agent connection gives its AI are stated once, in `build-stages.yaml` beside
  the stages, and are packaged in `stages.json` as `agent` (ADR 0004). The Add
  a device page's two connections read them there, and
  `node spec/tools/stage.mjs status` prints them as `rules`.
- `knownDevice(devices, device)`: when the library already holds a device. The
  page and a checkout both answer with it.
- `citedAt(source, name?)`: the one wording of a citation.

### Changed

- A checkout now finds a device the library holds by its maker and model as
  well as by its folder, as the page does. Before, `stage.mjs` matched the
  folder only, so a device filed under another folder name was not found.
- A `stages.json` written before this change has no `agent`. `agentRules`
  refuses it in words; build again to get one.
- The modelling skill's gate table no longer repeats what a build stage asks.
  Each stage's row points at `stage.mjs status`.
- The device-request issue form says that a proposal's zip holds what was
  typed in the page's chat only when the sender chose to include it.
