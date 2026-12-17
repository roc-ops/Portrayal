---
status: accepted
---

# The library wins over a proposal with the same ref

A proposal is held in the visitor's browser as a **fallback root**, layered under the public library. When the library holds a device with the same ref, the library device is used, the proposal is set aside, and the visitor is told. This is the opposite of the overlay rule, where an id in two roots is an error so that a private entry can never shadow a public one. A proposal is meant to be replaced: it uses the ref its device will have in the library, and a rack built with it should pick up the finished device once it lands, without being edited.

## Considered options

- **Treat a proposal as an overlay (a clash is an error).** Rejected: every rack that used a proposal would stop opening on the day its device merged.
- **Give proposals their own refs (a `proposal/` prefix).** Rejected: racks would have to be edited to switch to the library device, and nothing would tell them to.

## Consequences

- Only proposal roots fall back. Real overlay libraries keep the clash error.
- The finished device can differ from the proposal. On opening, the configurations, cable ends and swapped slots a rack uses are checked against the library device. Anything missing is listed and left unplaced or unattached, never guessed.
