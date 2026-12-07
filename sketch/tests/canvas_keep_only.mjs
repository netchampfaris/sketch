// Keep only this on the canvas, in a real browser. `test_canvas_keep_only.py` writes the Prototype, reads the JSON
// this prints on stdout and makes the assertions.
//
//   node canvas_keep_only.mjs <playwright entry> <host> <port> <viewer path> <slug> <name> <owner sid> <owner csrf>
//        <editor sid> <shots dir>
//
// The owner's Keep only this asks first: they cancel, read the count and the comments line, confirm, watch it save
// and undo. An editor is not offered it.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, slug, name, ownerSid, ownerCsrf, editorSid, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const SETTLE_MS = 600
const HOME = 'src/pages/Home.vue'

const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function open(sid, viewport = { width: 1280, height: 800 }) {
	const context = await browser.newContext({ viewport })
	if (sid) await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	page.on('console', (m) => m.type() === 'error' && answer.errors.push(m.text().slice(0, 300)))
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	// The canvas messages the frame sends, for the tiles' spots (a thread is pinned to one).
	await page.addInitScript(() => {
		window.__tiles = []
		addEventListener('message', (e) => e.data?.type === 'canvas' && e.data.data?.tiles && (window.__tiles = e.data.data.tiles))
	})
	return { context, page }
}

// The frame, found again after every reload (the shell makes a new iframe).
async function frameOf(page) {
	const deadline = Date.now() + BOOT_MS
	while (Date.now() < deadline) {
		const f = page.frames().find((x) => x.url().includes('frame=1') && !x.isDetached())
		if (f) {
			const ok = await f.evaluate(() => document.readyState).catch(() => '')
			if (ok) return f
		}
		await sleep(200)
	}
	throw new Error('the shell never framed the Prototype')
}

// A fresh load each time: going to the URL the page is on would only move its hash.
async function goto(page, view) {
	const url = `${ORIGIN}${viewerPath}#/?canvas=${view}`
	if (page.url() === url) await page.reload({ waitUntil: 'load', timeout: BOOT_MS })
	else await page.goto(url, { waitUntil: 'load', timeout: BOOT_MS })
	return tiles(page)
}

// The frame once its canvas lays out `n` tiles and has drawn some (only those near the view are drawn).
async function tiles(page, n = 2) {
	const frame = await frameOf(page)
	await frame.waitForFunction(
		(n) => document.querySelectorAll('[data-tile-id]').length >= n && document.querySelectorAll('[data-tile-id] [data-tile-drawing]').length >= Math.min(n, 2),
		n,
		{ timeout: BOOT_MS },
	)
	return frame
}

const captions = (frame) => frame.$$eval('[data-tile-id] [data-tile-row="1"] span.truncate', (els) => els.map((e) => e.textContent.trim()))
const liveCaption = (frame) =>
	frame.evaluate(() => document.querySelector('[data-tile-id]:has([data-live]) [data-tile-row="1"] span.truncate')?.textContent.trim() ?? '')

async function makeLive(frame, caption) {
	const tile = frame.locator('[data-tile-id]').filter({ has: frame.locator('[data-tile-row="1"] span.truncate', { hasText: new RegExp(`^${caption}$`) }) })
	await tile.locator('[data-tile]').click()
	await frame.locator('[data-live]').waitFor({ state: 'attached', timeout: BOOT_MS })
	await frame.waitForFunction(() => getComputedStyle(document.querySelector('[data-live]')).opacity !== '0', null, { timeout: BOOT_MS })
	await sleep(SETTLE_MS)
	return tile
}

// The live tile's ⋯ menu, as the shell draws it: its items' words.
async function menuOf(page, frame) {
	await frame.locator('[aria-label="Actions for this variant"]').click()
	const menu = page.locator('[role="menu"]')
	await menu.waitFor({ timeout: 10000 })
	await sleep(400) // an item acts only on a press 300 ms after the menu opened
	return menu.locator('[role="menuitem"]').allInnerTexts()
}
async function closeMenu(page) {
	await page.keyboard.press('Escape')
	await page.locator('[role="menu"]').waitFor({ state: 'detached', timeout: 10000 })
}

