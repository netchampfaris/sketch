// The owner's Viewer on a Prototype with every kind of Demo pill row: an app-wide Role, a page state named for a person
// with `kind: 'role'`, a page state, a state named Role with `kind: 'state'`, a long-titled state and a Variants set.
// `test_demo_pill_icons.py` writes the Prototype, reads the JSON this prints on stdout and makes the assertions.
//
//   node demo_pill_icons.mjs <playwright entry> <host> <port> <viewer path> <sid> [screenshot folder]
//
// For each row: its title, its icon's class, the icon's box and the title's. With a folder, the open card is saved in
// light, dark and at phone width.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, sid, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
async function look(name, { width, height, colorScheme }) {
  const context = await browser.newContext({ viewport: { width, height }, colorScheme, deviceScaleFactor: 2 })
  await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
  const page = await context.newPage()
  page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
  page.on('console', (m) => m.type() === 'error' && answer.errors.push(m.text().slice(0, 300)))
  await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
  const pill = page.locator('[data-pill="demo"] button').first()
  const card = page.locator('#sketch-demo-card')
  await pill.waitFor({ timeout: BOOT_MS })
  await sleep(1200)
  await pill.click()
  await card.waitFor({ state: 'visible', timeout: BOOT_MS })
  await sleep(400)
  const rows = await card.locator('.col-span-full > span:first-child').evaluateAll((els) =>
    els.map((el) => {
      const icon = el.querySelector('[aria-hidden="true"] > span')
      const title = el.querySelector(':scope > span.whitespace-nowrap')
      const box = (e) => {
        const r = e.getBoundingClientRect()
        return { x: r.x, y: r.y, w: r.width, h: r.height }
      }
      const lh = parseFloat(getComputedStyle(title).lineHeight)
      return {
        title: title.textContent,
        icon: [...icon.classList].find((c) => c.startsWith('lucide-')) ?? '',
        iconBox: box(icon),
        titleBox: box(title),
        lineHeight: lh,
        color: getComputedStyle(icon).backgroundColor,
        labelColor: getComputedStyle(el).color,
        mask: getComputedStyle(icon).maskImage || getComputedStyle(icon).webkitMaskImage || '',
      }
    }),
  )
  if (shots) await card.screenshot({ path: `${shots}/demo-pill-${name}.png` })
  if (shots && name === 'phone') await page.screenshot({ path: `${shots}/demo-pill-${name}-full.png` })
  await context.close()
  return rows
}

try {
  answer.light = await look('light', { width: 1280, height: 800, colorScheme: 'light' })
  answer.dark = await look('dark', { width: 1280, height: 800, colorScheme: 'dark' })
  answer.phone = await look('phone', { width: 390, height: 844, colorScheme: 'light' })
} finally {
  await browser.close()
}
process.stdout.write(JSON.stringify(answer))
