// Opens the canvas on a few views of the owner's Prototypes and reads the shell's Show list: each row's text and whether it
// is the selected one, with the tiles the view draws. `test_canvas_duplicate_sets.py` writes the Prototypes, reads the
// JSON this prints on stdout and makes the assertions.
//
//   node canvas_duplicate_sets.mjs <playwright entry> <host> <port> <sid> <visits JSON>
//
// A visit is `{ name, viewer, hash, fresh?, demoOpen?, clickAll?, empty?, notePin? }`. With `fresh`, the page loads afresh,
// so the canvas names its pages again. With `demoOpen`, the page loads afresh with the canvas shut, and the canvas opens
// from the Demo card's Open canvas. With `clickAll`, it then clicks every row in turn
// and records the selected rows, the frame's hash and the tiles after each click. With `notePin`, it picks the Note tool
// and counts the pins of the note with those words.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, visitsJson] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const SETTLE_MS = 2000

const answer = { visits: {}, errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])

try {
  const page = await context.newPage()
  page.on('console', (m) => m.type() === 'error' && answer.errors.push(m.text().slice(0, 300)))
  page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))

  const frameOf = async () => {
    const deadline = Date.now() + BOOT_MS
    while (Date.now() < deadline) {
      const f = page.frames().find((x) => x.url().includes('frame=1'))
      if (f) return f
      await sleep(250)
    }
    throw new Error('the shell never framed the Prototype')
  }
  const rows = () =>
    page.locator('[data-panel-row]').evaluateAll((bs) => bs.map((b) => ({ text: b.title, selected: b.getAttribute('aria-current') === 'true' })))
  // `empty`: a view that draws no tile (one option with no states built), so there is nothing to wait for.
  const read = async (frame, empty = false) => {
    if (!empty) await frame.waitForFunction(() => document.querySelectorAll('[data-tile-id]').length > 0, null, { timeout: BOOT_MS })
    await sleep(SETTLE_MS)
    return {
      hash: await frame.evaluate(() => location.hash),
      tiles: await frame.evaluate(() => [...document.querySelectorAll('[data-tile-id]')].map((t) => t.dataset.tileId)),
      rows: await rows(),
    }
  }

  for (const v of JSON.parse(visitsJson)) {
    // A hash change alone keeps the canvas that opened before, and what it learnt.
    if (v.fresh || v.demoOpen) await page.goto('about:blank')
    await page.goto(`${ORIGIN}${v.viewer}#${v.hash}`, { waitUntil: 'load', timeout: BOOT_MS })
    const frame = await frameOf()
    if (v.demoOpen) {
      const pill = page.locator('[data-pill="demo"] button').first()
      await pill.waitFor({ timeout: BOOT_MS })
      // A dialog the route opens covers the pill: shut it first, as a person would.
      if (await pill.getAttribute('inert').then((x) => x !== null)) {
        await frame.locator('body').press('Escape')
        await sleep(SETTLE_MS)
      }
      await pill.click({ timeout: BOOT_MS })
      // The card sorts its rows by where the sets sit once the page has drawn them.
      await sleep(SETTLE_MS)
      await page.locator('#sketch-demo-card').getByRole('button', { name: 'Open canvas' }).click()
    }
    await page.locator('[data-panel-row]').first().waitFor({ timeout: BOOT_MS })
    const seen = await read(frame, v.empty)
    seen.emptyText = await page.getByText('No states built yet').count()
    if (v.clickAll) {
      seen.clicks = []
      for (let i = 0; i < seen.rows.length; i++) {
        await page.locator('[data-panel-row]').nth(i).click()
        const after = await read(frame)
        seen.clicks.push({ clicked: seen.rows[i].text, selected: after.rows.filter((r) => r.selected).map((r) => r.text), tiles: after.tiles.length, hash: after.hash, tileIds: after.tiles })
      }
    }
    if (v.notePin) {
      // The canvas keeps the toolbar out, so the Annotate button shows only when it is not.
      const bar = page.getByRole('toolbar', { name: 'Annotate' })
      if (!(await bar.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Annotate' }).first().click()
      await bar.getByText('Note', { exact: true }).first().click()
      await sleep(SETTLE_MS)
      seen.notePins = await page.locator(`button[data-annotate-pin][aria-label$=": ${v.notePin}"]`).count()
    }
    answer.visits[v.name] = seen
  }
} finally {
  await context.close()
  await browser.close()
}

process.stdout.write(JSON.stringify(answer))