const dialog = (page) => page.locator('[role="dialog"]')
const dialogOpen = async (page) => (await dialog(page).count()) > 0 && (await dialog(page).isVisible())
async function dialogFacts(page) {
	const d = dialog(page)
	await d.waitFor({ timeout: 10000 })
	await sleep(300)
	return d.evaluate((el) => {
		const h = el.querySelector('h3')
		const buttons = [...el.querySelectorAll('button')].filter((b) => b.textContent.trim())
		return {
			title: h?.textContent.trim() ?? '',
			titleOverflows: h ? h.scrollWidth > h.clientWidth + 1 : false,
			// One line: the title is no taller than its line height. Only the name truncates; the closing ”? stays inside.
			titleLines: h ? Math.round(h.getBoundingClientRect().height / parseFloat(getComputedStyle(h).lineHeight)) : 0,
			nameTruncated: (() => {
				const n = el.querySelector('[data-title-name]')
				return n ? n.scrollWidth > n.clientWidth + 1 : null
			})(),
			tailInside: (() => {
				const tail = h?.lastElementChild
				if (!tail || tail.textContent !== '”?') return false
				const t = tail.getBoundingClientRect()
				const d = el.getBoundingClientRect()
				return t.width > 0 && t.left >= d.left && t.right <= d.right
			})(),
			// Room between the title's last glyph and the close button.
			closeGap: (() => {
				const x = el.querySelector('.lucide-x')?.closest('button')
				const tail = h?.lastElementChild
				return x && tail ? Math.round(x.getBoundingClientRect().left - tail.getBoundingClientRect().right) : null
			})(),
			accessibleName: document.getElementById(el.getAttribute('aria-labelledby') ?? '')?.textContent.trim() ?? '',
			dialogOverflows: el.scrollWidth > el.clientWidth + 1,
			message: el.querySelector('p')?.textContent.trim() ?? '',
			focused: document.activeElement?.textContent?.trim() ?? '',
			buttons: buttons.map((b) => ({ label: b.textContent.trim(), h: Math.round(b.getBoundingClientRect().height) })),
		}
	})
}
async function waitClosed(page) {
	await dialog(page).waitFor({ state: 'detached', timeout: 10000 }).catch(() => {})
	await sleep(200)
	return !(await dialogOpen(page))
}

async function source(page, path = HOME) {
	const r = await page.request.get(`${ORIGIN}/api/method/sketch.api.read_prototype_file?slug=${slug}&path=${encodeURIComponent(path)}`)
	return (await r.json()).message?.content ?? ''
}

// A write reloads the frame: wait for its toast, for the new frame to draw, and for the ring to land.
async function afterWrite(page, n, said) {
	await page.locator('[data-sonner-toast]', { hasText: said }).first().waitFor({ timeout: 20000 })
	await sleep(1500)
	const frame = await tiles(page, n)
	await frame.locator('[data-live]').waitFor({ state: 'attached', timeout: BOOT_MS }).catch(() => {})
	await sleep(SETTLE_MS)
	return frame
}
const toasts = (page) => page.locator('[data-sonner-toast]').allInnerTexts()

// The live tile's Keep only this, and the facts of the confirm it opens.
async function askKeep(page, frame, caption) {
	await makeLive(frame, caption)
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Keep only this' }).click()
	return dialogFacts(page)
}
const keepButton = (page) => dialog(page).getByRole('button', { name: 'Keep only this', exact: true })

