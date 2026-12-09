// The Viewer's status screens in a real browser: first use, building, needs a fix, for the owner and for a visitor,
// at desktop and phone width. `test_viewer_status.py` makes the Prototypes, reads the JSON this prints on stdout and
// makes the assertions.
//
//   node viewer_status.mjs <playwright entry> <host> <port> <config json path> [evidence dir]
//
// The config names the owner's session, the owner's MCP token, and each case's Viewer path. The transitions are driven
// from here the way they happen for real: the agent's MCP call starts "building", its commit ends it, and a touch
// the test backdated runs out on its own.
import { mkdirSync, readFileSync } from 'node:fs'
import { request } from 'node:http'
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, configPath, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)
const config = JSON.parse(readFileSync(configPath, 'utf8'))

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const VIEWPORTS = { desktop: { width: 1280, height: 800 }, phone: { width: 390, height: 844 } }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
if (evidence) mkdirSync(evidence, { recursive: true })

// One MCP tool call as the owner's agent makes it: the Bearer token, straight to the web server.
function mcp(tool, args) {
	const body = JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: tool, arguments: args } })
	const headers = {
		Host: `${host}:${port}`,
		'Content-Type': 'application/json',
		Accept: 'application/json, text/event-stream',
		Authorization: `Bearer ${config.token}`,
		'Content-Length': Buffer.byteLength(body),
	}
	return new Promise((resolve, reject) => {
		const req = request({ host: '127.0.0.1', port, path: '/mcp', method: 'POST', headers }, (res) => {
			let text = ''
			res.on('data', (chunk) => (text += chunk))
			res.on('end', () => {
				try {
					resolve(JSON.parse(text))
				} catch {
					resolve({ raw: text.slice(0, 400), status: res.statusCode })
				}
			})
		})
		req.on('error', reject)
		req.end(body)
	})
}

const answer = { stable: {}, strip: {}, cases: {}, transitions: {}, filter: {}, hold: {}, motion: {}, copy: {}, more: {}, polls: {} }
const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function context(who, extra = {}) {
	const ctx = await browser.newContext({ deviceScaleFactor: evidence ? 2 : 1, ...extra })
	if (who === 'owner') await ctx.addCookies([{ name: 'sid', value: config.sid, url: ORIGIN }])
	return ctx
}

async function frameOf(page) {
	const deadline = Date.now() + BOOT_MS
	while (Date.now() < deadline) {
		const f = page.frames().find((x) => x.url().includes('frame=1'))
		if (f) return f
		await sleep(100)
	}
	throw new Error('the shell never framed the Prototype')
}

async function waitScreen(frame, screen, reader, timeout = 15000) {
	const selector = `.sk-status[data-screen="${screen}"][data-reader="${reader}"]`
	await frame.locator(selector).waitFor({ state: 'visible', timeout }).catch(async (e) => {
		const seen = await frame
			.evaluate(() => ({ sketch: window.__sketch && { status: window.__sketch.status, errors: window.__sketch.errors.length }, html: document.getElementById('app')?.outerHTML.slice(0, 600) }))
			.catch(() => null)
		throw new Error(`${selector}: ${e.message.split('\n')[0]}\nthe frame: ${JSON.stringify(seen)}`)
	})
}

