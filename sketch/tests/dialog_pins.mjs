// The owner's Viewer on a Projects page whose "New project" dialog opens by plain state (sketch/tests/dialog_tree.py).
// `test_dialog_pins.py` writes the Prototypes and their seeded notes, reads the JSON this prints on stdout and makes the
// assertions.
//
//   node dialog_pins.mjs <playwright entry> <host> <port> <sid> <plain viewer> <wired viewer> <phase> <browser> <twin path> [evidence dir]
//
// <browser> is chromium or webkit. When WebKit is not installed the run prints only `{"skip": <why>}`.
// Phase `make`: on the plain page, where each pin sits with the dialog closed, on the Shared tab and with the dialog
// open; then two notes are left in the open dialog, it is closed with Cancel, and the marker on New project is
// reported and clicked. On the wired page, one note is left in the dialog and its pin is reported once it closes.
// Phase `scale`: the wired page again, now with many notes in its dialog: its one marker, and a click on it.
// Phase `behind-make`, on the page given as <plain viewer> (one with a Filters section): a note on a card, two in the
// Filters section, which is then shut, and one in the dialog. Phase `behind`, after the test adds a comment on the
// card and one in the dialog: where every pin and marker sits with the dialog shut, open, and shut again; then Escape
// after the toolbar is closed with X, and the markers' colour once Copy prompt sends every note.
// Phase `opener`, on a plain page with no notes: the dialog opened by a real click, two notes left in it, then closed;
// the pins on the page and the notes list. Safari never focuses a button it clicks, so this one runs in WebKit too.
// Phase `twins-make`, on a page whose one component writes a Delete and a Rename dialog alike (dialog_tree.py twins): a
// note on Delete's Cancel. Phase `twins`: the pins with Rename open, then with Delete open again, its Cancel moved, and
// what the note's saved path (<twin path>, empty in other phases) finds there. Phase `field`, on the same page: words
// typed into its password field around a press of Show and of Copy, which prevent their press to keep focus there.
// Phase `typed`, on the same page: a note in Delete's dialog, words typed into the password field, then the note's
// pin pressed to open the dialog again, a second note left there and the dialog closed: the pins and the notes list.
// Phase `follow-make`, on the same page: a note on Follow. Phase `follow`: its pins as Follow's words change and back.
// Each pin is reported with the words of the element under its tip, in the frame.
import { existsSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, plainPath, wiredPath, phase, browserName, twinPath, evidence] = process.argv
const playwright = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

if (browserName === 'webkit' && !existsSync(playwright.webkit.executablePath())) {
	process.stdout.write(JSON.stringify({ skip: `Playwright's WebKit is not installed (${playwright.webkit.executablePath()})` }))
	process.exit(0)
}
// WebKit has no host resolver rules: a *.localhost name already resolves to this machine there.
const browser = browserName === 'webkit' ? await playwright.webkit.launch() : await playwright.chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: evidence ? 2 : 1 })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
// Copy prompt's clipboard, which a headless page may refuse: it takes the text, so the notes count as sent.
await context.addInitScript(() => {
	if (window.top !== window) return
	Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => void (window.__copied = t) } })
})

