// /feed when a first batch fails, in a real browser. `test_feed_first_load_error.py` writes the Prototypes, reads
// the JSON this prints on stdout and makes the assertions.
//
//   node feed_first_load_error.mjs <playwright entry> <host> <port> <sid> <search> [screenshot dir]
//
// Signed out at desktop width: the first load fails, then Try again loads the cards behind the placeholders.
// Signed in at phone width: the first load fails the same way, then a search's first batch fails too.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, search, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const LISTING = '**/api/v2/method/sketch.api.public_prototypes*'
const BOOT_MS = 60000
const TITLE = "Couldn't load public prototypes"
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

/** Fail every first batch until `heal()`; after it, hold the next one until `release()`. */
async function failFirstBatches(page) {
	let failing = true
	let release
	const held = new Promise((r) => (release = r))
	await page.route(LISTING, async (route) => {
		if (route.request().url().includes('cursor=')) return route.continue()
		if (failing) return route.fulfill({ status: 500, contentType: 'application/json', body: '{}' })
		await held
		return route.continue()
	})
	return { heal: () => (failing = false), release: () => release() }
}

async function readError(page) {
	const state = page.getByRole('alert').filter({ hasText: TITLE })
	await state.waitFor({ timeout: 20000 }).catch(() => {})
	return {
		shown: await state.isVisible(),
		line: await page.getByText('Check your connection and try again.').count(),
		retry: await state.getByRole('button', { name: 'Try again' }).count(),
		emptyCopy: await page.getByText('No public prototypes yet').count(),
		inlineRow: await page.getByText("Couldn't load more").count(),
		cards: await page.locator('article').count(),
	}
}

async function retryAndLoad(page, gate) {
	gate.heal()
	await page.getByRole('alert').getByRole('button', { name: 'Try again' }).click()
	await page.locator('[data-feed-placeholder]').first().waitFor({ timeout: 10000 }).catch(() => {})
	const placeholders = await page.locator('[data-feed-placeholder]').count()
	gate.release()
	await page.locator('article').first().waitFor({ timeout: 20000 }).catch(() => {})
	await sleep(300)
	return { placeholders, cards: await page.locator('article').count(), errorAfter: await page.getByText(TITLE).count() }
}

function watch(page) {
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
}

try {
	// Signed out, desktop.
	const guest = await browser.newContext({ viewport: { width: 1280, height: 800 } })
	const visitor = await guest.newPage()
	watch(visitor)
	const gate = await failFirstBatches(visitor)
	await visitor.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
	answer.guest = await readError(visitor)
	if (shots) await visitor.screenshot({ path: `${shots}/feed-load-error-desktop.png` })
	answer.guestRetry = await retryAndLoad(visitor, gate)
	await guest.close()

	// Signed in, phone.
	const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
	await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	watch(page)
	const first = await failFirstBatches(page)
	await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
	answer.phone = await readError(page)
	answer.phoneOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
	if (shots) await page.screenshot({ path: `${shots}/feed-load-error-phone.png` })
	answer.phoneRetry = await retryAndLoad(page, first)
	await page.unroute(LISTING)

	// A search whose first batch fails: the error empty state, not the inline row.
	const searching = await failFirstBatches(page)
	await page.getByLabel('Search prototypes').fill(search)
	answer.search = await readError(page)
	answer.searchRetry = await retryAndLoad(page, searching)
	answer.searchCards = await page.locator('article h2 a').allInnerTexts()
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
