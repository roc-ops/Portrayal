# Current milestone: the user group

What we are building now, between today and the user group. When it is done, this file is replaced by the next milestone, pulled from the top of `ROADMAP.md`.

Each goal says what it adds to the **kit** (the mechanics any tool can call) or to the **demo** (the portrayal.dev page that shows the kit doing it). See `ROADMAP.md` for what Portrayal is and is not.

## Goal

10 to 12 operators leave knowing what Portrayal does today, having seen how easy adding a device can be, and having told us what would make them use it.

## Done when

- The hour has been run, with a live device added on the call or the recorded backup shown.
- Each attendee has received the recipe pack.
- Their answers are written down and turned into issues or roadmap changes.

## Goals, in priority order

1. **The session plan** (one hour)
   - What it is: one real device, then a rack.
   - Live: add a simple device from its datasheet, start to finish.
   - What you can do today: three recipes, shown quickly.
   - Where it's going: whole sites and networks, DCIM both ways (roadmap 2 and 3).
   - Their turn: what blocks them, and what they would use first.
2. **The demo device.** A simple device whose docs are already staged and whose parts are all in the library. Rehearsed end to end at least once, with a recorded run as the backup.
3. **Add a device (`/add`), demo grade.** Any chat assistant (Copilot, ChatGPT, anything) can help add a device. Checking and drawing run in the visitor's browser, so nothing is installed or sent anywhere. Spec: #1946; its sub-issues are the tickets.
   - Kit: `@portrayal/kit/proposal`, with `partsCheck`, `expandLayout`, `lintProposal` and `renderProposal`. Lint and render are the library's own Python tools in a Pyodide worker (ADR 0001).
   - Prompt 1 gets a parts list; port lines say count, rows, and ganged or single.
   - The parts check returns the parts answer: in the library, new vendor component, new shared component (stops until its own PR), or unsure.
   - Prompt 2 carries the parts answer. The assistant writes a `device.yaml` or a `layout.yaml`, plus any new vendor components.
   - The page lints at `modelled` and draws every face and the 3D object, banded "PROPOSAL, not reviewed". Errors copy back to the assistant by box and line.
   - Needed on Wednesday: both prompts, the parts check, the device box, lint, the drawings, 3D and copying errors back. After the session: the vendor component boxes and skins, download and request, and splitting the components index by namespace.
   - First: a timed prototype, #1956 (under 10 s first check, under 3 s re-check). If it misses, the session runs the same kit against a local server.
   - The session runs from a local build. Publishing to portrayal.dev follows through the normal PRs.
   - Then, ideally before Wednesday, after the work above: proposals usable across the site. A proposal is held in the browser as a proposal overlay, Rack Builder and the other tools load it, and a **rack package** carries a rack with its proposals. When a proposal's device lands in the library, the library wins (ADR 0002).
4. **Recipe pack v1**, sent to attendees afterwards. Each recipe gives the job, the website steps, and the prompt for an assistant. Everything in it works today.
   - Draw a rack for documentation.
   - Mark the ports a MOP touches.
   - Get device types into NetBox or Nautobot.
   - Put devices into a draw.io or Visio diagram.
   - Build a rack by talking to an assistant.
   - Request a missing device.
5. **Questions to ask the group**
   - Which AI assistant do you have, and what does IT let you add to it?
   - Which DCIM do you use, and how complete is it?
   - Which devices are missing for you?
   - What would you document first?
   - What does a "site" look like for you?
6. **Housekeeping before outsiders look**
   - Reply to the outside PR #1305, open since Oct 28.
   - The Contributing page says Claude only; widen it to any assistant.

## Decisions here that the roadmap depends on

Choices made in this milestone that a later one builds on. Make them with the later one in mind.

- **Checking and drawing a proposal go in the kit, not the page** (ADR 0001). Roadmap 4 reuses them for Submit, and any other tool built on the kit can use them too. A page-only shortcut would have to be rebuilt.
- **The prompts and the parts answer come from the library**, so the assistant never has to know component names. A hand-written list goes stale as the library grows (roadmap 8).
- **A proposal is never shown as a device.** Roadmap 4's Submit sends a clean proposal to maintainers to finish, so the page must not imply that lint-clean means done.
- **Recipes use only what exists today**, and each names the kit function underneath it. Roadmap 5 grows the pack, and roadmap 2 and 3 add site and DCIM recipes on the same pattern.
- **The group's answer about "sites"** sets the scope of roadmap 2's site file: core sites first, the edge later (roadmap 7).
- **The group's answer about assistants and IT** decides whether roadmap 4's MCP route is worth building.