try {
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	const shot = (name) => evidence && page.screenshot({ path: `${evidence}/dialog-${name}.png` })
	let frame = null
	let iframe = null

	async function boot(path) {
		await page.goto(`${ORIGIN}${path}#/`, { waitUntil: 'load', timeout: BOOT_MS })
		frame = null
		for (const deadline = Date.now() + BOOT_MS; !frame && Date.now() < deadline; await sleep(100)) frame = page.frames().find((x) => x.url().includes('frame=1'))
		if (!frame) throw new Error('the shell never framed the Prototype')
		await frame.getByText('Onboarding revamp').waitFor({ timeout: BOOT_MS })
		iframe = await page.locator('iframe').first().boundingBox()
		await sleep(400)
	}

	// ---- The toolbar ----------------------------------------------------------------------------
	const bar = page.getByRole('toolbar', { name: 'Annotate' })
	async function tool() {
		if (!(await bar.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Annotate' }).first().click()
		await bar.getByText('Note', { exact: true }).first().click()
		await sleep(700)
	}
	async function toolOff() {
		if (await bar.isVisible().catch(() => false)) await bar.getByRole('button', { name: 'Close toolbar' }).click()
		await sleep(300)
	}

	// ---- The page ---------------------------------------------------------------------------------
	const dialog = () => frame.getByRole('dialog')
	async function openDialog() {
		await toolOff()
		await frame.getByRole('button', { name: 'New project' }).click()
		await frame.getByText('Pick how you want to start').waitFor()
		await sleep(400)
	}
	async function cancel() {
		await toolOff()
		await dialog().getByRole('button', { name: 'Cancel' }).click()
		await dialog().waitFor({ state: 'detached', timeout: 5000 }).catch(() => {})
		await sleep(900)
	}
	// A twin dialog, opened by its button on the page (the first of that name: the dialog's own comes after it).
	async function openTwin(name, words) {
		await toolOff()
		await frame.getByRole('button', { name, exact: true }).first().click()
		await dialog().getByText(words).waitFor()
		await sleep(400)
	}
	// The open dialog's Cancel, in the frame's coordinates.
	const cancelBox = () => dialog().getByRole('button', { name: 'Cancel' }).evaluate((el) => {
		const r = el.getBoundingClientRect()
		return { x: r.left, y: r.top, w: r.width, h: r.height }
	})
	async function tab(name) {
		await toolOff()
		await frame.getByRole('button', { name, exact: true }).click()
		await sleep(300)
	}

	// The New project button and its label's words, in the shell's coordinates.
	async function opener() {
		const b = frame.getByRole('button', { name: 'New project' }).first()
		if (!(await b.isVisible().catch(() => false))) return null
		const [btn, label] = await b.evaluate((el) => {
			const r = document.createRange()
			const t = [...el.querySelectorAll('*'), el].flatMap((e) => [...e.childNodes]).find((n) => n.nodeType === 3 && n.textContent.trim())
			r.selectNodeContents(t)
			const box = (q) => ({ x: q.left, y: q.top, r: q.right, b: q.bottom })
			return [box(el.getBoundingClientRect()), box(r.getBoundingClientRect())]
		})
		const shift = (q) => ({ x: q.x + iframe.x, y: q.y + iframe.y, r: q.r + iframe.x, b: q.b + iframe.y })
		return { btn: shift(btn), label: shift(label) }
	}
	const meets = (a, b) => a.x < b.r && b.x < a.r && a.y < b.b && b.y < a.b
	// Every pin and marker the shell draws, and the words under its tip in the frame. Against the New project button:
	// `corner` when a pin's tip is at its top-right corner, or a pill is on or beside that corner; `coversLabel` when it hides any
	// of the button's words.
	async function pins() {
		const all = await page.locator('button[data-annotate-pin]').evaluateAll((bs) =>
			bs.map((b) => {
				const r = b.getBoundingClientRect()
				return { label: b.getAttribute('aria-label') ?? b.textContent.trim(), x: parseFloat(b.style.left), y: parseFloat(b.style.top), faded: b.classList.contains('opacity-50'), pile: b.hasAttribute('data-annotate-pile'), box: { x: r.left, y: r.top, r: r.right, b: r.bottom } }
			}),
		)
		const o = await opener()
		for (const p of all) {
			if (!o || (!p.faded && !p.pile)) continue
			const c = { x: o.btn.r, y: o.btn.y }
			// Within a few px of it: a pill pushed off the corner by the window's edge sits just above or below the button.
			const near = 6
			p.corner = p.pile ? p.box.x - near < c.x && p.box.r + near > c.x && p.box.y - near < c.y && p.box.b + near > c.y : Math.abs(p.x - c.x) <= near && Math.abs(p.y - c.y) <= near
			p.coversLabel = meets(p.box, o.label)
		}
		const under = await frame.evaluate(
			(points) =>
				points.map(([x, y]) => {
					const e = document.elementFromPoint(x, y + 2)
					return e ? (e.innerText || e.tagName).replace(/\s+/g, ' ').trim().slice(0, 60) : null
				}),
			all.map((p) => [p.x - iframe.x, p.y - iframe.y]),
		)
		return all.map((p, i) => ({ label: p.label, faded: p.faded, pile: p.pile, on: under[i], ...(p.corner === undefined ? {} : { corner: p.corner, coversLabel: p.coversLabel }) }))
	}
	// Every pin and marker by its label, where it sits; for the `behind` phase, which compares spots.
	const spots = () =>
		page.locator('button[data-annotate-pin]').evaluateAll((bs) =>
			Object.fromEntries(bs.map((b) => [b.getAttribute('aria-label') ?? b.textContent.trim(), { x: b.style.left, y: b.style.top, faded: b.classList.contains('opacity-50') }])),
		)
	async function commentTool() {
		if (!(await bar.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Annotate' }).first().click()
		await bar.getByText('Comment', { exact: true }).first().click()
		await sleep(700)
	}
	async function filters() {
		await toolOff()
		await frame.getByRole('button', { name: 'Filters' }).click()
		await sleep(400)
	}
	async function listText() {
		await page.locator('[data-notes-trigger]').first().click()
		await page.locator('[data-notes-panel]').waitFor()
		await sleep(300)
		const text = (await page.locator('[data-notes-panel]').innerText()).replace(/\s*\n\s*/g, ' | ')
		await shot(`list-${Object.keys(answer).length}`)
		await page.locator('[data-notes-trigger]').first().click()
		await sleep(300)
		return text
	}
	async function leave(loc, words) {
		await tool()
		const r = await loc.first().boundingBox()
		const at = { x: r.x + Math.min(20, r.width / 2), y: r.y + r.height / 2 }
		await page.mouse.move(at.x, at.y)
		await sleep(150)
		await page.mouse.click(at.x, at.y)
		const box = page.getByPlaceholder('What should change?').first()
		await box.waitFor({ timeout: 5000 })
		await box.fill(words)
		await box.press('Enter')
		await page.getByLabel(new RegExp(`^Note \\d+: ${words}$`)).first().waitFor({ timeout: 10000 })
		await sleep(600)
	}

	if (phase === 'make') {
		// The plain page: the seeded notes, all in the closed dialog.
		await boot(plainPath)
		await tool()
		answer.closed = await pins()
		answer.list = await listText()
		// A row not on screen is not a button: clicking it does nothing.
		await page.locator('[data-notes-trigger]').first().click()
		const row = page.locator('[data-notes-panel] [tabindex="0"]', { hasText: 'old help' }).first()
		const look = await row.evaluate((el) => ({ cursor: getComputedStyle(el).cursor, role: el.getAttribute('role') }))
		await row.click()
		await sleep(1800)
		answer.goneRow = { ...look, listOpen: await page.locator('[data-notes-panel]').isVisible(), dialog: await dialog().count() }
		await page.locator('[data-notes-trigger]').first().click()
		await sleep(300)
		await shot('closed-old')
		await tab('Shared')
		await tool()
		answer.shared = await pins()
		await tab('My projects')
		await openDialog()
		await tool()
		answer.open = await pins()

		// Two notes left in the open dialog, then Cancel: their marker on the button that opened it.
		await leave(dialog().getByText('Pick how you want to start'), 'new help')
		await leave(dialog().getByRole('button', { name: 'Import from a file' }), 'new option')
		await cancel()
		await tool()
		answer.marker = await pins()
		answer.markerList = await listText()
		await shot('marker')
		await tab('Shared')
		await tool()
		answer.markerShared = await pins()
		await tab('My projects')
		await tool()
		await page.locator('button[data-annotate-pile]').first().click()
		await sleep(1500)
		answer.markerOpened = { dialog: await dialog().count(), pins: await pins() }
		await shot('marker-opened')
		await cancel()

		// The wired page: one note in its dialog sits as its own faded pin on the trigger once it closes.
		await boot(wiredPath)
		await openDialog()
		await leave(dialog().getByText('Pick how you want to start'), 'wired help')
		await cancel()
		await tool()
		answer.wired = await pins()

		// Clicks outside the list and the box, on the plain page with its dialog open and Note on: the first one only
		// closes what is open, places nothing, and the next one works as normal.
		await boot(plainPath)
		await openDialog()
		await tool()
		const box = () => page.locator('[data-note-popover] textarea').first()
		const count = () => page.locator('[data-notes-trigger]').first().innerText()
		const state = async () => ({
			list: await page.locator('[data-notes-panel]').isVisible(),
			box: await box().isVisible().catch(() => false),
			text: (await box().isVisible().catch(() => false)) ? await box().inputValue() : null,
			count: await count(),
			dialog: await dialog().count(),
			kind: await dialog().getByRole('button', { name: 'Import from a file' }).getAttribute('class'),
		})
		async function clickOn(loc) {
			const r = await loc.first().boundingBox()
			await page.mouse.click(r.x + 12, r.y + r.height / 2)
			await sleep(800)
		}
		const pin = (words) => page.getByLabel(new RegExp(`^Note \\d+: ${words}$`)).first()
		const option = () => dialog().getByRole('button', { name: 'Import from a file' })
		answer.outside = { before: await state() }
		await page.locator('[data-notes-trigger]').first().click()
		await page.locator('[data-notes-panel]').waitFor()
		await sleep(300)
		answer.outside.listOpen = await state()
		await clickOn(option())
		answer.outside.afterList = await state()
		await clickOn(option())
		answer.outside.nextClick = await state()
		await clickOn(dialog().getByText('Pick how you want to start'))
		answer.outside.afterEmpty = await state()
		await pin('old heading').click()
		await sleep(700)
		answer.outside.pinBox = await state()
		await clickOn(option())
		answer.outside.afterPinBox = await state()
		await pin('old heading').click()
		await sleep(700)
		await pin('old option').click()
		await sleep(700)
		answer.outside.otherPin = await state()
		await page.keyboard.press('Escape')
		await sleep(400)
		// A new note with words not yet saved stays open, as before.
		await clickOn(option())
		await box().fill('unsaved words')
		await clickOn(dialog().getByText('Pick how you want to start'))
		answer.outside.withWords = await state()
		await shot('outside-with-words')
	} else if (phase === 'opener') {
		await boot(plainPath)
		await openDialog()
		await leave(dialog().getByText('Pick how you want to start'), 'first help')
		await leave(dialog().getByRole('button', { name: 'Import from a file' }), 'second help')
		await cancel()
		await tool()
		answer.marker = await pins()
		answer.list = await listText()
		await shot(`opener-${browserName}`)
	} else if (phase === 'twins-make') {
		await boot(plainPath)
		await openTwin('Delete', 'This cannot be undone')
		answer.cancel = await cancelBox()
		await leave(dialog().getByRole('button', { name: 'Cancel' }), 'delete cancel')
		await cancel()
	} else if (phase === 'twins') {
		await boot(plainPath)
		await openTwin('Rename', 'Give it a new name')
		await tool()
		answer.rename = await pins()
		await shot('twins-rename')
		await cancel()
		// Delete's second opening says so above its buttons: its Cancel moves down.
		await openTwin('Delete', 'This cannot be undone')
		await cancel()
		await openTwin('Delete', 'You opened this before')
		answer.cancel = await cancelBox()
		// The words of the button the note's saved path finds now, or null.
		answer.pathFinds = await frame.evaluate((q) => document.querySelector(q)?.closest('button')?.textContent.trim() ?? null, twinPath)
		await tool()
		answer.remove = await pins()
		await shot('twins-delete')
	} else if (phase === 'field') {
		// Typing, then Show and Copy pressed between words: both keep focus in the field, so every word lands there.
		await boot(plainPath)
		const field = frame.getByLabel('Password')
		await field.click()
		await page.keyboard.type('ab')
		await frame.getByRole('button', { name: 'Show', exact: true }).click()
		await page.keyboard.type('cd')
		await frame.getByRole('button', { name: 'Copy', exact: true }).click()
		await page.keyboard.type('ef')
		answer.field = { value: await field.inputValue(), focused: await frame.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.tagName) }
	} else if (phase === 'typed') {
		// The field still holds focus when the shell presses Delete through the note's pin.
		await boot(plainPath)
		await openTwin('Delete', 'This cannot be undone')
		await leave(dialog().getByText('This cannot be undone'), 'first delete')
		await cancel()
		await frame.getByLabel('Password').click()
		await page.keyboard.type('ab')
		await tool()
		await page.getByLabel(/^Note \d+: first delete$/).first().click()
		await dialog().getByText('This cannot be undone').waitFor({ timeout: 5000 })
		await sleep(400)
		// The pin's press opened its note too: a click beside it only closes that.
		const r = await dialog().getByText('You opened this before').boundingBox()
		await page.mouse.click(r.x + r.width + 40, r.y + r.height / 2)
		await sleep(800)
		await leave(dialog().getByRole('button', { name: 'Keep a copy' }), 'second delete')
		await cancel()
		await tool()
		answer.marker = await pins()
		answer.list = await listText()
		await shot(`typed-${browserName}`)
	} else if (phase === 'follow-make') {
		await boot(plainPath)
		await leave(frame.getByRole('button', { name: 'Follow', exact: true }), 'follow note')
		// Notes save a moment after they are left.
		await sleep(1500)
	} else if (phase === 'follow') {
		// The pins with Follow's words as saved, changed to Following, and back, the tool on all along.
		await boot(plainPath)
		await tool()
		const now = async () => (await pins()).map((p) => [p.label, p.on])
		answer.follow = [await now()]
		for (let i = 0; i < 2; i++) {
			await frame.evaluate(() => window.toggleFollow())
			await sleep(1200)
			answer.follow.push(await now())
		}
		await shot('follow')
	} else if (phase === 'behind-make') {
		await boot(plainPath)
		await leave(frame.getByText('Onboarding revamp'), 'card note')
		await filters()
		await leave(frame.getByText('Only design projects'), 'filter a')
		await leave(frame.getByText('Hide archived projects'), 'filter b')
		await filters()
		await openDialog()
		await leave(dialog().getByText('Pick how you want to start'), 'dialog note')
		await cancel()
	} else if (phase === 'behind') {
		await boot(plainPath)
		await tool()
		answer.closed = await spots()
		await commentTool()
		answer.commentsClosed = await spots()
		await openDialog()
		await tool()
		answer.open = await spots()
		await shot('behind-open')
		answer.listOpen = await listText()
		await commentTool()
		answer.commentsOpen = await spots()
		await shot('behind-comments-open')
		await cancel()
		await commentTool()
		answer.commentsAgain = await spots()
		await bar.getByText('Note', { exact: true }).first().click()
		await sleep(700)
		answer.again = await spots()
		await shot('behind-closed-again')

		// A note left in the open dialog, then the toolbar closed with X: Escape still closes the dialog.
		await openDialog()
		await leave(dialog().getByText('Projects are private until you share them.'), 'escape note')
		await bar.getByRole('button', { name: 'Close toolbar' }).click()
		await sleep(300)
		await page.keyboard.press('Escape')
		await sleep(900)
		answer.escapeAfterClose = await dialog().count()

		// Copy prompt sends every note: each marker turns gray with its pins.
		const piles = () =>
			page.locator('button[data-annotate-pile]').evaluateAll((bs) => bs.map((b) => (b.classList.contains('bg-surface-gray-6') ? 'gray' : b.classList.contains('bg-surface-violet-7') ? 'violet' : '?')))
		await tool()
		answer.pilesBefore = await piles()
		await bar.getByRole('button', { name: 'Copy prompt' }).click()
		await sleep(800)
		answer.pilesSent = await piles()
		await shot('behind-sent')
	} else {
		await boot(wiredPath)
		await tool()
		answer.scale = await pins()
		await shot('scale')
		await page.locator('button[data-annotate-pile]').first().click()
		await sleep(2500)
		const opened = await pins()
		answer.scaleOpened = {
			dialog: await dialog().count(),
			pins: opened.length,
			solid: opened.filter((p) => !p.faded && !p.pile && p.on?.startsWith('Pick how you want to start')).length,
		}
	}
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
