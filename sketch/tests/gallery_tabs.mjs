// The gallery's tabs, in a real browser. `test_gallery_tabs.py` makes the people and their Prototypes, reads the JSON
// this prints on stdout and makes the assertions.
//
//   node gallery_tabs.mjs <playwright entry> <host> <port> <both sid> <shared-only sid> <own-only sid> <shots dir>
//
// "both" owns a Prototype and has one shared with them; "shared-only" owns nothing and has one shared; "own-only"
// owns one and has nothing shared.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, bothSid, sharedOnlySid, ownOnlySid, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
let current = null
const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function open(sid) {
	const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
	await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	current = page
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	// Everything the page ever showed while it loaded: the selected tab and the empty state's title, each time either
	// changed. A flash of the wrong tab would be in here even if it lasted one frame.
	await page.addInitScript(() => {
		window.__seen = []
		const look = () => {
			const tab = document.querySelector('h1.sr-only ~ div [role="radio"][aria-checked="true"]')?.textContent?.trim() ?? ''
			const empty = [...document.querySelectorAll('p')].find((p) => /^No (shared )?prototypes/.test(p.textContent.trim()))?.textContent.trim() ?? ''
			const now = `${tab}|${empty}`
			if (window.__seen.at(-1) !== now) window.__seen.push(now)
		}
		new MutationObserver(look).observe(document, { subtree: true, childList: true, attributes: true, characterData: true })
	})
	return { context, page }
}

// The page once its first lists have landed: the "New prototype" button waits for them.
async function load(page, query = '') {
	await page.goto(`${ORIGIN}/${query}`, { waitUntil: 'load', timeout: BOOT_MS })
	return settled(page)
}
// The gallery's own tabs sit after its hidden h1; the top bar's page switch is radios too.
async function settled(page) {
	await page.locator('button', { hasText: 'New prototype' }).waitFor({ state: 'attached', timeout: BOOT_MS })
	await sleep(600)
	// A new browser gets "What's new" once; it covers the page, so it goes (it remembers in localStorage).
	const gotIt = page.getByRole('dialog').getByRole('button', { name: 'Got it' })
	if (await gotIt.isVisible().catch(() => false)) {
		await gotIt.click()
		await page.getByRole('dialog').waitFor({ state: 'detached', timeout: 10000 }).catch(() => {})
	}
	return page.evaluate(() => ({
		search: location.search,
		tabs: [...document.querySelectorAll('h1.sr-only ~ div [role="radio"]')].map((r) => r.textContent.trim().replace(/\s+/g, ' ').replace(/(\D)(\d)/, '$1 $2')),
		selected: document.querySelector('h1.sr-only ~ div [role="radio"][aria-checked="true"]')?.textContent?.trim().replace(/\d+$/, '').trim() ?? '',
		empty: [...document.querySelectorAll('p')].find((p) => /^No (shared )?prototypes/.test(p.textContent.trim()))?.textContent.trim() ?? '',
		cards: document.querySelectorAll('h1.sr-only ~ div div.grid.gap-6 > *').length,
		seen: window.__seen,
	}))
}
async function pick(page, label) {
	await page.locator('h1.sr-only ~ div [role="radio"]', { hasText: label }).click()
	await sleep(400)
	return page.evaluate(() => location.search)
}

try {
	// ---- Owns one and has one shared
	{
		const { context, page } = await open(bothSid)
		answer.bothDefault = await load(page)
		await page.screenshot({ path: `${shots}/gallery-opens-on-mine.png` })
		answer.bothAll = await load(page, '?tab=all')
		answer.bothMine = await load(page, '?tab=mine')
		answer.bothShared = await load(page, '?tab=shared')
		// A pick is written to the address and a reload keeps it.
		await load(page)
		const kept = {}
		for (const label of ['All', 'Shared', 'Mine']) {
			const search = await pick(page, label)
			await page.reload({ waitUntil: 'load' })
			kept[label] = { search, after: (await settled(page)).selected }
		}
		answer.bothReload = kept
		await context.close()
	}

	// ---- Owns nothing, has one shared
	{
		const { context, page } = await open(sharedOnlySid)
		answer.sharedOnlyDefault = await load(page)
		await page.screenshot({ path: `${shots}/gallery-nothing-own-opens-on-all.png` })
		answer.sharedOnlyMine = await load(page, '?tab=mine')
		// Picking Mine is written out (no parameter means All here), and a reload keeps it; All goes back to no parameter.
		await load(page)
		const search = await pick(page, 'Mine')
		await page.reload({ waitUntil: 'load' })
		answer.sharedOnlyPickMine = { search, after: (await settled(page)).selected }
		answer.sharedOnlyPickAll = { search: await pick(page, 'All') }
		await context.close()
	}

	// ---- Owns one, nothing shared: the tabs still show, and ?tab=shared opens Shared's empty state
	{
		const { context, page } = await open(ownOnlySid)
		answer.ownOnlyStaleShared = await load(page, '?tab=shared')
		answer.ownOnlyDefault = await load(page)
		await context.close()
	}
} catch (e) {
	answer.fatal = String(e.stack ?? e).slice(0, 3000)
	answer.failedAt = current ? current.url().replace(/sid=[^&]+/, 'sid=***') : ''
	await current?.screenshot({ path: `${shots}/tabs-failed.png` }).catch(() => {})
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
