// Delete variant on the canvas, in a real browser. `test_canvas_delete_variant.py` writes the Prototype, reads the
// JSON this prints on stdout and makes the assertions.
//
//   node canvas_delete_variant.mjs <playwright entry> <host> <port> <viewer path> <slug> <name> <owner sid>
//        <owner csrf> <editor sid> <reader sid> <shots dir>
//
// The owner deletes from the tile menu and with the keyboard, cancels, confirms, undoes, and meets every case where
// the key must do nothing. The editor, a reader and a Guest are offered nothing.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, slug, name, ownerSid, ownerCsrf, editorSid, readerSid, shots] = process.argv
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

// Delete or Backspace with the focus where it is; whether the confirm opened (it is then cancelled).
async function keyOpens(page, key = 'Delete') {
	await page.keyboard.press(key)
	await sleep(500)
	const opened = await dialogOpen(page)
	if (opened) {
		// Escape cancels; another dialog of the page's must not be what was seen.
		const words = await dialog(page).first().innerText()
		await page.keyboard.press('Escape')
		await waitClosed(page)
		return words.includes('This removes it from') ? 'confirm' : 'other dialog'
	}
	return ''
}

let current = null
try {
	// ---------------------------------------------------------------- the owner
	const { context, page } = await open(ownerSid)
	current = page
	let frame = await goto(page, 'set:home/spend-summary')
	answer.captions = await captions(frame)

	// A thread on Bars, so its confirm counts one comment.
	const bars = (await page.evaluate(() => window.__tiles)).find((t) => t.tile.option === 'bars')
	const made = await page.evaluate(
		async ({ csrf, name, anchor }) => {
			const r = await fetch('/api/method/sketch.viewer_api.comment_add', {
				method: 'POST',
				headers: { 'X-Frappe-CSRF-Token': csrf, Accept: 'application/json' },
				body: new URLSearchParams({ name, anchor: JSON.stringify(anchor), text: 'Bars reads best' }),
			})
			return r.status
		},
		{ csrf: ownerCsrf, name, anchor: { route: bars.route, tile: bars.tile, offset: { x: 0.5, y: 0.5 } } },
	)
	answer.threadMade = made
	frame = await goto(page, 'set:home/spend-summary')

	// The menu path: Delete variant is last, and asks.
	await makeLive(frame, 'Bars')
	answer.ownerMenu = await menuOf(page, frame)
	await page.screenshot({ path: `${shots}/menu.png` })
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	answer.withComments = await dialogFacts(page)
	await page.screenshot({ path: `${shots}/confirm-comments.png` })
	// Escape cancels.
	await page.keyboard.press('Escape')
	answer.escapeCancels = await waitClosed(page)
	// A click outside cancels.
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).waitFor()
	await sleep(300)
	await page.mouse.click(20, 780)
	answer.outsideCancels = await waitClosed(page)
	answer.untouched = (await source(page)).includes('#bars')

	// The key path, with the focus in the frame (on the live tile's page) and then in the shell.
	frame = await frameOf(page)
	await frame.locator('[data-live] [data-testid="plain"]').click()
	answer.keyInFrame = await keyOpens(page, 'Delete')
	answer.backspaceInFrame = await keyOpens(page, 'Backspace')
	await page.locator('body').focus()
	await page.evaluate(() => document.activeElement?.blur())
	answer.keyInShell = await keyOpens(page, 'Delete')

	// ---- Never: typing, a modifier, a tool in hand, a menu, a dialog or a popover open
	await frame.locator('[data-live] [data-testid="field"]').click()
	answer.inInput = await keyOpens(page, 'Backspace')
	await frame.locator('[data-live] [data-testid="area"]').click()
	answer.inTextarea = await keyOpens(page, 'Delete')
	await frame.locator('[data-live] [data-testid="editable"]').click()
	answer.inEditable = await keyOpens(page, 'Backspace')
	await frame.locator('[data-live] [data-testid="plain"]').click()
	const mods = {}
	for (const key of ['Shift+Delete', 'Meta+Backspace', 'Control+Delete', 'Alt+Backspace']) mods[key] = await keyOpens(page, key)
	answer.withModifier = mods
	// The page's own dialog and menu, opened in the live tile.
	await frame.locator('[data-live] [data-testid="open-dialog"]').click()
	await frame.locator('[role="dialog"][data-dismissable-layer]').waitFor({ state: 'attached', timeout: 10000 })
	answer.pageDialog = await keyOpens(page, 'Delete')
	await page.keyboard.press('Escape')
	await sleep(400)
	await frame.locator('[data-live] [data-testid="open-menu"]').click()
	await frame.locator('[role="menu"]').waitFor({ state: 'attached', timeout: 10000 })
	answer.pageMenu = await keyOpens(page, 'Delete')
	await page.keyboard.press('Escape')
	await sleep(400)
	// The shell's own tile menu open.
	await menuOf(page, frame)
	answer.shellMenu = await keyOpens(page, 'Delete')
	await closeMenu(page).catch(() => {})
	// A tool in hand: no Delete variant in the menu either (the tile goes back to a drawing, so the ⋯ goes too).
	await frame.locator('[data-live] [data-testid="plain"]').click()
	await page.keyboard.press('c')
	await sleep(500)
	answer.toolPicked = await frame.evaluate(() => !!document.querySelector('[data-tile].cursor-crosshair'))
	answer.toolInHand = await keyOpens(page, 'Delete')
	await page.keyboard.press('Escape')
	await sleep(300)
	await page.keyboard.press('Escape')
	await sleep(300)
	answer.untouchedAfterNever = (await source(page)).includes('#bars')

	// ---- Confirm, with the key: Bars goes, the ring lands on Timeline, after it
	frame = await goto(page, 'set:home/spend-summary')
	await makeLive(frame, 'Bars')
	await frame.locator('[data-live] [data-testid="plain"]').click()
	await page.keyboard.press('Delete')
	await dialog(page).waitFor()
	await sleep(300)
	// Held a moment on its way, so the button's loading state shows and a second press can be tried.
	let posts = 0
	await page.route('**/api/method/sketch.api.delete_variant_option', async (r) => {
		posts++
		await sleep(1500)
		await r.continue()
	})
	const del = dialog(page).getByRole('button', { name: 'Delete', exact: true })
	await del.click()
	await sleep(300)
	answer.loadingShown = await del.getAttribute('aria-busy')
	await del.click({ force: true }).catch(() => {})
	await page.keyboard.press('Escape')
	answer.openWhileSaving = await dialogOpen(page)
	frame = await afterWrite(page, 3, 'Deleted Bars')
	await page.unroute('**/api/method/sketch.api.delete_variant_option')
	answer.posts = posts
	answer.deleted = { toasts: await toasts(page), captions: await captions(frame), live: await liveCaption(frame), source: await source(page) }
	await page.screenshot({ path: `${shots}/toast.png` })

	// Undo: Bars comes back in its place, ringed.
	await page.locator('[data-sonner-toast]', { hasText: 'Deleted Bars' }).locator('button', { hasText: 'Undo' }).click()
	frame = await afterWrite(page, 4, 'Restored Bars')
	await sleep(800)
	answer.undone = { toasts: await toasts(page), captions: await captions(frame), live: await liveCaption(frame), source: await source(page) }

	// The last option goes: the ring lands on the one before. Then the first (the default) goes.
	frame = await goto(page, 'set:home/spend-summary')
	const last = (await captions(frame)).at(-1)
	await makeLive(frame, last)
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	answer.longLabel = await dialogFacts(page)
	await page.screenshot({ path: `${shots}/confirm-long.png` })
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 3, 'Deleted A very long')
	answer.lastGone = { captions: await captions(frame), live: await liveCaption(frame) }

	await makeLive(frame, 'Totals')
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	answer.plain = await dialogFacts(page)
	await page.screenshot({ path: `${shots}/confirm.png` })
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 2, 'Deleted Totals')
	answer.defaultGone = { captions: await captions(frame), live: await liveCaption(frame), source: await source(page) }

	// ---- Ten options: a middle one goes, the next is ringed
	frame = await goto(page, 'set:many/grid')
	frame = await tiles(page, 11)
	await makeLive(frame, 'Option 5')
	await frame.locator('[data-live] [data-testid="plain"]').click().catch(() => {})
	await page.keyboard.press('Delete')
	await dialog(page).waitFor()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 10, 'Deleted Option 5')
	answer.many = { captions: await captions(frame), live: await liveCaption(frame) }

	// The owner may delete a teammate's variant too.
	await makeLive(frame, 'Dense')
	answer.ownerOnTeammate = await menuOf(page, frame)
	await closeMenu(page)

	// ---- A card repeated in a list: one tag, every copy follows
	frame = await goto(page, 'set:cards/card')
	await makeLive(frame, 'Outline')
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 2, 'Deleted Outline')
	answer.cards = { captions: await captions(frame), source: await source(page, 'src/components/Card.vue') }

	// ---- Two down to one: the last option offers no Delete, and the key does nothing
	frame = await goto(page, 'set:two/layout')
	await makeLive(frame, 'Roomy')
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	await page.locator('[data-sonner-toast]', { hasText: 'Deleted Roomy' }).first().waitFor({ timeout: 20000 })
	await sleep(2000)
	frame = await tiles(page, 1)
	await page.screenshot({ path: `${shots}/two-to-one.png` })
	await makeLive(frame, 'Compact')
	answer.oneLeftMenu = await menuOf(page, frame)
	await closeMenu(page)
	await frame.locator('[data-live] [data-testid="plain"]').click().catch(() => {})
	answer.oneLeftKey = await keyOpens(page, 'Delete')
	answer.twoSource = await source(page, 'src/pages/Two.vue')

	// ---- Error: the server refuses, then the connection fails
	frame = await goto(page, 'set:home/spend-summary')
	const firstNow = (await captions(frame))[0]
	await makeLive(frame, firstNow)
	await page.route('**/api/method/sketch.api.delete_variant_option', (r) =>
		r.fulfill({ status: 417, contentType: 'application/json', body: JSON.stringify({ _server_messages: JSON.stringify([JSON.stringify({ message: 'Spend summary is busy.' })]) }) }),
	)
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	await page.locator('[data-sonner-toast]', { hasText: "Couldn't" }).first().waitFor({ timeout: 10000 })
	answer.refused = { toasts: await toasts(page), closed: await waitClosed(page) }
	await page.unroute('**/api/method/sketch.api.delete_variant_option')
	await page.route('**/api/method/sketch.api.delete_variant_option', (r) => r.abort('internetdisconnected'))
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	await page.locator('[data-sonner-toast]', { hasText: 'connection' }).first().waitFor({ timeout: 10000 })
	answer.offline = { toasts: await toasts(page), closed: await waitClosed(page) }
	await page.unroute('**/api/method/sketch.api.delete_variant_option')

	// Another write still saving: Make default is held on its way, and a confirmed delete says why nothing happened.
	let letGo
	const held = new Promise((r) => (letGo = r))
	await page.route('**/api/method/sketch.api.set_variant_default', async (r) => {
		await held
		await r.abort('internetdisconnected')
	})
	await makeLive(frame, (await captions(frame))[1])
	await menuOf(page, frame)
	await page.locator('[role="menuitem"]', { hasText: 'Make default' }).click()
	await page.locator('[role="menu"]').waitFor({ state: 'detached', timeout: 10000 })
	await sleep(300)
	await page.keyboard.press('Delete')
	await dialog(page).waitFor()
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	await page.locator('[data-sonner-toast]', { hasText: 'still saving' }).first().waitFor({ timeout: 10000 })
	answer.stillSaving = { toasts: await toasts(page), closed: await waitClosed(page) }
	letGo()
	await sleep(500)
	await page.unroute('**/api/method/sketch.api.set_variant_default')
	await context.close()

	// ---- Phone width: the menu path works
	{
		const { context, page } = await open(ownerSid, { width: 390, height: 844 })
		current = page
		const frame = await goto(page, 'set:many/grid')
		await makeLive(frame, 'Option 1')
		answer.phoneMenu = await menuOf(page, frame)
		await page.screenshot({ path: `${shots}/phone-menu.png` })
		await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
		answer.phoneDialog = await dialogFacts(page)
		await page.screenshot({ path: `${shots}/phone-confirm.png` })
		await page.keyboard.press('Escape')
		await waitClosed(page)
		await context.close()
	}

	// ---------------------------------------------------------------- an editor, on their own variant
	{
		const { context, page } = await open(editorSid)
		current = page
		let frame = await goto(page, 'set:many/grid')
		frame = await tiles(page, 11)
		await makeLive(frame, 'Dense')
		const menu = await menuOf(page, frame)
		await closeMenu(page)
		await frame.locator('[data-live] [data-testid="plain"]').click()
		await page.keyboard.press('Delete')
		const facts = await dialogFacts(page)
		await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
		frame = await afterWrite(page, 10, 'Deleted Dense')
		const after = { toasts: await toasts(page), captions: await captions(frame) }
		await page.locator('[data-sonner-toast]', { hasText: 'Deleted Dense' }).locator('button', { hasText: 'Undo' }).click()
		frame = await afterWrite(page, 11, 'Restored Dense')
		answer.editorOwn = { menu, dialog: facts, ...after, undone: await toasts(page), capsBack: await captions(frame) }
		await context.close()
	}

	// ---------------------------------------------------------------- everyone else
	for (const [who, sid] of [
		['editor', editorSid],
		['reader', readerSid],
		['guest', ''],
	]) {
		const { context, page } = await open(sid)
		current = page
		const frame = await goto(page, 'set:many/grid')
		await makeLive(frame, 'Option 2')
		const menu = await menuOf(page, frame).catch(() => [])
		if (menu.length) await closeMenu(page).catch(() => {})
		await frame.locator('[data-live] [data-testid="plain"]').click().catch(() => {})
		answer[who] = { menu, key: await keyOpens(page, 'Delete') }
		await context.close()
	}
} catch (e) {
	// What was seen before it failed, so the Python side can say where.
	answer.fatal = String(e.stack ?? e).slice(0, 3000)
	await current?.screenshot({ path: `${shots}/failed.png` }).catch(() => {})
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
