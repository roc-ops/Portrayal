# Roadmap

Where Portrayal is headed: work we plan to do but are not doing now. The current build is in `CURRENT-MILESTONE.md`. When a milestone closes, the next one is pulled from the top of this list.

## What Portrayal is

Portrayal is a framework: the kit, and demo tools that show how to use it. Everything that makes it work (formats, compiler, lint and render, `@portrayal/kit`) lives here, in one place, so anyone can build their own production tools on top for their own workflow. The pages on portrayal.dev are examples of that, not the product.

Each item below says what it adds in two places:

- **Kit:** the mechanics that any tool can call.
- **Demo:** the portrayal.dev page that shows the kit doing it.

The list is in priority order, with no dates.

## 1. Pull requests that don't hurt

Every other item reaches main through a pull request, and today each one takes 20 to 30 minutes of checks. That time grows as the library grows, because many checks walk the whole library no matter what changed. A docs-only change pays the same price as a new chassis.

- **Checks sized to the change:** a pull request runs the tests its change can reach. The whole-library run happens once per batch or per merge, not once per push.
- **Fewer manual steps between green and merged:** today that is the `full-gates` label, a second full run, the merge train and a reviewer's line.
- **A time budget that is measured:** each run reports its time, and a pull request that adds to the budget says why.
- **Contributors are not asked to wait** for a full-library run to learn their YAML is wrong. Lint and preflight answer in seconds.

## 2. Whole site, whole network (core sites first)

Head-ends, central offices, data centers and hubs: sites with rack gear. This is what operators need before they can use Portrayal across their network.

- **Kit:**
  - Cables that run from rack to rack (#1299).
  - The site file (#1297): rooms, placed racks, surfaces, pathways.
  - Sites grouped into a network, with links between sites.
- **Demo:** a small site and network on portrayal.dev.

## 3. DCIM both ways (paired with 2)

Importing is how an operator gets a whole network in quickly. Drawing is how they fix the details.

- **Kit:**
  - Import racks, devices and cables from NetBox and Nautobot into rack and site files.
  - More exports (#1111, dcTrack #1750, Device42 #1930).
  - Rack elevations drawn by Portrayal inside NetBox and Nautobot (the plugins).
- **Demo:** import a NetBox or Nautobot export on portrayal.dev and see it drawn.

## 4. Anyone can add a device

- **Kit:** `@portrayal/kit/proposal`, checking and drawing in the browser (begun in the current milestone).
- **Demo:** Add a device at full quality.
  - Submit sends a clean proposal as a device request.
  - Maintainers run the finishing steps (lock, exports, changelog).
  - A set reply time for requests and outside PRs.
- **Later:** an MCP server so chat assistants such as Microsoft Copilot can check and draw a device inside the conversation.

## 5. Recipes and community

- The recipe pack grows from what users ask.
- A regular user group.
- Recipes users send in.

## 6. Where people already draw

- Visio (#1745).
- draw.io, including its MCP server.

## 7. The edge of the network

Roadside cabinets, huts, poles, node housings, and fiber between sites. Not 19-inch, and later than the core. The remote-PHY node housing is a start.

## 8. Library by demand

Device trackers are ordered by what users ask for, not by vendor.

## 9. Install without a checkout

- The Python package on PyPI (#1931).
- npm level with main (#1932).
- Removed devices deprecated (#1933).

## Not aiming at

- Being the production tool. Portrayal is the framework and its demos; production tools are built on it.
- Real-time telemetry, polling, monitoring and alerting. A page can colour a drawing from its own data, and the kit stops there.
- Becoming a hosted service or a system of record. A DCIM stays the DCIM.
- Vendor material in any form.
- Serial numbers, MAC addresses, IP addresses or hostnames in committed data.
