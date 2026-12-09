// Branches on the canvas, in a real browser. `test_canvas_branches.py` writes the Prototype, reads the JSON this prints
// on stdout and makes the assertions.
//
//   node canvas_branches.mjs <playwright entry> <host> <port> <viewer path> <slug> <owner sid> <reader sid> <shots dir>
//
// Each view is measured on screen: the connectors, what they might cross, the gaps at their ends, their stroke, and
// whether a label runs into the next tile's number. The owner then asks to delete parents, deletes one and undoes it.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, slug, ownerSid, readerSid, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const SETTLE_MS = 700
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
	return { context, page }
}

async function frameOf(page) {
	const deadline = Date.now() + BOOT_MS
	while (Date.now() < deadline) {
		const f = page.frames().find((x) => x.url().includes('frame=1') && !x.isDetached())
		if (f && (await f.evaluate(() => document.readyState).catch(() => ''))) return f
		await sleep(200)
	}
	throw new Error('the shell never framed the Prototype')
}

// The frame once every tile is laid out and the drawing has settled. Tiles far out of view are drawn only as the view
// comes near them (a tree opened at half size, a tall flat set), so it waits until no more are being drawn.
async function tiles(page, n) {
	const frame = await frameOf(page)
	await frame.waitForFunction(
		(n) => document.querySelectorAll('[data-tile-id]').length >= n && document.querySelectorAll('[data-tile-id] [data-tile-drawing]').length >= 1,
		n,
		{ timeout: BOOT_MS },
	)
	const drawn = () => frame.evaluate(() => document.querySelectorAll('[data-tile-id] [data-tile-drawing]').length)
	let last = -1
	for (let still = 0, t = Date.now(); still < 4 && Date.now() - t < 30000; ) {
		await sleep(400)
		const now = await drawn()
		still = now === last ? still + 1 : 0
		last = now
	}
	await sleep(SETTLE_MS)
	return frame
}
async function goto(page, view, n) {
	const url = `${ORIGIN}${viewerPath}#/?canvas=${view}`
	if (page.url() === url) await page.reload({ waitUntil: 'load', timeout: BOOT_MS })
	else await page.goto(url, { waitUntil: 'load', timeout: BOOT_MS })
	return tiles(page, n)
}

