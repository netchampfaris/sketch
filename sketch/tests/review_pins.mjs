// The owner's Viewer on a Team page after their agent pinned a review with add_notes (test_review_pins.py writes the
// Prototype, the review and an agent token, and makes the assertions on what this prints on stdout).
//
//   node review_pins.mjs <playwright entry> <host> <port> <sid> <viewer path> <agent token> [evidence dir]
//
// In order: the notes list opening on its own on the first load; its rows; each finding's box and what it is around;
// a row hovered, and its box deepened; the dialog's row clicked, its box moving from the Invite button onto the dialog's
// footer; the Demo state's row clicked, and its box landing; what get_annotations then says over MCP; a second review
// sent over MCP while the page is open, and the list opening on it; a reload, after which the list stays shut. With an
// evidence dir, screenshots at desktop and phone width, light and dark.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, viewerPath, token, evidence] = process.argv
const playwright = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const slug = viewerPath.split('/').pop()
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await playwright.chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function mcp(name, args) {
	const res = await fetch(`${ORIGIN}/mcp`, {
		method: 'POST',
		headers: { Host: host, 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
		body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }),
	})
	const body = await res.json()
	return body.result?.structuredContent ?? body
}

async function open(viewport, colorScheme = 'light') {
	const context = await browser.newContext({ viewport, colorScheme, deviceScaleFactor: evidence ? 2 : 1 })
	await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
	let frame = null
	for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
	if (!frame) throw new Error('the shell never framed the Prototype')
	await frame.getByText('Team members').waitFor({ timeout: BOOT_MS })
	return { context, page, frame }
}

const panel = (page) => page.locator('[data-notes-panel]')
async function listShown(page, ms = 8000) {
	return panel(page).waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
}
// Each row of the notes list as its words, one part per line.
async function rows(page) {
	return panel(page).locator('.group').evaluateAll((els) => els.map((el) => el.innerText.replace(/\s*\n\s*/g, ' | ').trim()))
}
const row = (page, title) => panel(page).locator('.group', { hasText: title })

// Every box on the page by its finding's number: its kind, its rect, its number chip's label, and the words of what
// is inside it (the frame's elements wholly within the box, outermost first).
async function boxes(page, frame) {
	const at = await page.locator('iframe').first().boundingBox()
	const list = await page.locator('[data-review-box]').evaluateAll((els) =>
		els.map((el) => {
			const r = el.getBoundingClientRect()
			return { id: el.getAttribute('data-review-box'), kind: el.getAttribute('data-review-kind'), x: r.x, y: r.y, w: r.width, h: r.height, strong: el.classList.contains('border-2') }
		}),
	)
	const chips = await page.locator('[data-review-chip]').evaluateAll((els) => els.map((el) => el.getAttribute('aria-label')))
	for (const [i, b] of list.entries()) {
		b.label = chips[i]
		b.inside = await frame.evaluate(
			([x, y, w, h]) =>
				[...document.body.querySelectorAll('h1,h2,h3,p,button,li,[id^="card-"]')]
					.filter((el) => {
						const r = el.getBoundingClientRect()
						return r.width && r.left >= x - 1 && r.top >= y - 1 && r.right <= x + w + 1 && r.bottom <= y + h + 1
					})
					.map((el) => el.id || el.textContent.trim().slice(0, 30)),
			[b.x - at.x, b.y - at.y, b.w, b.h],
		)
	}
	return Object.fromEntries(list.map((b) => [b.label?.split(':')[0], b]))
}
// The union of these elements' boxes, in the shell's coordinates.
async function unionOf(page, frame, selectors) {
	const at = await page.locator('iframe').first().boundingBox()
	return frame.evaluate(
		([sels, ax, ay]) => {
			const rs = sels.map((s) => document.querySelector(s).getBoundingClientRect())
			const x = Math.min(...rs.map((r) => r.left))
			const y = Math.min(...rs.map((r) => r.top))
			return { x: x + ax, y: y + ay, w: Math.max(...rs.map((r) => r.right)) - x, h: Math.max(...rs.map((r) => r.bottom)) - y }
		},
		[selectors, at.x, at.y],
	)
}
const shot = (page, name) => evidence && page.screenshot({ path: `${evidence}/review-${name}.png` })
// Wait for the shell's saves to land.
async function saved(page) {
	await sleep(1800)
	await panel(page).getByText('Saved').waitFor({ timeout: 8000 }).catch(() => {})
}