let current = null
try {
	const { context, page } = await open(ownerSid)
	current = page
	let frame = await goto(page, 'set:home/spend-summary')
	answer.captions = await captions(frame)

	// A thread on Bars: keeping Totals resolves it, keeping Bars does not.
	const comment = async (option, text) => {
		const tile = (await page.evaluate(() => window.__tiles)).find((t) => t.tile.option === option)
		return page.evaluate(
			async ({ csrf, name, anchor, text }) => {
				const r = await fetch('/api/method/sketch.viewer_api.comment_add', {
					method: 'POST',
					headers: { 'X-Frappe-CSRF-Token': csrf, Accept: 'application/json' },
					body: new URLSearchParams({ name, anchor: JSON.stringify(anchor), text }),
				})
				return r.status
			},
			{ csrf: ownerCsrf, name, anchor: { route: tile.route, tile: tile.tile, offset: { x: 0.5, y: 0.5 } }, text },
		)
	}
	answer.threadMade = await comment('bars', 'Bars reads best')
	frame = await goto(page, 'set:home/spend-summary')

	// ---- Cancel: Escape, a click outside and the Cancel button each leave the file alone
	answer.menu = await (async () => {
		await makeLive(frame, 'Totals')
		const m = await menuOf(page, frame)
		await closeMenu(page)
		return m
	})()
	answer.withComments = await askKeep(page, frame, 'Totals')
	await page.screenshot({ path: `${shots}/keep-confirm-comments.png` })
	await page.keyboard.press('Escape')
	answer.escapeCancels = await waitClosed(page)
	await askKeep(page, frame, 'Totals')
	await page.mouse.click(20, 780)
	answer.outsideCancels = await waitClosed(page)
	await askKeep(page, frame, 'Totals')
	await dialog(page).getByRole('button', { name: 'Cancel', exact: true }).click()
	answer.cancelCancels = await waitClosed(page)
	// The kept option's own thread is not counted.
	answer.keepBars = await askKeep(page, frame, 'Bars')
	await page.screenshot({ path: `${shots}/keep-confirm.png` })
	await page.keyboard.press('Escape')
	await waitClosed(page)
	// Delete on the live tile still asks to delete: Keep only this has no key.
	await frame.locator('[data-live] [data-testid="plain"]').click()
	await page.keyboard.press('Delete')
	answer.keyAsks = (await dialogFacts(page)).title
	await page.keyboard.press('Escape')
	await waitClosed(page)
	answer.untouched = await source(page)

	// ---- Comments on two removed options name both, in canvas order; on three or more, "the removed options"
	const long = answer.captions.at(-1)
	answer.moreMade = [await comment('timeline', 'Timeline one'), await comment('timeline', 'Timeline two')]
	frame = await goto(page, 'set:home/spend-summary')
	answer.two = await askKeep(page, frame, 'Totals')
	await page.screenshot({ path: `${shots}/keep-confirm-two.png` })
	await page.keyboard.press('Escape')
	await waitClosed(page)
	const longOption = (await page.evaluate(() => window.__tiles)).at(-1).tile.option
	answer.longMade = await comment(longOption, 'Long one')
	frame = await goto(page, 'set:home/spend-summary')
	answer.three = await askKeep(page, frame, 'Totals')
	await page.screenshot({ path: `${shots}/keep-confirm-three.png` })
	await page.keyboard.press('Escape')
	await waitClosed(page)
	// Delete on the long option names it in the sentence, and the dialog still wraps.
	await makeLive(frame, long)
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	answer.deleteLong = await dialogFacts(page)
	answer.deleteLong.messageOverflows = await dialog(page).evaluate((el) => {
		const p = el.querySelector('p')
		return p.scrollWidth > p.clientWidth + 1
	})
	await page.screenshot({ path: `${shots}/delete-confirm-long-comment.png` })
	await page.keyboard.press('Escape')
	await waitClosed(page)
	// Keep only this on the long option: the same one-line title.
	answer.keepLong = await askKeep(page, frame, long)
	await page.screenshot({ path: `${shots}/keep-confirm-long.png` })
	await page.keyboard.press('Escape')
	await waitClosed(page)
	// At phone width, a long and a short name.
	{
		const phone = await open(ownerSid, { width: 390, height: 844 })
		const pframe = await goto(phone.page, 'set:home/spend-summary')
		answer.phoneLong = await askKeep(phone.page, pframe, long)
		await phone.page.screenshot({ path: `${shots}/phone-keep-long.png` })
		await phone.page.keyboard.press('Escape')
		await waitClosed(phone.page)
		answer.phoneShort = await askKeep(phone.page, pframe, 'Bars')
		await phone.page.screenshot({ path: `${shots}/phone-keep-short.png` })
		await phone.context.close()
	}
	frame = await goto(page, 'set:home/spend-summary')

	// ---- A failure says why and keeps everything
	await page.route('**/api/method/sketch.api.keep_variant', (r) =>
		r.fulfill({ status: 417, contentType: 'application/json', body: JSON.stringify({ _server_messages: JSON.stringify([JSON.stringify({ message: 'Spend summary is busy.' })]) }) }),
	)
	await askKeep(page, frame, 'Totals')
	await keepButton(page).click()
	await page.locator('[data-sonner-toast]', { hasText: "Couldn't" }).first().waitFor({ timeout: 10000 })
	answer.refused = { toasts: await toasts(page), closed: await waitClosed(page), source: await source(page) }
	await page.unroute('**/api/method/sketch.api.keep_variant')

	// ---- Confirm with three others and a comment on them
	frame = await goto(page, 'set:home/spend-summary')
	await askKeep(page, frame, 'Totals')
	await keepButton(page).click()
	frame = await afterWrite(page, 1, 'Kept Totals')
	answer.keptMany = { toasts: await toasts(page), captions: await captions(frame), live: await liveCaption(frame), source: await source(page) }
	await page.locator('[data-sonner-toast]', { hasText: 'Kept Totals' }).locator('button', { hasText: 'Undo' }).click()
	frame = await afterWrite(page, 4, 'Options restored')
	answer.undoneMany = { captions: await captions(frame), source: await source(page) }

	// ---- Two options: one other, held on its way so the loading state shows
	frame = await goto(page, 'set:two/layout')
	answer.one = await askKeep(page, frame, 'Compact')
	let posts = 0
	await page.route('**/api/method/sketch.api.keep_variant', async (r) => {
		posts++
		await sleep(1500)
		await r.continue()
	})
	await keepButton(page).click()
	await sleep(300)
	answer.loadingShown = await keepButton(page).getAttribute('aria-busy')
	await keepButton(page).click({ force: true }).catch(() => {})
	await page.keyboard.press('Escape')
	answer.openWhileSaving = await dialogOpen(page)
	await page.mouse.click(20, 780)
	answer.openAfterOutside = await dialogOpen(page)
	frame = await afterWrite(page, 1, 'Kept Compact')
	await page.unroute('**/api/method/sketch.api.keep_variant')
	answer.posts = posts
	answer.keptOne = { toasts: await toasts(page), captions: await captions(frame), source: await source(page, 'src/pages/Two.vue') }
	await context.close()

	// ---- An invited editor is not offered it
	{
		const { context, page } = await open(editorSid)
		current = page
		const frame = await goto(page, 'set:home/spend-summary')
		await makeLive(frame, 'Bars')
		answer.editorMenu = await menuOf(page, frame)
		await context.close()
	}
} catch (e) {
	answer.fatal = String(e.stack ?? e).slice(0, 3000)
	await current?.screenshot({ path: `${shots}/failed.png` }).catch(() => {})
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
