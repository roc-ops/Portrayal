### Added
- Two build stages in `spec/schemas/build-stages.yaml` (#1994, spec #1984):
  the ears and the kits, then the cutouts. `set_ears` says whether a rack
  device's ears are built into the face or separate, with their positions;
  `add_kit` and `remove_kit` list its kits. `set_cutout`, `add_cutout_row`,
  `move_cutouts` and `remove_cutouts` place the openings of the front face.
- `build.reopen(stage)` in `@portrayal/kit/proposal`: the person opens an
  approved stage again. The stages after it are kept, their checks run again
  when it is submitted (`review.later`), and an approval returns only the
  failing ones to review (`returned`).
- `build.stages()`, every stage with its state, and `build.pins()`, what each
  approved stage's review showed.
- `stage.mjs reopen` and `stage.mjs pins`, and
  `python3 -m portrayal.proposal_stages --check <pins.json>`, which checks the
  approved outputs with no action record and no Node.
- A check kind `ears`, and `severity: error` on a lint check.
- `reviewContent` draws `ears-and-kits`, `ears-face`, `cutouts-over-underlay`
  and `cutouts-count`, and passes on `later`.

### Changed
- A device the library already holds no longer fails the sources stage. The
  person is told (`build.sources().notices`, `review.notices`) and may carry
  on, with the library's device used in place of theirs (ADR 0002). The check
  is now `fixed-device`. A modular chassis is still a stop.
- After a hand edit is submitted, a tool that writes the device file is
  refused with a sentence, so the edit is never lost.