// What a person sees on the screen, and whether anything spills sideways.
function measure(frame) {
	return frame.evaluate(() => {
		const screen = document.querySelector('.sk-status')
		const box = screen?.querySelector('.sk-status-box')
		const rect = (n) => n && n.getBoundingClientRect()
		const glyph = screen?.querySelector('.sk-status-glyph')
		const art = screen?.querySelector('.sk-art')
		const rows = [...(screen?.querySelectorAll('.sk-error') || [])].filter((r) => r.offsetParent)
		return {
			screen: screen?.dataset.screen ?? null,
			reader: screen?.dataset.reader ?? null,
			title: screen?.querySelector('h1')?.textContent ?? null,
			text: screen?.querySelector('h1 + p')?.textContent ?? null,
			buttons: [...(screen?.querySelectorAll('button') || [])].filter((b) => b.offsetParent).map((b) => b.innerText.trim()),
			copyBg: (() => {
				const b = screen?.querySelector('.sk-copy')
				return b ? getComputedStyle(b).backgroundColor : null
			})(),
			rows: rows.length,
			disclose: (() => {
				const b = screen?.querySelector('.sk-disclose')
				return b ? { label: b.innerText.trim(), expanded: b.getAttribute('aria-expanded') } : null
			})(),
			copySubtle: (() => {
				const b = screen?.querySelector('.sk-copy')
				if (!b) return null
				const probe = Object.assign(document.createElement('i'), { className: 'bg-surface-gray-2' })
				document.body.append(probe)
				const same = getComputedStyle(b).backgroundColor === getComputedStyle(probe).backgroundColor
				probe.remove()
				return same
			})(),
			wheres: rows.map((r) => r.querySelector('.sk-where')?.textContent ?? null),
			messages: rows.map((r) => r.querySelector('.sk-message')?.textContent ?? null),
			frames: rows.map((r) => {
				const f = r.querySelector('.sk-frame')
				return f ? { text: f.textContent, mono: getComputedStyle(f).fontFamily.includes('mono'), pre: getComputedStyle(f).whiteSpace, fits: f.scrollWidth <= f.clientWidth + 1 } : null
			}),
			buttonTops: [...(screen?.querySelectorAll('.sk-copy, .sk-disclose, .sk-more') || [])].map((b) => Math.round(b.getBoundingClientRect().top + scrollY)),
			whereOverflows: rows.some((r) => {
				const w = r.querySelector('.sk-where')
				return w && w.scrollWidth > w.clientWidth + 1
			}),
			art: art ? art.getAttribute('class') : null,
			artWidth: art ? Math.round(rect(art).width) : null,
			glyph: glyph ? { width: Math.round(rect(glyph).width), bg: getComputedStyle(glyph).backgroundColor, color: getComputedStyle(glyph).color } : null,
			boxWidth: box ? Math.round(rect(box).width) : null,
			centred: box ? Math.abs(rect(box).left + rect(box).width / 2 - innerWidth / 2) < 2 : null,
			sideways: document.documentElement.scrollWidth > innerWidth,
			pageTall: document.documentElement.scrollHeight > innerHeight,
			errorText: document.body.innerText.includes('did not compile'),
		}
	})
}

async function shoot(page, name) {
	if (evidence) await page.screenshot({ path: `${evidence}/${name}.png` })
}

// One Viewer, one viewport: open it, wait for the screen, measure it, picture it.
async function open(who, path, size, expect, extra = {}) {
	const ctx = await context(who, { viewport: VIEWPORTS[size], ...extra })
	const page = await ctx.newPage()
	const polls = []
	page.on('request', (r) => r.url().includes('prototype_revision') && polls.push(r.url()))
	await page.goto(`${ORIGIN}${path}`, { waitUntil: 'load', timeout: BOOT_MS })
	const frame = await frameOf(page)
	await waitScreen(frame, expect.screen, expect.reader, expect.timeout)
	return { ctx, page, frame, polls }
}

async function runCase(name, who, path, expect) {
	answer.cases[name] = {}
	for (const size of Object.keys(VIEWPORTS)) {
		const { ctx, page, frame } = await open(who, path, size, expect, { reducedMotion: 'reduce' })
		answer.cases[name][size] = await measure(frame)
		await shoot(page, `${name}-${size}`)
		// A fix screen opens folded. Opening the disclosure is a second look at the same page.
		if (await frame.locator('.sk-disclose').count()) {
			answer.cases[`${name}-open`] ??= {}
			await frame.locator('.sk-disclose').click()
			answer.cases[`${name}-open`][size] = await measure(frame)
			await shoot(page, `${name}-open-${size}`)
		}
		await ctx.close()
	}
}

