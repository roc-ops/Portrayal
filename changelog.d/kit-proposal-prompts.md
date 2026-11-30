### Added
- The two prompts of Add a device (#1952). The build writes prompt 1,
  `dist/proposal/prompt-1.txt` (and `prompts.json`), from the library and the
  modelling guide: it asks a chat assistant for a parts list in the format the
  parts check reads, lists the port standards the library has parts for, and
  names no component the library lacks. `promptTwo(answer, prompts)` in
  `@portrayal/kit/proposal` assembles prompt 2 from a parts answer: every
  reference in the answer and no other, the device-writing rules, the
  port-block rule (8 or more identical ports go in a `layout.yaml`), the
  six-face rule, and one code block per file under a `### <box> box: <path>`
  heading that `lintProposal` reads.
