### Added

- `@portrayal/kit/proposal`: a staged build writes what the sources stage read
  into `device.yaml`, wherever the device format takes a fact as the document
  states it. Part numbers go to `part-numbers`, the documents to `datasheet`
  and `references`, every fact with its document and page to
  `provenance.facts`, a weight in kilograms to `chassis.weight-kg`, an airflow
  in one direction to `chassis.airflow`, the power to `attrs.power`, and each
  gap to `gaps`. How each built face was checked against its figure, or that it
  was "Not checked against a drawing", is in `provenance.front-face` and
  `provenance.rear-face`. The source of each port is in
  `provenance.port-sources`.
- A tool of the sources stage, `cite_document`, gives a document its own title,
  says whether it is the datasheet, and takes the link the person gave.
  `build.sources().documents` lists every document the build cites.
- `recordRefusal(record)` and `RECORD_FORMAT`. A record of another format is
  refused in words and is never replayed into a different proposal.
- `node spec/tools/stage.mjs replay --record <zip>/record.json --proposal <zip>`
  takes in a proposal zip from the Add a device page. It replays the record
  with no model and compares what it builds with the zip's files. It exits 1
  and names each file that differs.
- The modelling skill says how a maintainer takes a proposal zip into a
  checkout: replay the record, read `SUBMISSION.md`, then the Submit steps.
- The device-request issue form has an answer for a proposal built on
  portrayal.dev, and says what its zip holds.

### Changed

- The action record is format 3. A record of format 2 does not replay: its
  calls would now write the facts into the device file and build a different
  proposal. A page or a checkout that holds one starts the device again.
- A staged build's device file ends with the documents it cites
  (`datasheet:`, `references:`), after the views, in the order lint's L90
  asks. A hand that adds to the last view adds before them.
