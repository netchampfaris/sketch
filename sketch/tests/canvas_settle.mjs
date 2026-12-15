// An offscreen render waits for its page to settle before its picture is taken. `test_canvas_settle.py` reads the JSON this
// prints on stdout and makes the assertions.
//
//   node canvas_settle.mjs <playwright entry> <esbuild> <node_modules for the bundle> <runtime/variants folder>
//
// It bundles settle.ts (`track`) and runs it in a real page, with real timeouts, a real fetch Playwright holds back, and a
// real MutationObserver. Each case is one render, run one after another as Canvas.vue runs them. No server is needed.
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [, , playwrightEntry, esbuild, modules, variants] = process.argv;
const { chromium } = await import(pathToFileURL(playwrightEntry).href);

const work = mkdtempSync(join(tmpdir(), "settle-"));
writeFileSync(
  join(work, "entry.ts"),
  `import { track } from ${JSON.stringify(
    join(variants, "settle.ts")
  )}\nwindow.__track = track\n`
);
const bundle = join(work, "bundle.js");
execFileSync(
  esbuild,
  [
    join(work, "entry.ts"),
    "--bundle",
    "--format=iife",
    "--platform=browser",
    `--outfile=${bundle}`,
    "--log-level=error",
  ],
  {
    env: { ...process.env, NODE_PATH: modules },
  }
);

const ORIGIN = "https://settle.test";
const SLOW = 300;

const browser = await chromium.launch();
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 300)));
// The page and its fetch share one origin, so the fetch needs no CORS. `/slow` answers SLOW ms after it is asked.
await page.route(`${ORIGIN}/**`, async (route) => {
  if (route.request().url().endsWith("/slow"))
    await new Promise((r) => setTimeout(r, SLOW));
  await route.fulfill({
    contentType: "text/html",
    body: "<!doctype html><body></body>",
  });
});
await page.goto(`${ORIGIN}/`);
await page.addScriptTag({ path: bundle });

const answer = await page.evaluate(async (SLOW) => {
  const track = window.__track;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const root = (html = "") => {
    const el = document.createElement("div");
    el.innerHTML = html;
    document.body.append(el);
    return el;
  };
  // How long `settled` took, in ms from the call.
  const timed = async (render, el) => {
    const t = performance.now();
    await render.settled(el);
    return Math.round(performance.now() - t);
  };
  const out = {};

  {
    const r = track();
    out.idle = await timed(r, root("<p>ready</p>"));
    r.stop();
  }

  for (const busy of [
    '<div class="fui-skeleton"></div>',
    '<div aria-busy="true"></div>',
  ]) {
    const r = track();
    const el = root(busy);
    setTimeout(() => (el.innerHTML = '<p id="content">loaded</p>'), 450);
    const ms = await timed(r, el);
    out[busy.includes("skeleton") ? "skeleton" : "ariaBusy"] = {
      ms,
      content: !!el.querySelector("#content"),
    };
    r.stop();
  }

  {
    const r = track();
    let done = false;
    fetch("/slow").then(() => (done = true));
    const ms = await timed(r, root());
    out.fetch = { ms, done };
    r.stop();
  }

  {
    const r = track();
    let live = true;
    const tick = () => live && setTimeout(tick, 100);
    tick();
    out.rearming = await timed(r, root());
    live = false;
    r.stop();
  }

  {
    const r = track();
    setTimeout(() => {}, 1500);
    out.long = await timed(r, root());
    r.stop();
  }

  // Render A leaves a slow fetch and a timeout running when it ends. B starts with nothing pending.
  {
    const a = track();
    let fetched = false;
    let fired = false;
    fetch("/slow").then(() => (fetched = true));
    setTimeout(() => (fired = true), 200);
    a.stop();
    const b = track();
    const el = root("<p>ready</p>");
    const first = await timed(b, el);
    await sleep(SLOW + 100);
    const late = { fetched, fired };
    const afterLate = await timed(b, el);
    // A's stop again, now that B is the current render: B still counts what its page sets off.
    a.stop();
    setTimeout(() => {}, 200);
    const held = await timed(b, el);
    b.stop();
    out.isolation = { first, late, afterLate, held };
  }

  return out;
}, SLOW);
answer.errors = errors;
console.log(JSON.stringify(answer));
await browser.close();
