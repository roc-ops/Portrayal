---
status: accepted
---

# The skill and the page follow one staged procedure

A device is modelled in build stages, each ending in a stage review, and that procedure is defined once in the repo: for each stage, what it produces, its instructions, the checks that must pass and what the review shows. The modelling skill in a checkout and the Add a device page on the site both read that definition and neither holds stage instructions of its own. A whole-device run that showed its result only at the end hid early mistakes under later work, and two copies of a method drift apart.

## Considered options

- **Give the page its own instructions.** Rejected: the method changes often, and the copy that was not being used that week would fall behind.
- **Prove stage reviews on the page first, then bring them to the skill.** Rejected: that is two procedures for as long as the gap lasts, and the skill is where most devices are still built.

## Consequences

- The procedure fixes the stages, their order, the checks and the reviews. It does not fix how an edit is made: the page works through tools, the skill may edit the file.
- An approved stage is protected on the page by refusing the tool, and in a checkout by a check that fails when an earlier stage's output changes without being reopened.
- The shared procedure runs from sources to the final audit and ends at a clean proposal. How sources arrive differs between the two. The submit steps follow the procedure in the skill only.
- A change to a stage is made for the skill and the page in the same change.
- What every agent connection tells its AI is part of the definition too: the rules are stated beside the stages and packaged with them, and a connection adds only how its own AI loops and answers.
- The rear runs four of the front's five stages. It has no ears stage: the ears and the kits belong to the chassis and are stated once, with the front.