// shownMessage() is plain text in, plain text out, so it is read out of boot.js and called here, with the messages the
// compiler writes. (A runtime error cannot reach the needs-a-fix screen: the Runtime's own page is already mounted.)
{
	const source = readFileSync(new URL('../../runtime/viewer/boot.js', import.meta.url), 'utf8')
	const pick = (name) => source.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n|const ${name} = [^\\n]*\\n`))[0]
	const call = new Function(`${pick('messageOf')}\n${pick('shownMessage')}\nreturn shownMessage`)()
	const file = 'src/pages/Home.vue'
	const text = 'Unexpected token (1:22)'
	answer.strip = {
		same: call({ file, message: `Error transforming ${file}: ${text}` }),
		other: call({ file, message: `Error transforming src/other.ts: ${text}` }),
		nofile: call({ message: `Error transforming ${file}: ${text}` }),
		onlyLead: call({ file, message: `Error transforming ${file}: ` }),
		plain: call({ file, message: text }),
		frame: call({ file, message: `[vue/compiler-sfc] ${text}\n\n${file}\n1  |  a\n2  |  b\n   |  ^` }),
	}
	const ask = source.match(/function errorsForAgent[\s\S]*?\n}\n/)[0]
	answer.strip.sent = ask.includes('messageOf(error)') && !ask.includes('shownMessage') ? 'Error transforming (full message)' : 'SHORTENED'
}

try {
	// The quiet case first: its touch was backdated before this run began, so it runs out in a few seconds and the
	// owner's open page turns from building to needs-a-fix with nobody doing anything.
	{
		const started = Date.now()
		const { ctx, frame, page } = await open('owner', config.paths.quiet, 'desktop', { screen: 'building', reader: 'owner' })
		await shoot(page, 'transition-quiet-before')
		await waitScreen(frame, 'fix', 'owner', 60000)
		answer.transitions.quiet = { flipped: true, afterMs: Date.now() - started, after: await measure(frame) }
		await shoot(page, 'transition-quiet-after')
		await ctx.close()
	}

	// Each screen, at each width.
	await runCase('first-use-owner', 'owner', config.paths.empty, { screen: 'first-use', reader: 'owner' })
	await runCase('first-use-visitor', 'guest', config.paths.empty, { screen: 'first-use', reader: 'visitor' })
	await runCase('building-owner', 'owner', config.paths.building, { screen: 'building', reader: 'owner' })
	await runCase('building-visitor', 'guest', config.paths.building, { screen: 'building', reader: 'visitor' })
	for (const n of ['1', '3', '8', '200', 'long', 'vue'])
		await runCase(`fix-${n}-owner`, 'owner', config.paths[`fix${n}`], { screen: 'fix', reader: 'owner' })
	await runCase('fix-8-visitor', 'guest', config.paths.fix8, { screen: 'fix', reader: 'visitor' })

	// Copy puts every error on the clipboard, then the button says so for two seconds.
	for (const n of ['1', '8', '200']) {
		const { ctx, page, frame } = await open('owner', config.paths[`fix${n}`], 'desktop', { screen: 'fix', reader: 'owner' })
		await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: ORIGIN })
		await frame.locator('.sk-copy').click()
		await frame.locator('.sk-disclose').click()
		await sleep(150)
		const label = await frame.locator('.sk-copy').innerText()
		if (n === '8') await shoot(page, 'fix-8-owner-copied')
		const clip = await page.evaluate(() => navigator.clipboard.readText())
		await sleep(2200)
		answer.copy[n] = { clip, label, labelAfter: await frame.locator('.sk-copy').innerText() }
		await ctx.close()
	}

	// The buttons stay where the click landed: opening, Show N more, and Copied do not move or resize them.
	for (const n of ['1', '8']) {
		const { ctx, page, frame } = await open('owner', config.paths[`fix${n}`], 'desktop', { screen: 'fix', reader: 'owner' })
		const box = async (sel) => frame.locator(sel).boundingBox()
		const top = async (sel) => Math.round((await box(sel)).y)
		const before = { copy: await top('.sk-copy'), disclose: await top('.sk-disclose'), copyX: (await box('.sk-copy')).x, discloseX: (await box('.sk-disclose')).x, discloseWidth: (await box('.sk-disclose')).width }
		const copyWidth = (await box('.sk-copy')).width
		const x = (await box('.sk-disclose')).x
		await frame.locator('.sk-disclose').click()
		const opened = { copy: await top('.sk-copy'), disclose: await top('.sk-disclose'), copyX: (await box('.sk-copy')).x, discloseX: (await box('.sk-disclose')).x, discloseWidth: (await box('.sk-disclose')).width }
		let more = null
		if (n === '8') {
			await frame.locator('.sk-more').click()
			more = { copy: await top('.sk-copy'), disclose: await top('.sk-disclose'), more: await top('.sk-more') }
		}
		await frame.locator('.sk-copy').click()
		await sleep(150)
		const copied = { width: (await box('.sk-copy')).width, discloseX: (await box('.sk-disclose')).x }
		await sleep(2300)
		answer.stable[n] = { before, opened, more, copyWidth, copied, x, after: { width: (await box('.sk-copy')).width, discloseX: (await box('.sk-disclose')).x } }
		await ctx.close()
	}

	// Show N more and Show less.
	{
		const { ctx, page, frame } = await open('owner', config.paths.fix8, 'phone', { screen: 'fix', reader: 'owner' })
		await frame.locator('.sk-disclose').click()
		const more = frame.locator('.sk-more')
		const before = { label: await more.innerText(), rows: await frame.locator('.sk-error').count(), expanded: await more.getAttribute('aria-expanded') }
		await more.click()
		const open8 = { label: await more.innerText(), rows: await frame.locator('.sk-error').count(), expanded: await more.getAttribute('aria-expanded') }
		await shoot(page, 'fix-8-owner-phone-open-more')
		await more.click()
		const closed = { label: await more.innerText(), rows: await frame.locator('.sk-error').count() }
		answer.more.fix8 = { before, open: open8, closed }
		await ctx.close()

		const big = await open('owner', config.paths.fix200, 'phone', { screen: 'fix', reader: 'owner' })
		await big.frame.locator('.sk-disclose').click()
		await big.frame.locator('.sk-more').click()
		answer.more.fix200 = { label: await big.frame.locator('.sk-more').innerText(), rows: await big.frame.locator('.sk-error').count(), ...(await big.frame.evaluate(() => ({ tall: document.documentElement.scrollHeight > innerHeight * 5, sideways: document.documentElement.scrollWidth > innerWidth }))) }
		await big.frame.evaluate(() => scrollTo(0, document.documentElement.scrollHeight))
		await shoot(big.page, 'fix-200-owner-phone-open-bottom')
		await big.ctx.close()
	}

	// The agent's commit ends "building" at once; its next call starts it again. Both repaint the open page, no reload.
	{
		const { ctx, page, frame, polls } = await open('owner', config.paths.commit, 'desktop', { screen: 'building', reader: 'owner' })
		await frame.evaluate(() => (window.__sameDocument = true))
		const started = Date.now()
		const committed = await mcp('commit', { prototype: config.slugs.commit, prompt: 'Build the page' })
		await waitScreen(frame, 'fix', 'owner', 10000)
		const commitMs = Date.now() - started
		await shoot(page, 'transition-commit-after')
		const again = Date.now()
		const listed = await mcp('list_files', { prototype: config.slugs.commit })
		await waitScreen(frame, 'building', 'owner', 10000)
		answer.transitions.commit = {
			commitOk: committed?.result?.isError === false,
			listOk: listed?.result?.isError === false,
			commitMs,
			touchMs: Date.now() - again,
			sameDocument: await frame.evaluate(() => window.__sameDocument === true),
			polls: polls.length,
		}
		await ctx.close()
	}

	// A visitor's page never polls: it shows the state it loaded with.
	{
		const { ctx, page } = await open('guest', config.paths.building, 'desktop', { screen: 'building', reader: 'visitor' })
		await sleep(5000)
		answer.polls.visitor = (await page.evaluate(() => performance.getEntriesByType('resource').filter((e) => e.name.includes('prototype_revision')).length))
		await ctx.close()
	}

	// Motion: the loop runs, and under reduced motion it is the still, finished frame.
	for (const motion of ['no-preference', 'reduce']) {
		const { ctx, frame } = await open('owner', config.paths.building, 'desktop', { screen: 'building', reader: 'owner' }, { reducedMotion: motion })
		answer.motion[motion] = await frame.evaluate(() => getComputedStyle(document.querySelector('.sk-art .pointer')).animationName)
		await ctx.close()
	}

	// Nothing is painted until the shell says who is reading. The frame alone, with no shell to answer, holds the
	// screen and then falls back to a visitor's.
	{
		const ctx = await context('owner', { viewport: VIEWPORTS.desktop })
		const page = await ctx.newPage()
		await page.goto(`${ORIGIN}${config.paths.fix8}?frame=1`, { waitUntil: 'load', timeout: BOOT_MS })
		await page.waitForFunction(() => window.__sketch, null, { timeout: BOOT_MS })
		answer.hold.early = await page.evaluate(() => Boolean(document.querySelector('.sk-status')))
		await page.locator('.sk-status').waitFor({ state: 'visible', timeout: 8000 })
		answer.hold.late = await page.evaluate(() => ({ screen: document.querySelector('.sk-status').dataset.screen, reader: document.querySelector('.sk-status').dataset.reader }))
		await ctx.close()
	}

	// Only the Prototype's own errors count. A browser error from elsewhere stays out; one thrown from its file is in.
	{
		const ctx = await context('owner', { viewport: VIEWPORTS.desktop })
		// Thrown once the Runtime is listening, from a script that is not the Prototype's, as an extension's would be.
		await ctx.addInitScript(() => setTimeout(() => { throw new Error('noise from outside the prototype') }, 2500))
		const page = await ctx.newPage()
		await page.goto(`${ORIGIN}${config.paths.noise}`, { waitUntil: 'load', timeout: BOOT_MS })
		const frame = await frameOf(page)
		await frame.waitForFunction(() => window.__sketch && window.__sketch.errors.some((e) => e.message.includes('thrown by the prototype')), null, { timeout: BOOT_MS })
		await frame.waitForFunction(() => window.__sketch.consoleErrors.some((e) => e.includes('noise from outside')), null, { timeout: 8000 }).catch(() => {})
		answer.filter = await frame.evaluate(() => ({
			errors: window.__sketch.errors.map((e) => ({ kind: e.kind, file: e.file, message: e.message })),
			consoleErrors: window.__sketch.consoleErrors,
		}))
		await ctx.close()
	}
} catch (e) {
	answer.failure = String(e?.stack || e)
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
