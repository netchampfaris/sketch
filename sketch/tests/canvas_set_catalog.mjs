// Opens the canvas on an owner's Prototype, reads the shell's Show list, then clicks every row and records what each
// view draws: its tiles and the words in their drawings. `test_canvas_set_catalog.py` writes the Prototypes, reads the
// JSON this prints on stdout and makes the assertions.
//
//   node canvas_set_catalog.mjs <playwright entry> <host> <port> <sid> <visits JSON>
//
// A visit is `{ name, viewer, hash }`. Each visit loads the page afresh, so the canvas finds its sets again.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, visitsJson] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const SETTLE_MS = 1500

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
  // Every tile drawn (a drawing, an error box, or a note that its set needs its page), then each tile's words. A view that never draws one has none.
  const tiles = async (frame) => {
    const drew = await frame.waitForFunction(
      () => {
        const ts = [...document.querySelectorAll('[data-tile-id]')]
        return ts.length > 0 && ts.every((t) => t.querySelector('[data-tile-drawing]') || t.textContent.includes('Could not draw') || t.textContent.includes('needs its page'))
      },
      null,
      { timeout: BOOT_MS },
    ).then(() => true, () => false)
    if (!drew) return []
    await sleep(SETTLE_MS)
    return frame.evaluate(() =>
      [...document.querySelectorAll('[data-tile-id]')].map((t) => ({
        id: t.dataset.tileId,
        text: (t.querySelector('[data-tile-drawing]')?.textContent ?? t.textContent).replace(/\s+/g, ' ').trim().slice(0, 400),
      })),
    )
  }

  for (const v of JSON.parse(visitsJson)) {
    await page.goto('about:blank')
    await page.goto(`${ORIGIN}${v.viewer}#${v.hash}`, { waitUntil: 'load', timeout: BOOT_MS })
    const frame = await frameOf()
    await page.locator('[data-panel-row]').first().waitFor({ timeout: BOOT_MS })
    const seen = { rows: [], clicks: [] }
    seen.tiles = await tiles(frame)
    seen.hash = await frame.evaluate(() => location.hash)
    seen.rows = await rows()
    for (let i = 0; i < seen.rows.length; i++) {
      await page.locator('[data-panel-row]').nth(i).click()
      const drawn = await tiles(frame)
      seen.clicks.push({ clicked: seen.rows[i].text, hash: await frame.evaluate(() => location.hash), tiles: drawn })
    }
    answer.visits[v.name] = seen
  }
} finally {
  await context.close()
  await browser.close()
}

process.stdout.write(JSON.stringify(answer))
