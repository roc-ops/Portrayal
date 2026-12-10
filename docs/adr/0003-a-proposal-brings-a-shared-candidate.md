---
status: accepted
---

# A proposal brings a shared candidate instead of waiting for a shared component

When a planned device needs a part that belongs in `std/`, `common/` or `generic/` and the library does not have it, the proposal builds the part as a vendor component and the parts check marks it a **shared candidate**. The device can then be finished and submitted. A maintainer later writes the shared component in its own pull request and swaps it into the device. A proposal still never writes into a shared namespace. The people adding devices are network engineers, and a stop that waits on someone else's pull request is where they give up.

A port whose standard is not in the registry is handled the same way: it is drawn with a shared candidate, marked as needing a new standard, and typed `other` until a maintainer adds the standard.

## Considered options

- **Stop until the shared component merges.** This was the rule. Rejected: the contributor waits on a review they cannot speed up, for a part they did not set out to build.
- **Let a proposal add to a shared namespace.** Rejected: a shared component is used across vendors and is held to a stricter standard than one device can prove.

## Consequences

- A shared candidate is held to the vendor component standard only. Raising it to the shared standard is the maintainer's work at the swap.
- The swap changes the device's component reference. It is done before the device first merges where possible, so the library does not ship the candidate. A device that merges with its candidate takes a major version bump when the swap comes.
- The contributor is told once that the part is likely to be redrawn after submission. They cannot remove the mark.
- Two proposals can bring the same candidate under different vendors. Finding that is part of the maintainer's review.
