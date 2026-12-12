// The owner's Viewer on a Prototype with a frappe-ui Dialog (test_escape_tool_first.py). With a tool on, Escape puts
// the tool down first and the page's dialog stays open; the next Escape, the tool now off, closes the dialog.
// `test_escape_tool_first.py` writes the Prototype, reads the JSON this prints on stdout and makes the assertions.
//
//   node escape_tool_first.mjs <playwright entry> <host> <port> <viewer path> <sid> [evidence dir]
//
// For each tool (Note, Comment, Tweak) and each place the focus can be (the shell, the frame), it opens the dialog,
// turns the tool on, presses Escape three times and reports after each press: which tool is lit and whether the dialog and the toolbar are
// open. One more run leaves a note box open on the dialog first, so it takes three presses: box, tool, dialog.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, sid, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const LABELS = { note: 'Note', comment: 'Comment', tweak: 'Tweak' }

const answer = { runs: {}, errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])

try {
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	const shot = (name) => evidence && page.screenshot({ path: `${evidence}/escape-${name}.png` })

	await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
	let frame = null
	for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
	if (!frame) throw new Error('the shell never framed the Prototype')
	frame.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	await frame.getByRole('button', { name: 'Open dialog' }).waitFor({ timeout: BOOT_MS })

	const bar = page.getByRole('toolbar', { name: 'Annotate' })
	// The lit tab's words, or '' when no tool is on.
	const lit = () =>
		bar
			.evaluate((b) => b.querySelector('[role="radio"][aria-checked="true"]')?.textContent.trim() ?? '')
			.catch(() => '')
	const dialogOpen = async () => (await frame.locator('[role="dialog"][data-state="open"]').count()) > 0
	const state = async () => ({ tool: (await lit()).replace(/\d+$/, '').trim(), dialog: await dialogOpen(), bar: await bar.isVisible().catch(() => false) })

	async function toolOff() {
		for (let i = 0; i < 4 && (await lit()); i++) {
			await page.evaluate(() => document.activeElement?.blur?.())
			await page.keyboard.press('Escape')
			await sleep(250)
		}
	}
	async function openDialog() {
		if (!(await dialogOpen())) await frame.getByRole('button', { name: 'Open dialog' }).click()
		await frame.getByText('Course details').waitFor()
		await sleep(300)
	}
	async function closeDialog() {
		for (let i = 0; i < 3 && (await dialogOpen()); i++) {
			await frame.getByRole('button', { name: 'Keep' }).focus()
			await page.keyboard.press('Escape')
			await sleep(300)
		}
	}
	async function tool(kind) {
		if (!(await bar.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Annotate' }).first().click()
		await bar.getByText(LABELS[kind], { exact: true }).first().click()
		// Off the toolbar, so its tab's tooltip is not up to take the first Escape.
		await page.mouse.move(1200, 60)
		await sleep(700)
	}
	async function focusIn(where) {
		// Inside the dialog while it is open; on the page's own button once it has closed.
		if (where === 'frame') await frame.getByRole('button', { name: (await dialogOpen()) ? 'Keep' : 'Open dialog' }).focus()
		else await page.evaluate(() => (document.activeElement instanceof HTMLElement ? document.activeElement.blur() : null))
		await sleep(100)
		return page.evaluate(() => (document.activeElement?.tagName === 'IFRAME' ? 'frame' : 'shell'))
	}
	async function press(log) {
		await page.keyboard.press('Escape')
		await sleep(400)
		log.push(await state())
	}

	for (const kind of ['note', 'comment', 'tweak']) {
		for (const where of ['shell', 'frame']) {
			await toolOff()
			await closeDialog()
			await openDialog()
			await tool(kind)
			const focus = await focusIn(where)
			const log = [await state()]
			await press(log)
			await shot(`${kind}-${where}-1`)
			// Pressed where the focus was before: in the frame, the dialog's button still has it.
			if (where === 'frame') await focusIn('frame')
			await press(log)
			// Nothing left but the toolbar: the next Escape closes it.
			if (where === 'frame') await focusIn('frame')
			await press(log)
			answer.runs[`${kind}:${where}`] = { focus, log }
		}
	}

	// A note box open on an element of the dialog: the box goes first, then the tool, then the dialog.
	await toolOff()
	await closeDialog()
	await openDialog()
	await tool('note')
	const r = await frame.getByText('Course details').boundingBox()
	const iframe = await page.locator('iframe').first().boundingBox()
	const at = { x: iframe.x + r.x + 10, y: iframe.y + r.y + r.height / 2 }
	await page.mouse.move(at.x, at.y)
	await sleep(150)
	await page.mouse.click(at.x, at.y)
	const box = page.getByPlaceholder('What should change?').first()
	await box.waitFor({ timeout: 5000 })
	const log = [{ ...(await state()), box: await box.isVisible() }]
	for (let i = 0; i < 4; i++) {
		await page.keyboard.press('Escape')
		await sleep(400)
		log.push({ ...(await state()), box: await box.isVisible().catch(() => false) })
	}
	await shot('note-box')
	answer.runs['note:box'] = { focus: 'shell', log }
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
