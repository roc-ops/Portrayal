// THROWAWAY (#1956): open the timing page in real browsers and collect its
// numbers. Every "cold" run is a fresh browser context, so Pyodide, the
// packages and the bundle all come over the network with an empty cache, as
// for a first-time visitor. "warm" reloads the same context: a returning visitor.
// "cpu4x" is Chromium with the CPU throttled four times over through the
// DevTools protocol, standing in for an ordinary laptop; "cpu4x-net20" adds a
// 20 Mbit/s line. KINDS picks which (default chromium,webkit,cpu4x,cpu4x-net20).
//
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core \
//     node time_runs.mjs http://127.0.0.1:8765/index.html > results.json
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium, webkit } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const url = process.argv[2] || "http://127.0.0.1:8765/index.html";
const KINDS = (process.env.KINDS || "chromium,webkit,cpu4x,cpu4x-net20").split(",");
const N = Number(process.env.RUNS || 3);

async function once(page) {
  await page.goto(url);
  await page.waitForFunction(() => window.__result, null, { timeout: 180000 });
  const r = await page.evaluate(() => window.__result);
  if (r.error) throw new Error(r.error);
  return r;
}

function brief(kind, r) {
  return {
    kind, bundle: r.bundle, browser: r.userAgent, first_check_total_s: r.first_check_total_s,
    first_check_from_navigation_s: r.first_check_from_navigation_s, stages: r.stages,
    recheck_median_s: r.recheck_median_s, recheck_max_s: r.recheck_max_s,
    rechecks_drawn: r.rechecks.every((x) => x.edit_shown),
    first_clean: r.first_check.errors.length === 0 && r.first_check.lint_exit === 0,
    error_recheck_found: r.error_recheck.errors.map((e) => e.match(/\[L\d+\]/)?.[0]),
  };
}

const out = [];
for (const [name, type] of [["chromium", chromium], ["webkit", webkit]]
  .filter(([n]) => KINDS.includes(n) || (n === "chromium" && KINDS.some((k) => k.startsWith("cpu4x"))))) {
  const browser = await type.launch();
  for (let i = 0; i < (KINDS.includes(name) ? N : 0); i++) {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    out.push(brief(`${name} cold`, await once(page)));
    if (i === 0) out.push(brief(`${name} warm`, await once(page)));
    await ctx.close();
  }
  if (name === "chromium" && KINDS.includes("cpu4x")) {
    for (let i = 0; i < N; i++) {
      const ctx = await browser.newContext();
      const page = await ctx.newPage();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      out.push(brief("chromium cold cpu4x", await once(page)));
      await ctx.close();
    }
  }
  // the 4x laptop on a 20 Mbit/s line with 40 ms latency: the network
  // throttle covers the CDN and the bundle alike
  if (name === "chromium" && KINDS.includes("cpu4x-net20")) {
    for (let i = 0; i < N; i++) {
      const ctx = await browser.newContext();
      const page = await ctx.newPage();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      await cdp.send("Network.enable");
      await cdp.send("Network.emulateNetworkConditions", {
        offline: false, latency: 40, downloadThroughput: 20e6 / 8, uploadThroughput: 5e6 / 8 });
      out.push(brief("chromium cold cpu4x net20", await once(page)));
      await ctx.close();
    }
  }
  await browser.close();
  console.error(`${name} done`);
}
console.log(JSON.stringify(out, null, 1));
