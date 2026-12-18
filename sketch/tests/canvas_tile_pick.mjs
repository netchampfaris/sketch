// The owner's Viewer on a Prototype with a Card set and a set of dialogs. `test_canvas_tile_pick.py` writes the
// Prototype, reads the JSON this prints on stdout and makes the assertions.
//
//   node canvas_tile_pick.mjs <playwright entry> <host> <port> <viewer path> <sid> [evidence folder]
//
// With Note in hand it hovers the Approve button's label, the Open badge and the "42" cell, on the plain page and on
// the Roomy tile, and reports the shell's hover outline next to the element's own box. On the tile it leaves a note on
// Approve and a comment on the badge. Then the same cell on a zoomed-out canvas, a dialog option's body, and the note's
// pin after a reload.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, sid, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const answer = {}
const logs = []
const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])

const boxOf = (loc) => loc.evaluate((e) => (({ x, y, width: w, height: h }) => ({ x, y, w, h }))(e.getBoundingClientRect()))

async function open(hash, tiles) {
	const page = await context.newPage()
	page.on('pageerror', (e) => logs.push(String(e).slice(0, 300)))
	await page.goto(`${ORIGIN}${viewerPath}#${hash}`, { waitUntil: 'load', timeout: BOOT_MS })
	let frame = null
	for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
	if (!frame) throw new Error('the shell never framed the Prototype')
	if (tiles) await frame.waitForFunction((n) => document.querySelectorAll('[data-tile-id] [inert]').length >= n, tiles, { timeout: BOOT_MS })
	else await frame.locator('h1').waitFor({ timeout: BOOT_MS })
	await sleep(1000)
	const iframe = await page.locator('iframe').first().boundingBox()
	const bar = page.getByRole('toolbar', { name: 'Annotate' })
	const tool = async (name) => {
		if (!(await bar.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Annotate' }).first().click()
		await bar.getByText(name, { exact: true }).first().click()
		await sleep(600)
	}
	// An element's box in the shell's coordinates.
	const inPage = async (loc) => {
		const r = await boxOf(loc)
		return { x: r.x + iframe.x, y: r.y + iframe.y, w: r.w, h: r.h }
	}
	// The shell's hover outline over the element, after the pointer moves onto its middle.
	const hover = async (loc, shot) => {
		const element = await inPage(loc)
		const at = { x: element.x + element.w / 2, y: element.y + element.h / 2 }
		await page.mouse.move(at.x - 4, at.y - 4)
		await page.mouse.move(at.x, at.y, { steps: 4 })
		await sleep(500)
		const outline = await page.evaluate(() => {
			const box = [...document.querySelectorAll('div.fixed.border-outline-blue-6')].find((d) => d.className.includes('rounded-[4px]'))
			if (!box || getComputedStyle(box).display === 'none' || getComputedStyle(box).opacity === '0') return null
			const r = box.getBoundingClientRect()
			return { x: r.x, y: r.y, w: r.width, h: r.height, label: box.querySelector('[data-hover-tag]')?.textContent ?? '' }
		})
		if (evidence && shot) await page.screenshot({ path: `${evidence}/tilepick-${shot}.png` })
		return { element, outline }
	}
	const leave = async (loc, placeholder, words) => {
		const r = await inPage(loc)
		await page.mouse.click(r.x + r.w / 2, r.y + r.h / 2)
		const box = page.getByPlaceholder(placeholder).first()
		await box.waitFor({ timeout: 5000 })
		await box.fill(words)
		await box.press('Enter')
		await page.getByLabel(new RegExp(`: ${words}$`)).first().waitFor({ timeout: 10000 })
		// Past the notes' save debounce.
		await sleep(1500)
		await page.keyboard.press('Escape')
		await sleep(300)
	}
	const zoom = async () => parseInt((await frame.getByRole('button', { name: 'Zoom', exact: true }).innerText().catch(() => '0')) || '0', 10)
	return { page, frame, tool, hover, leave, inPage, zoom }
}

// The elements of a card the page picks: the innermost one under the pointer.
const targets = (root) => ({
	approve: root.locator('button').filter({ hasText: 'Approve' }).locator('span').filter({ hasText: 'Approve' }).first(),
	badge: root.getByText('Open', { exact: true }).first(),
	cell: root.locator('td').filter({ hasText: /^42$/ }).first(),
})

try {
	// The plain page: the reference.
	{
		const v = await open('/', 0)
		await v.tool('Note')
		answer.page = { approve: await v.hover(targets(v.frame.locator('#app')).approve, 'page-approve') }
		await v.page.close()
	}
	// The Roomy tile, at the canvas's own zoom: hover, then a note and a comment.
	{
		const v = await open('/?canvas=set:home/card', 2)
		const roomy = targets(v.frame.locator('[data-tile-id]').nth(1).locator('[data-tile-drawing]').first())
		await v.tool('Note')
		answer.tile = { zoom: await v.zoom() }
		for (const [name, loc] of Object.entries(roomy)) answer.tile[name] = await v.hover(loc, `tile-${name}`)
		await v.leave(roomy.approve, 'What should change?', 'tile note on approve')
		await v.tool('Comment')
		await v.leave(roomy.badge, 'Add a comment…', 'tile comment on badge')
		// Zoomed out.
		for (let i = 0; i < 2; i++) {
			await v.frame.getByRole('button', { name: 'Zoom out' }).click()
			await sleep(500)
		}
		await v.tool('Note')
		answer.zoomed = { zoom: await v.zoom(), cell: await v.hover(roomy.cell, 'zoomed-cell') }
		await v.page.close()
	}
	// A set whose options are dialogs: the Recipe tile's body.
	{
		const v = await open('/?canvas=set:home/new-item', 2)
		await v.tool('Note')
		const body = v.frame.locator('[data-tile-id]').nth(1).locator('[data-tile-drawing]').first().getByText('From a recipe body').first()
		answer.dialog = { body: await v.hover(body, 'dialog-body') }
		await v.page.close()
	}
	// After a reload: the note's pin on Approve.
	{
		const v = await open('/?canvas=set:home/card', 2)
		await v.tool('Note')
		const roomy = targets(v.frame.locator('[data-tile-id]').nth(1).locator('[data-tile-drawing]').first())
		const pin = v.page.locator('button[data-annotate-pin][aria-label$=": tile note on approve"]').first()
		await pin.waitFor({ timeout: 10000 }).catch(() => {})
		answer.reloaded = {
			approve: await v.inPage(roomy.approve.locator('xpath=ancestor::button[1]')),
			pin: (await pin.count()) ? await pin.evaluate((b) => (({ left: x, top: y }) => ({ x, y }))(b.parentElement.getBoundingClientRect())) : null,
		}
		await v.page.close()
	}
	answer.errors = logs
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
