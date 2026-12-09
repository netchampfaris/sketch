// The owner's Viewer on a Cases page whose cards sit in the slot of a plain `Section` wrapper (test_note_names.py).
// Reads the hover tag on the Send button of an open Share dialog (a frappe-ui Dialog's own action), then, the dialog
// closed, on a card's words, its Button and the Section's heading. Then leaves a note on each of the three,
// with the heading of each note's box, and prints the notes list and the text Copy prompt puts on the clipboard.
//
//   node note_names.mjs <playwright entry> <host> <port> <sid> <viewer path> [evidence dir]
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, viewerPath, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: evidence ? 2 : 1 })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
// Copy prompt's text, kept where the test can read it.
await context.addInitScript(() => {
	if (window.top !== window) return
	Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => void (window.__copied = t) } })
})

try {
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
	let frame = null
	for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
	if (!frame) throw new Error('the shell never framed the Prototype')
	await frame.getByText('Brand refresh').waitFor({ timeout: BOOT_MS })
	await sleep(400)

	// The hover tag over an element, with Note on.
	async function tag(loc) {
		const r = await loc.first().boundingBox()
		await page.mouse.move(r.x + Math.min(20, r.width / 2), r.y + r.height / 2)
		await sleep(400)
		return page.locator('[data-hover-tag]').first().innerText()
	}

	// The dialog opens before any tool is on: with Note on, a press in the page picks instead.
	await frame.getByRole('button', { name: 'Share' }).click()
	const send = frame.getByRole('button', { name: 'Send' })
	await send.waitFor({ timeout: 5000 })
	await sleep(400)
	const bar = page.getByRole('toolbar', { name: 'Annotate' })
	await page.getByRole('button', { name: 'Annotate' }).first().click()
	await bar.getByText('Note', { exact: true }).first().click()
	await sleep(700)
	const dialogButton = await tag(send)
	// Escape puts the tool down, then closes the dialog; Note goes back on for the rest.
	for (let i = 0; i < 3 && (await send.isVisible()); i++) {
		await page.evaluate(() => document.activeElement?.blur?.())
		await page.keyboard.press('Escape')
		await sleep(400)
	}
	await bar.getByText('Note', { exact: true }).first().click()
	await sleep(700)

	answer.tags = {
		dialogButton,
		words: await tag(frame.getByText('Brand refresh', { exact: true })),
		heading: await tag(frame.getByRole('heading', { name: 'Cards' })),
		button: await tag(frame.getByRole('button', { name: 'Open board' })),
	}
	if (evidence) await page.screenshot({ path: `${evidence}/note-names-tag.png` })
	// The heading of each note's box, by the note's words.
	answer.heads = {}

	async function leave(loc, words) {
		const r = await loc.first().boundingBox()
		const at = { x: r.x + Math.min(20, r.width / 2), y: r.y + r.height / 2 }
		await page.mouse.move(at.x, at.y)
		await sleep(150)
		await page.mouse.click(at.x, at.y)
		const box = page.getByPlaceholder('What should change?').first()
		await box.waitFor({ timeout: 5000 })
		answer.heads[words] = await page.getByRole('dialog', { name: 'Note' }).locator('p span').first().innerText()
		if (evidence && words === 'card button') await sleep(400).then(() => page.screenshot({ path: `${evidence}/note-names-box.png` }))
		await box.fill(words)
		await box.press('Enter')
		await page.getByLabel(new RegExp(`^Note \\d+: ${words}$`)).first().waitFor({ timeout: 10000 })
		await sleep(600)
	}
	await leave(frame.getByText('Brand refresh', { exact: true }), 'card words')
	await leave(frame.getByRole('button', { name: 'Open board' }), 'card button')
	await leave(frame.getByRole('heading', { name: 'Cards' }), 'section heading')

	await page.locator('[data-notes-trigger]').first().click()
	await page.locator('[data-notes-panel]').waitFor()
	await sleep(300)
	answer.list = (await page.locator('[data-notes-panel]').innerText()).replace(/\s*\n\s*/g, ' | ')
	if (evidence) await page.screenshot({ path: `${evidence}/note-names-list.png` })
	await page.locator('[data-notes-trigger]').first().click()
	await sleep(300)

	await bar.getByRole('button', { name: 'Copy prompt' }).click()
	await sleep(500)
	answer.prompt = await page.evaluate(() => window.__copied ?? null)
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
