// The owner's Viewer on a canvas of several tiles: the zoom and pan keys and gestures, and the keys on the toolbar.
// `test_canvas_zoom_keys.py` writes the Prototype, reads the JSON this prints on stdout and makes the assertions.
//
//   node canvas_zoom_keys.mjs <playwright entry> <host> <port> <viewer path> <sid>
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, viewerPath, sid] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const answer = {}

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
try {
	const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
	await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	const logs = []
	page.on('console', (m) => m.type() === 'error' && logs.push(m.text().slice(0, 300)))
	page.on('pageerror', (e) => logs.push(String(e).slice(0, 300)))

	// A fresh browser: the launcher is a pill until the toolbar has been opened once.
	await page.goto(`${ORIGIN}${viewerPath}#/`, { waitUntil: 'load', timeout: BOOT_MS })
	const launcher = page.locator('button[aria-label="Annotate"]')
	await launcher.waitFor({ timeout: BOOT_MS })
	answer.pill = { text: (await launcher.innerText()).replace(/\s+/g, ' ').trim(), key: await launcher.locator('[data-slot="keyboard-shortcut"]').count(), opacity: await launcher.evaluate((b) => getComputedStyle(b).opacity) }
	await launcher.click()
	await page.locator('[role="toolbar"]').waitFor({ timeout: BOOT_MS })
	answer.chips = await page.locator('[role="toolbar"] [data-slot="keyboard-shortcut"]').allInnerTexts()
	// The 3rd mouse click on Note says its key, once.
	const toasts = () => page.locator('[data-sonner-toast]').allInnerTexts().then((t) => t.map((x) => x.replace(/\s+/g, ' ')))
	const note = page.locator('[role="toolbar"] [role="radio"]', { hasText: 'Note' })
	const seen = []
	for (let i = 0; i < 4; i++) {
		await note.click()
		await sleep(400)
		seen.push((await toasts()).length)
		if (i === 2) answer.tip = await toasts()
		if (i === 2) await sleep(4500)
	}
	answer.tipsSeen = seen
	// Closed and reloaded: the small square, faint.
	await page.keyboard.press('Escape')
	await page.keyboard.press('Escape')
	await page.reload({ waitUntil: 'load' })
	await launcher.waitFor({ timeout: BOOT_MS })
	answer.square = { text: (await launcher.innerText()).trim(), width: (await launcher.boundingBox()).width, opacity: await launcher.evaluate((b) => getComputedStyle(b).opacity) }

	await page.goto(`${ORIGIN}${viewerPath}#/?canvas=set:home/cards`, { waitUntil: 'load', timeout: BOOT_MS })
	const frame = await (async () => {
		const deadline = Date.now() + BOOT_MS
		while (Date.now() < deadline) {
			const f = page.frames().find((x) => x.url().includes('frame=1'))
			if (f) return f
			await sleep(250)
		}
		throw new Error('the shell never framed the Prototype')
	})()
	await frame.waitForFunction(() => document.querySelectorAll('[data-tile-id] [inert]').length >= 4, null, { timeout: BOOT_MS })
	await sleep(1500)

	const pct = async () => Number((await frame.locator('[data-canvas-zoom] button').nth(1).innerText()).replace('%', ''))
	const pan = () =>
		frame.evaluate(() => {
			const m = /translate\(([-\d.]+)px, ([-\d.]+)px\)/.exec(document.querySelector('[data-sketch-ui="canvas"] div.absolute.origin-top-left').style.transform)
			return [Math.round(+m[1]), Math.round(+m[2])]
		})
	const cursorAt = (x, y) => frame.evaluate(([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor, [x, y])
	const live = () => frame.locator('[data-live]').count()
	const fit = async () => {
		await page.keyboard.press('Shift+Digit1')
		await sleep(250)
	}
	const press = async (keys) => {
		await page.keyboard.press(keys)
		await sleep(250)
	}

	// With the focus in the frame, then in the shell: ⌘ or Ctrl with = and −, Shift+0 and Shift+2.
	await frame.locator('[data-sketch-ui="canvas"]').focus()
	answer.fit = await pct()
	await press('ControlOrMeta+Equal')
	answer.frameIn = await pct()
	await press('ControlOrMeta+Minus')
	answer.frameOut = await pct()
	await press('Shift+Digit0')
	answer.frame100 = await pct()
	await fit()
	await press('Shift+Digit2')
	answer.selectionWithNoLive = await pct()
	await page.mouse.click(1124, 400)
	await sleep(200)
	await press('ControlOrMeta+Equal')
	answer.shellIn = await pct()
	await press('Shift+Digit0')
	answer.shell100 = await pct()
	await fit()

	// Zoom to selection: the live tile with 48px around it.
	await frame.locator('[data-tile]').nth(2).click()
	await sleep(800)
	await press('Shift+Digit2')
	answer.selection = await frame.evaluate(() => {
		const tile = [...document.querySelectorAll('[data-tile-id]')].find((e) => e.querySelector('[data-live]'))?.querySelector('[data-tile]')
		const b = tile?.getBoundingClientRect()
		return b && { left: Math.round(b.left), right: Math.round(innerWidth - 312 - b.right), z: Number(document.querySelector('[data-canvas-zoom] button:nth-child(2)').innerText.replace('%', '')) }
	})
	answer.selectionLive = await live()
	await fit()
	// Escape puts the live tile down, so a tile that opens below is one the keys opened.
	await frame.locator('[data-sketch-ui="canvas"]').focus()
	await press('Escape')

	// Space and Z over a tile: the cursor, and no tile opens.
	const over = [300, 236]
	const before = await pan()
	await page.mouse.move(...over)
	await page.keyboard.down('Space')
	await sleep(150)
	answer.spaceCursor = await cursorAt(...over)
	await page.mouse.down()
	await page.mouse.move(over[0] + 60, over[1] + 40, { steps: 6 })
	await sleep(100)
	answer.dragCursor = await cursorAt(over[0] + 60, over[1] + 40)
	await page.mouse.up()
	await page.keyboard.up('Space')
	await sleep(200)
	const after = await pan()
	answer.spacePan = [after[0] - before[0], after[1] - before[1]]
	answer.spaceLive = await live()

	await page.mouse.move(...over)
	await page.mouse.down({ button: 'middle' })
	await page.mouse.move(over[0] - 30, over[1] - 20, { steps: 5 })
	await page.mouse.up({ button: 'middle' })
	await sleep(200)
	const mid = await pan()
	answer.middlePan = [mid[0] - after[0], mid[1] - after[1]]
	answer.middleLive = await live()

	await fit()
	answer.z0 = await pct()
	await page.mouse.move(...over)
	await page.keyboard.down('KeyZ')
	await sleep(100)
	answer.zCursor = await cursorAt(...over)
	await page.keyboard.down('Alt')
	await sleep(100)
	answer.zAltCursor = await cursorAt(...over)
	await page.keyboard.up('Alt')
	await page.mouse.click(...over)
	await sleep(200)
	answer.zIn = await pct()
	answer.zLive = await live()
	await page.keyboard.down('Alt')
	await page.mouse.click(...over)
	await page.keyboard.up('Alt')
	await sleep(200)
	answer.zOut = await pct()
	await page.mouse.move(100, 200)
	await page.mouse.down()
	await page.mouse.move(400, 320, { steps: 6 })
	await sleep(100)
	answer.marquee = await frame.evaluate(() => {
		const m = document.querySelector('[data-canvas-marquee]')
		return m && { w: Math.round(m.getBoundingClientRect().width), h: Math.round(m.getBoundingClientRect().height) }
	})
	await page.mouse.up()
	await page.keyboard.up('KeyZ')
	await sleep(300)
	answer.marqueeZoom = await pct()
	answer.marqueeGone = (await frame.locator('[data-canvas-marquee]').count()) === 0
	// Zoomed out as far as it goes, Alt+Z clicks stop at the floor.
	await fit()
	await page.keyboard.down('KeyZ')
	await page.keyboard.down('Alt')
	for (let i = 0; i < 4; i++) await page.mouse.click(...over)
	await page.keyboard.up('Alt')
	await page.keyboard.up('KeyZ')
	await sleep(200)
	answer.floor = await pct()

	// Typing: Space, Z, + and − are text in a field of the live tile.
	await fit()
	await frame.locator('[data-tile]').nth(0).click()
	await sleep(800)
	const input = frame.locator('[data-live] div.rounded-5 input')
	await input.first().click()
	await page.keyboard.type('a z+- b')
	answer.typed = await input.first().inputValue()
	answer.zoomWhileTyping = await pct()
	answer.fitAgain = answer.fit
	answer.logs = logs
	console.log(JSON.stringify(answer))
} finally {
	await browser.close()
}
