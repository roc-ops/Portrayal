### Added
- Six build stages (#1996, spec #1984) in `spec/schemas/build-stages.yaml`:
  the rear's figure, cutouts, silkscreen and components, the other four faces,
  and the audit. A staged build now ends in a proposal with six faces.
- A stage says which face it builds (`face:`). The rear's stages offer the
  front's tools again, and a tool writes the face of the open stage. The rear
  has a figure and a source underlay of its own.
- `set_bay`: a supply or fan slot as a bay filled from the library, with the
  modules it accepts and the one the device ships with.
- `state_face` and `leave_face_out`: the top, bottom, left and right faces
  stated in one stage, and a face no document shows left out as a gap. A rear
  that is left out has its other stages passed over.
- The audit: `cite_ports` names every port beside the document and page that
  shows it, and `finish_proposal` finishes the proposal at `modelled`, or at
  `draft` with what is missing. The audit fails on any lint error, so a build
  that passes it at `modelled` is a clean proposal.
- `build.ports()` and `build.finished()` in `@portrayal/kit/proposal`, and
  `faces` in `build.sources()`.
- Check kinds `faces`, `ports` and `proposal`.
- `reviewContent` shows the face a review is of (`review.face`, `hrefs`), and
  draws `faces-list`, `ports-by-name`, `faces-beside-sources`, `device-3d` and
  `proposal-state`.
- `components.json` publishes `opening` for a part that composes its opening
  off its centre, so a page centres it in a cutout as a checkout does.
- A guide section, "After the front: the rear face".

### Changed
- Tool answers that named the front face now carry `face`, and
  `choose_figure` and `no_figure` answer it too. A record made before this
  does not replay.
- `groups` is the output of the last stage that writes it, the rear's
  components. `set_group` on the rear refuses to rewrite a group the front
  made.
- A tool that two faces share is refused in the words of the stage of the
  face being built.