try {
	// ---- First load: the list opens by itself, in rank order, and each finding has its box ----------------------
	const { context, page, frame } = await open({ width: 1280, height: 800 })
	answer.autoOpened = await listShown(page)
	await sleep(1200)
	answer.rows = await rows(page)
	answer.boxes = await boxes(page, frame)
	answer.cards = await unionOf(page, frame, ['#card-asha', '#card-ben', '#card-chen'])
	answer.pins = await page.locator('[data-annotate-pin]').count()
	// A list row's circle holds its number alone, as the pin shows it when looked at.
	answer.rowSparkles = await panel(page).locator('.lucide-sparkles').count()
	await shot(page, 'desktop-light')

	// ---- A row hovered deepens its box ----------------------------------------------------------------------------
	await row(page, 'Cards repeat').hover()
	await sleep(300)
	answer.hovered = (await boxes(page, frame))['Review finding 1']?.strong ?? null
	await page.mouse.move(5, 5)

	// ---- The dialog's finding: its box on the Invite button, then on the footer once its row opens the dialog --------
	answer.beforeDialog = (await boxes(page, frame))['Review finding 3'] ?? null
	await row(page, 'Send invites').click()
	await frame.getByText('Add people').waitFor({ timeout: 8000 })
	await sleep(1200)
	answer.inDialog = (await boxes(page, frame))['Review finding 3'] ?? null
	answer.dialogRows = await rows(page).catch(() => [])
	await shot(page, 'dialog-desktop-light')
	await frame.getByRole('button', { name: 'Cancel' }).click()
	await sleep(1200)

	// ---- The Demo state's finding: its row switches the page to Pro, and its box lands ----------------------------
	if (!(await panel(page).isVisible())) await page.getByRole('button', { name: /notes?$/ }).first().click()
	await listShown(page)
	answer.beforeState = (await rows(page)).find((r) => r.includes('Seats'))
	await row(page, 'Seats').click()
	await frame.getByText('Seats: 12 of 20 used').waitFor({ timeout: 8000 }).catch(() => {})
	await sleep(1200)
	answer.inState = (await boxes(page, frame))['Review finding 4'] ?? null
	await saved(page)
	answer.readBack = (await mcp('get_annotations', { prototype: slug })).notes
		?.filter((n) => n.source === 'review')
		.map((n) => ({ title: n.title, placed: n.placed, placed_on: n.placed_on, around_on: n.around_on, inside: n.inside, reason: n.reason, reveal: (n.reveal ?? []).map((s) => s.kind) }))

	// ---- A new review while the page is open ------------------------------------------------------------------------
	await page.keyboard.press('Escape')
	await panel(page).waitFor({ state: 'hidden', timeout: 3000 }).catch(() => {})
	answer.closedBeforeLive = !(await panel(page).isVisible())
	answer.live = await mcp('add_notes', {
		prototype: slug,
		notes: [
			{ route: '/', file: 'src/pages/Team.vue', selector: '#team-title', title: 'Live: the title says too little', fix: 'Name the workspace in it' },
			{ route: '/', file: 'src/pages/Team.vue', text: 'Export list', title: 'Live: Export reads as primary', fix: 'Move it into the ⋯ menu' },
		],
	})
	answer.liveOpened = await listShown(page, 15000)
	await saved(page)
	answer.liveRows = await rows(page)
	// The new review's page loads again: its boxes come once it has drawn.
	await page.locator('[data-review-box]').nth(1).waitFor({ timeout: 15000 }).catch(() => {})
	const now = page.frames().find((x) => x.url().includes('frame=1'))
	answer.liveBoxes = Object.keys(await boxes(page, now)).sort()

	// ---- A reload: the list has opened on this review once, so it stays shut ----------------------------------------
	await page.reload({ waitUntil: 'load' })
	await page.frames().find((x) => x.url().includes('frame=1'))?.getByText('Team members').waitFor({ timeout: BOOT_MS })
	answer.reopened = await listShown(page, 3000)

	// ---- Hover opens a pin's box: the person's own note, then a review's finding -------------------------------------
	const live = page.frames().find((x) => x.url().includes('frame=1'))
	const notePop = page.locator('[data-note-popover]')
	const typingHere = () => page.evaluate(() => document.activeElement?.tagName === 'TEXTAREA')
	await page.keyboard.press('n')
	await live.getByText('Everyone who can open this workspace.').click()
	await notePop.locator('textarea').fill('Make the intro shorter')
	await page.keyboard.press('Enter')
	await notePop.waitFor({ state: 'hidden', timeout: 3000 }).catch(() => {})
	await page.keyboard.press('Escape')
	await page.mouse.move(640, 700)
	await sleep(400)
	const ownPin = page.locator('button[data-annotate-pin][aria-label$=": Make the intro shorter"]')
	await ownPin.hover()
	answer.ownPeekEarly = await notePop.isVisible()
	await sleep(400)
	answer.ownPeek = { open: await notePop.isVisible(), words: await notePop.locator('textarea').inputValue().catch(() => ''), focused: await typingHere() }
	await shot(page, 'note-hover-desktop-light')
	await page.mouse.move(640, 700)
	await sleep(500)
	answer.ownPeekClosed = !(await notePop.isVisible())

	const reviewPin = page.locator('[data-review-chip]').nth(1)
	answer.restingPin = { label: await reviewPin.getAttribute('aria-label'), text: (await reviewPin.innerText()).trim() }
	await reviewPin.hover()
	await sleep(400)
	answer.reviewPeek = { open: await notePop.isVisible(), text: (await reviewPin.innerText()).trim(), says: (await notePop.innerText().catch(() => '')).replace(/\s+/g, ' ') }
	// The box it opens sits beside the finding's dashed box, never over it.
	answer.reviewPeekBeside = { pop: await notePop.boundingBox(), box: await page.locator('[data-review-box]').nth(1).boundingBox() }
	await shot(page, 'review-pin-hover-desktop-light')
	// Into the box: it stays.
	const pop = await notePop.boundingBox()
	await page.mouse.move(pop.x + pop.width / 2, pop.y + 20, { steps: 4 })
	await sleep(500)
	answer.peekStaysInBox = await notePop.isVisible()
	await page.mouse.move(640, 700)
	await sleep(500)
	answer.reviewPeekClosed = !(await notePop.isVisible())
	// A click holds it open after the pointer leaves.
	await reviewPin.click()
	await page.mouse.move(640, 700)
	await sleep(500)
	answer.clickHolds = await notePop.isVisible()
	await page.keyboard.press('Escape')
	await context.close()

	// ---- A comment pin, on a fresh page (the Demo is back on Free, where the thread was made): hovering opens the -------
	// ---- thread without reading it; a click reads it -------------------------------------------------------------------
	{
		const { context, page } = await open({ width: 1280, height: 800 })
		const seen = []
		page.on('request', (r) => r.url().includes('seen_mark') && seen.push(r.postData() ?? ''))
		if (await listShown(page, 3000)) await page.keyboard.press('Escape')
		await page.keyboard.press('c')
		const threadPin = page.locator('button[data-comment-pin]').first()
		await threadPin.waitFor({ timeout: 8000 })
		await page.mouse.move(640, 700)
		await sleep(300)
		await threadPin.hover()
		await sleep(600)
		const commentPop = page.locator('[data-comment-popover]')
		answer.threadPeek = { open: await commentPop.isVisible(), seen: seen.length }
		await page.mouse.move(640, 700)
		await sleep(800)
		answer.threadPeekClosed = { open: await commentPop.isVisible(), seen: seen.length }
		await threadPin.click()
		await sleep(1200)
		answer.threadClick = { open: await commentPop.isVisible(), seen: seen.length }
		await context.close()
	}

	// ---- Evidence: phone width, and dark -----------------------------------------------------------------------------
	if (evidence) {
		// Each screenshot starts from a fresh review, so the list opens on it as on a first load.
		for (const [name, viewport, scheme] of [
			['desktop-dark', { width: 1280, height: 800 }, 'dark'],
			['phone-light', { width: 390, height: 844 }, 'light'],
			['phone-dark', { width: 390, height: 844 }, 'dark'],
		]) {
			await mcp('add_notes', JSON.parse(process.env.REVIEW_NOTES))
			const o = await open(viewport, scheme)
			await listShown(o.page)
			await sleep(1200)
			await shot(o.page, name)
			await o.page.keyboard.press('Escape')
			await sleep(300)
			await shot(o.page, `${name}-boxes`)
			await o.context.close()
		}
	}
} catch (e) {
	answer.errors.push(String(e?.stack ?? e).slice(0, 1200))
} finally {
	await browser.close()
}
process.stdout.write(JSON.stringify(answer))