// Everything measured on screen, in CSS px of the frame.
const measure = (frame) =>
	frame.evaluate(() => {
		const caption = (el) => el.querySelector('[data-tile-row="1"] span.truncate')?.textContent.trim() ?? ''
		const name = (row) => row.querySelector('span.truncate')
		const box = (row) => name(row)?.parentElement
		const onLine = (c, row) => c.getBoundingClientRect().top < box(row).getBoundingClientRect().bottom - 1
		const shown = (row) => [
			...[...row.children].filter((c) => getComputedStyle(c).position !== 'absolute' && c !== box(row)),
			...[...box(row).children].filter((c) => onLine(c, row)),
		]
		const badgesOf = (row) => [...box(row).children].filter((c) => c !== name(row)).map((c) => ({ label: c.textContent.trim(), shown: onLine(c, row) }))
		// The name shows whole, or at least its first four letters and the ellipsis (in layout px, before the label's scale).
		const fourLetters = (row) => {
			const el = name(row)
			if (el.scrollWidth <= el.clientWidth) return true
			const probe = el.cloneNode()
			probe.textContent = `${el.textContent.trim().slice(0, 4)}…`
			Object.assign(probe.style, { position: 'absolute', visibility: 'hidden', flex: 'none', maxWidth: 'none', width: 'auto' })
			box(row).append(probe)
			const need = probe.getBoundingClientRect().width
			probe.remove()
			return el.getBoundingClientRect().width + 0.5 >= need
		}
		const tiles = [...document.querySelectorAll('[data-tile-id]')].map((el) => {
			const author = el.querySelector('[data-tile-row="2"] > span')
			const row = el.querySelector('[data-tile-row="1"]')
			return {
				id: el.dataset.tileId,
				caption: caption(el),
				n: Number(row.querySelector('span.tabular-nums')?.textContent ?? 0),
				card: el.querySelector('[data-tile]').getBoundingClientRect(),
				row: row.getBoundingClientRect(),
				// What the row shows: the number, the name and the badges still on its one line, not the ⋯ (absolute, at the
				// tile's edge) and not a badge that had no room (wrapped onto the hidden line).
				ink: shown(row).map((c) => c.getBoundingClientRect()),
				badges: badgesOf(row),
				fourLetters: fourLetters(row),
				author: author?.getBoundingClientRect() ?? null,
				numColor: row.querySelector('span.tabular-nums') ? getComputedStyle(row.querySelector('span.tabular-nums')).color : '',
			}
		})
		const byId = new Map(tiles.map((t) => [t.id, t]))
		const paths = [...document.querySelectorAll('[data-canvas-lines] path')]
		const inside = (p, r) => p.x > r.left + 0.5 && p.x < r.right - 0.5 && p.y > r.top + 0.5 && p.y < r.bottom - 0.5
		const crossings = []
		const gaps = []
		for (const path of paths) {
			const m = path.getScreenCTM()
			const at = (t) => new DOMPoint(path.getPointAtLength(t).x, path.getPointAtLength(t).y).matrixTransform(m)
			const len = path.getTotalLength()
			for (let t = 0; t <= len; t += Math.max(1, len / 400)) {
				const p = at(t)
				for (const tile of tiles) {
					for (const [what, r] of [['tile', tile.card], ['label', tile.row], ['author', tile.author]])
						if (r && inside(p, r)) crossings.push({ line: path.dataset.child, [what]: tile.caption })
				}
			}
			const parent = byId.get(path.dataset.parent)
			const child = byId.get(path.dataset.child)
			const start = at(0)
			const end = at(len)
			gaps.push({
				child: child.caption,
				start: Math.round((start.y - (parent.author?.bottom ?? parent.card.bottom)) * 10) / 10,
				end: Math.round((child.row.top - end.y) * 10) / 10,
			})
		}
		// Lines of different families never touch: one family's across never meets another's drop or across.
		const samples = paths.map((path) => {
			const m = path.getScreenCTM()
			const len = path.getTotalLength()
			const pts = []
			for (let t = 0; t <= len; t += 2) pts.push(new DOMPoint(path.getPointAtLength(t).x, path.getPointAtLength(t).y).matrixTransform(m))
			return pts
		})
		const lineTouches = []
		for (let a = 0; a < paths.length; a++)
			for (let b = a + 1; b < paths.length; b++) {
				if (paths[a].dataset.parent === paths[b].dataset.parent) continue
				const hit = samples[a].some((p) => samples[b].some((q) => Math.abs(p.x - q.x) < 2 && Math.abs(p.y - q.y) < 2))
				if (hit) lineTouches.push([byId.get(paths[a].dataset.child).caption, byId.get(paths[b].dataset.child).caption])
			}
		// A label must end before the next tile's number on its row.
		const labelClashes = []
		const rows = new Map()
		for (const t of tiles) rows.set(Math.round(t.row.top), [...(rows.get(Math.round(t.row.top)) ?? []), t])
		for (const row of rows.values()) {
			row.sort((a, b) => a.card.left - b.card.left)
			for (let i = 1; i < row.length; i++) {
				const right = Math.max(...row[i - 1].ink.map((r) => r.right))
				const next = row[i].ink[0]?.left ?? row[i].card.left
				if (right > next) labelClashes.push([row[i - 1].caption, row[i].caption])
			}
		}
		const first = paths[0]
		return {
			svg: !!document.querySelector('[data-canvas-lines]'),
			lines: paths.length,
			pairs: paths.map((p) => [byId.get(p.dataset.child).caption, byId.get(p.dataset.parent).caption]),
			lit: paths.filter((p) => p.hasAttribute('data-lit')).map((p) => [byId.get(p.dataset.child).caption, byId.get(p.dataset.parent).caption]),
			numbers: tiles.map((t) => t.n).sort((a, b) => a - b),
			crossings: crossings.slice(0, 20),
			gaps,
			labelClashes,
			lineTouches,
			labels: Object.fromEntries(tiles.map((t) => [t.caption, { fourLetters: t.fourLetters, badges: t.badges }])),
			// Where each card is on screen, its number, and its number's colour.
			boxes: Object.fromEntries(
				tiles.map((t) => [
					t.caption,
					{ x: t.card.left, y: t.card.top, r: t.card.right, b: t.card.bottom, top: t.row.top, n: t.n, color: t.numColor },
				]),
			),
			zoom: Number.parseFloat([...document.querySelectorAll('button.tabular-nums')].map((b) => b.textContent.trim()).find((t) => /^\d+%$/.test(t)) ?? 'NaN'),
			window: { w: innerWidth, h: innerHeight },
			// The canvas's pan and zoom, from the transform it draws the world with.
			view: (() => {
				const el = [...document.querySelectorAll('[style*="scale("]')].find((e) => /translate\(/.test(e.style.transform))
				const m = el?.style.transform.match(/translate\(([-\d.]+)px, ([-\d.]+)px\) scale\(([\d.]+)\)/)
				return m ? { x: Number(m[1]), y: Number(m[2]), z: Number(m[3]) } : null
			})(),
			stroke: first ? [first.getAttribute('stroke-width'), first.getAttribute('vector-effect')] : [],
		}
	})

// What sits over a tile's name row (its number, name and badges) as the canvas opens: the shell's chrome (the toolbar,
// the panel) or the frame's own (the title and zoom pills). A point off the window is not covered, only out of view.
async function covered(page, frame) {
	const at = await page.evaluate(() => {
		const r = document.querySelector('iframe').getBoundingClientRect()
		return { x: r.left, y: r.top, panel: innerWidth < 640 ? innerWidth : innerWidth - 312 }
	})
	const pts = await frame.evaluate(() =>
		[...document.querySelectorAll('[data-tile-id]')].flatMap((el) => {
			const row = el.querySelector('[data-tile-row="1"]')
			const caption = row.querySelector('span.truncate')?.textContent.trim() ?? ''
			const line = row.querySelector('[data-tile-name]').parentElement.getBoundingClientRect().bottom - 1
			// The number, the name, and the badges still on the name's line (one with no room wraps out of sight).
			const ink = [...row.querySelectorAll('span.tabular-nums, [data-tile-name], [data-tile-name] ~ *')].filter((c) => c.getBoundingClientRect().top < line)
			return ink.flatMap((c) => {
				const r = c.getBoundingClientRect()
				if (!r.width || !r.height) return []
				const y = r.top + r.height / 2
				return [r.left + 1, r.left + r.width / 2, r.right - 1].map((x) => ({ id: el.dataset.tileId, caption, x, y }))
			})
		}).filter((p) => p.x >= 0 && p.y >= 0 && p.x <= innerWidth && p.y <= innerHeight),
	)
	const shell = await page.evaluate(
		([pts, at]) => pts.map((p) => {
			const e = document.elementFromPoint(p.x + at.x, p.y + at.y)
			if (!e || e.tagName === 'IFRAME') return ''
			return p.x + at.x >= at.panel ? 'panel' : 'toolbar'
		}),
		[pts, at],
	)
	const own = await frame.evaluate(
		(pts) => pts.map((p) => {
			const e = document.elementFromPoint(p.x, p.y)
			return e?.closest('[data-tile-id]')?.dataset.tileId === p.id ? '' : p.y < 60 ? 'title pill' : 'zoom pill'
		}),
		pts,
	)
	const out = new Map()
	pts.forEach((p, i) => {
		const by = shell[i] || own[i]
		if (by) out.set(`${p.caption}|${by}`, { caption: p.caption, by })
	})
	return [...out.values()]
}
const opening = async (page, frame) => ({ ...(await measure(frame)), covered: await covered(page, frame) })

async function makeLive(frame, caption) {
	const tile = frame.locator('[data-tile-id]').filter({ has: frame.locator('[data-tile-row="1"] span.truncate', { hasText: new RegExp(`^${caption}$`) }) })
	// A tree opened at half size can leave the tile out of view, or under the panel: pan it into the room.
	for (let i = 0; i < 4; i++) {
		const box = await tile.locator('[data-tile]').boundingBox()
		const size = await frame.evaluate(() => ({ w: innerWidth, h: innerHeight }))
		const room = { r: size.w - (size.w < 640 ? 0 : 312), b: size.h - 64 }
		if (box && box.x >= 0 && box.y >= 60 && box.x + box.width <= room.r && box.y + box.height <= room.b) break
		await frame.page().mouse.move(room.r / 2, size.h / 2)
		await frame.page().mouse.wheel(box.x + box.width / 2 - room.r / 2, box.y + box.height / 2 - size.h / 2)
		await sleep(400)
	}
	await tile.locator('[data-tile]').click()
	await frame.locator('[data-live]').waitFor({ state: 'attached', timeout: BOOT_MS })
	await sleep(SETTLE_MS)
}

const dialog = (page) => page.locator('[role="dialog"]')
// Delete variant from the live tile's ⋯ menu: what the confirm says.
async function askDelete(page, frame, caption) {
	await makeLive(frame, caption)
	await frame.locator('[aria-label="Actions for this variant"]').click()
	await page.locator('[role="menu"]').waitFor({ timeout: 10000 })
	await sleep(400)
	await page.locator('[role="menuitem"]', { hasText: 'Delete variant' }).click()
	await dialog(page).waitFor({ timeout: 10000 })
	await sleep(300)
	return dialog(page).evaluate((el) => ({
		message: el.querySelector('p')?.textContent.trim() ?? '',
		branchLine: el.querySelector('[data-branch-line]')?.textContent.trim() ?? '',
		// What a screen reader reads after the title: the element aria-describedby names.
		described: document.getElementById(el.getAttribute('aria-describedby') ?? '')?.textContent.replace(/\s+/g, ' ').trim() ?? '',
	}))
}
async function cancel(page) {
	await page.keyboard.press('Escape')
	await dialog(page).waitFor({ state: 'detached', timeout: 10000 })
}

async function source(page, path = HOME) {
	const r = await page.request.get(`${ORIGIN}/api/method/sketch.api.read_prototype_file?slug=${slug}&path=${encodeURIComponent(path)}`)
	return (await r.json()).message?.content ?? ''
}
async function afterWrite(page, n, said) {
	await page.locator('[data-sonner-toast]', { hasText: said }).first().waitFor({ timeout: 20000 })
	await sleep(1500)
	return tiles(page, n)
}

let current = null
try {
	// ---------------------------------------------------------------- the owner, desktop
	const { context, page } = await open(ownerSid)
	current = page
	let frame = await goto(page, 'set:home/deal-card', 10)
	answer.desktop = await opening(page, frame)
	await page.screenshot({ path: `${shots}/desktop-tree.png` })

	// Zoom in and out: the ends follow the zoom, the strokes stay thin.
	await frame.locator('body').press('+')
	await frame.locator('body').press('+')
	await sleep(SETTLE_MS)
	answer.zoomedIn = await measure(frame)
	await page.screenshot({ path: `${shots}/desktop-zoomed-in.png` })
	for (let i = 0; i < 4; i++) await frame.locator('body').press('-')
	await sleep(SETTLE_MS)
	answer.zoomedOut = await measure(frame)
	await page.screenshot({ path: `${shots}/desktop-zoomed-out.png` })

	// The live tile lights its path to the top.
	frame = await goto(page, 'set:home/deal-card', 10)
	await makeLive(frame, 'Stage colour')
	answer.litView = await measure(frame)
	answer.lit = answer.litView.lit
	await page.screenshot({ path: `${shots}/desktop-lit.png` })

	// Clicking a tile with New takes its badge away at once.
	await makeLive(frame, 'Value first')
	answer.clickedNew = (await measure(frame)).labels['Value first'].badges

	// Delete asks, and says where the branches go.
	answer.askParent = await askDelete(page, frame, 'With avatars')
	await page.screenshot({ path: `${shots}/confirm-branches.png` })
	await cancel(page)
	answer.askOne = await askDelete(page, frame, 'Timeline')
	await cancel(page)
	answer.askLeaf = await askDelete(page, frame, 'Detailed')
	await cancel(page)

	// Delete the parent: its branches move up, and Undo puts the file back.
	await askDelete(page, frame, 'With avatars')
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 9, 'Deleted With avatars')
	answer.deleted = { ...(await measure(frame)), source: await source(page) }
	await page.screenshot({ path: `${shots}/deleted.png` })
	await page.locator('[data-sonner-toast]', { hasText: 'Deleted With avatars' }).locator('button', { hasText: 'Undo' }).click()
	frame = await afterWrite(page, 10, 'Restored With avatars')
	answer.undone = { ...(await measure(frame)), source: await source(page) }

	// Delete a top-level parent: a branch with branches of its own becomes a parent, one with none joins the rest.
	await askDelete(page, frame, 'Compact')
	await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
	frame = await afterWrite(page, 9, 'Deleted Compact')
	answer.deletedTop = await measure(frame)
	await page.screenshot({ path: `${shots}/deleted-top.png` })
	await page.locator('[data-sonner-toast]', { hasText: 'Deleted Compact' }).locator('button', { hasText: 'Undo' }).click()
	frame = await afterWrite(page, 10, 'Restored Compact')
	answer.undoneTop = { ...(await measure(frame)), source: await source(page) }
	// Three reloads of the frame later, in the same visit, the tile clicked before them still has no New.
	answer.newAfterReload = answer.undoneTop.labels['Value first'].badges

	// The story: no branches, then option 3's takes, then option 8's and an unrelated 14.
	const sets = { story1: ['set:story1/story-1', 10], story2: ['set:story2/story-2', 13], story3: ['set:story3/story-3', 16], small: ['set:small/pair', 3], tall: ['set:tall/tall', 12] }
	for (const [key, [view, n]] of Object.entries(sets)) {
		frame = await goto(page, view, n)
		answer[key] = await opening(page, frame)
		await page.screenshot({ path: `${shots}/${key}.png` })
	}

	// Many items, and a set with no branches.
	frame = await goto(page, 'set:many/grid', 20)
	answer.many = await opening(page, frame)
	await page.screenshot({ path: `${shots}/many.png` })
	frame = await goto(page, 'set:flat/layout', 5)
	answer.flat = await opening(page, frame)
	await page.screenshot({ path: `${shots}/flat.png` })
	// A flat set too: the clicked tile's New goes, the other keeps its own.
	await makeLive(frame, 'Tight')
	answer.flatClicked = (await measure(frame)).labels
	await context.close()

	// ---------------------------------------------------------------- phone width
	{
		const { context, page } = await open(ownerSid, { width: 390, height: 844 })
		current = page
		let frame = await goto(page, 'set:home/deal-card', 10)
		answer.phone = await opening(page, frame)
		await page.screenshot({ path: `${shots}/phone-tree.png` })
		// The live tile's ⋯ takes room from the name, not the name's four letters.
		await makeLive(frame, 'Compact')
		answer.phoneLive = await measure(frame)
		await page.screenshot({ path: `${shots}/phone-live.png` })
		// Zoomed in, there is room again: the badges are back.
		for (let i = 0; i < 5; i++) await frame.locator('body').press('+')
		await sleep(SETTLE_MS)
		answer.phoneZoomedIn = await measure(frame)
		await page.screenshot({ path: `${shots}/phone-zoomed-in.png` })
		frame = await goto(page, 'set:story3/story-3', 16)
		answer.phoneStory3 = await opening(page, frame)
		await page.screenshot({ path: `${shots}/phone-story3.png` })
		frame = await goto(page, 'set:story2/story-2', 13)
		answer.phoneStory2 = await opening(page, frame)
		frame = await goto(page, 'set:tall/tall', 12)
		answer.phoneTall = await opening(page, frame)
		await page.screenshot({ path: `${shots}/phone-tall.png` })
		frame = await goto(page, 'set:many/grid', 20)
		answer.phoneMany = await opening(page, frame)
		await page.screenshot({ path: `${shots}/phone-many.png` })
		await context.close()
	}

	// ---------------------------------------------------------------- a reader
	{
		const { context, page } = await open(readerSid)
		current = page
		const frame = await goto(page, 'set:home/deal-card', 10)
		answer.reader = await measure(frame)
		await context.close()
	}
} catch (e) {
	answer.fatal = String(e.stack ?? e).slice(0, 3000)
	await current?.screenshot({ path: `${shots}/failed.png` }).catch(() => {})
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
