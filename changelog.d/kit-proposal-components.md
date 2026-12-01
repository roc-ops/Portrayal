### Added
- New vendor components in a proposal (#1953): `lintProposal` and
  `renderProposal` in `@portrayal/kit/proposal` take a contract box and an
  optional skin box per new vendor component. Lint checks the contract with
  the component rules; render draws it with the pasted skin, or, with none,
  as the contract's outline labelled "no skin yet"; lint still reports the
  missing skin as L3, an error on the contract's box, as in a checkout, with
  a hint that pasting the skin fixes it. A component or skin box in `std/`,
  `common/` or `generic/` is refused with an explanation (`shared`, an error on the box), and one whose
  ref the library already has is set aside for the library's (`library-has`,
  ADR 0002), so the 3D viewer's indexes never report a clash.
  `renderProposal` results carry these as `problems`. `componentBoxes()`
  lists the box pairs a page should offer, from the parts answer and the
  device's refs. `proposal_server.py` gives the same answers.
