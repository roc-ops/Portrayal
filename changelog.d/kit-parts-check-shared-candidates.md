### Changed
- The parts check no longer stops a proposal (#1985, ADR 0003). **Breaking for
  a page that reads the parts answer:** `partsCheck` and `checkParts` in
  `@portrayal/kit/proposal` return format 2. A shared part the library lacks,
  a registered standard no part conforms to, and a port or part of a standard
  the registry does not hold are each a **shared candidate**: group
  `shared-candidate`, a `ref` in the vendor namespace, `marks` holding
  `'shared candidate'` and, for an unlisted standard, `'new standard needed'`
  with `type: 'other'`. `answer.sharedCandidates` lists each once. The group
  `new-shared-component` and the fields `blocking`, `newSharedComponents` and
  `blocked` are gone. The marks are set by rule: no field of a parts list
  clears one (a line's `reason:` comes back as `note`), and the answer is
  returned frozen. `promptTwo` takes format 2 and asks for each candidate as a
  vendor component where it used to say STOP; `componentBoxes` lists a box
  pair for each. A proposal still cannot write into `std/`, `common/` or
  `generic/`.

### Added
- GLOSSARY.md gains build stage, stage review, source underlay and shared
  candidate. ADR 0003 (a proposal brings a shared candidate) and ADR 0004 (the
  skill and the page follow one staged procedure) are recorded.
