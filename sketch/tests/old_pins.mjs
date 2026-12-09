// The owner's Viewer on the Cases page of test_note_names.py, for pins saved before they kept their layer
// (test_old_pins.py).
//
//   node old_pins.mjs <playwright entry> <host> <port> <sid> <viewer path> <phase> [evidence dir]
//
// Phase `measure`: for each card title and the Section's heading, a path that finds it and its box, as a pin made then
// saved them. Phase `pins`: every comment pin and every note pin, each with the words under its tip, in the frame.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, viewerPath, phase, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: evidence ? 2 : 1 })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])

try {
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
	let frame = null
	for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
	if (!frame) throw new Error('the shell never framed the Prototype')
	await frame.getByText('Brand refresh').waitFor({ timeout: BOOT_MS })
	await sleep(400)
	const iframe = await page.locator('iframe').first().boundingBox()

	if (phase === 'measure') {
		answer.els = await frame.evaluate(() => {
			const path = (el) => {
				const parts = []
				for (let e = el; e && e.id !== 'app'; e = e.parentElement) parts.unshift(`${e.tagName.toLowerCase()}:nth-child(${[...e.parentElement.children].indexOf(e) + 1})`)
				return `#app > ${parts.join(' > ')}`
			}
			const els = [...document.querySelectorAll('p, h2')].filter((e) => /^(Quarterly plan|Brand refresh|Support macros|Cards)$/.test(e.textContent.trim()))
			return Object.fromEntries(
				els.map((e) => {
					const r = e.getBoundingClientRect()
					return [e.textContent.trim(), { selector: path(e), element: `${e.tagName.toLowerCase()}.${[...e.classList].slice(0, 2).join('.')}`, rect: { x: r.left, y: r.top, w: r.width, h: r.height } }]
				}),
			)
		})
	} else {
		const bar = page.getByRole('toolbar', { name: 'Annotate' })
		await page.getByRole('button', { name: 'Annotate' }).first().click()
		async function pins(mode) {
			await bar.getByText(mode, { exact: true }).first().click()
			await sleep(1200)
			const all = await page.locator('button[data-annotate-pin]').evaluateAll((bs) =>
				bs.map((b) => ({ label: b.getAttribute('aria-label') ?? b.textContent.trim(), x: parseFloat(b.style.left), y: parseFloat(b.style.top), faded: b.classList.contains('opacity-50') })),
			)
			const under = await frame.evaluate(
				(points) => points.map(([x, y]) => document.elementFromPoint(x, y + 2)?.textContent.replace(/\s+/g, ' ').trim().slice(0, 60) ?? null),
				all.map((p) => [p.x - iframe.x, p.y - iframe.y]),
			)
			return all.map((p, i) => ({ label: p.label, faded: p.faded, on: under[i] }))
		}
		answer.comments = await pins('Comment')
		answer.notes = await pins('Note')
		if (evidence) await page.screenshot({ path: `${evidence}/old-pins.png` })
	}
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
