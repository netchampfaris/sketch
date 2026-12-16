// /feed in a real browser: the first batch, the next one on scroll, a batch that fails, and a search.
// `test_feed_scroll.py` writes the Prototypes, reads the JSON this prints on stdout and makes the assertions.
//
//   node feed_scroll.mjs <playwright entry> <host> <port> <sid> <search> [screenshot dir]
//
// The checks count cards and reads, never their order: Popular, the default tab, puts anything the site holds
// with likes above the fixtures.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, search, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const LISTING = '**/api/v2/method/sketch.api.public_prototypes*'
const BOOT_MS = 60000
const answer = {}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])

try {
	const page = await context.newPage()
	const logs = []
	page.on('console', (m) => m.type() === 'error' && logs.push(m.text().slice(0, 300)))
	page.on('pageerror', (e) => logs.push(String(e).slice(0, 300)))
	const reads = []
	page.on('request', (r) => r.url().includes('sketch.api.public_prototypes') && reads.push(r.url()))
	const cards = () => page.locator('article').count()
	const placeholders = () => page.locator('[data-feed-placeholder]').count()
	const shot = (name) => shots && page.screenshot({ path: `${shots}/${name}.png` })
	// The shell scrolls inside its own column, not the window: scroll whatever holds the cards to its end.
	const bottom = () =>
		page.evaluate(() => {
			let node = [...document.querySelectorAll('article')].at(-1)
			while (node && !/(auto|scroll)/.test(getComputedStyle(node).overflowY)) node = node.parentElement
			;(node ?? document.scrollingElement).scrollTop = 1e9
		})

	await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
	await page.locator('article').first().waitFor({ timeout: BOOT_MS })
	await sleep(500)
	answer.first = await cards()
	answer.firstReads = reads.length
	await shot('feed-first-batch')

	// The next batch, held for a moment so its placeholders can be seen.
	let release
	const held = new Promise((r) => (release = r))
	await page.route(LISTING, async (route) => {
		if (!route.request().url().includes('cursor=')) return route.continue()
		await held
		await route.continue()
	})
	await bottom()
	await page.locator('[data-feed-placeholder]').first().waitFor({ timeout: 10000 })
	answer.placeholdersWhileLoading = await placeholders()
	await bottom()
	await shot('feed-loading-more')
	release()
	await page.waitForFunction((n) => document.querySelectorAll('article').length > n, answer.first, { timeout: 20000 })
	await sleep(300)
	answer.second = await cards()
	answer.placeholdersAfter = await placeholders()
	await page.unroute(LISTING)

	// A batch that fails keeps the cards and says so once, at the end.
	await page.route(LISTING, (route) =>
		route.request().url().includes('cursor=') ? route.fulfill({ status: 500, body: '{}' }) : route.continue(),
	)
	await bottom()
	const failed = page.getByText("Couldn't load more")
	await failed.waitFor({ timeout: 20000 }).catch(() => {})
	answer.failedShown = await failed.isVisible()
	answer.cardsAfterFailure = await cards()
	answer.tryAgain = await page.getByRole('button', { name: 'Try again' }).count()
	await bottom()
	await shot('feed-batch-failed')
	await page.unroute(LISTING)
	if (answer.tryAgain) await page.getByRole('button', { name: 'Try again' }).click()
	await sleep(1500)
	answer.cardsAfterRetry = await cards()
	answer.failedAfterRetry = await failed.isVisible()

	// To the end: every batch read once, and nothing more asked for.
	// A scroll that asked for nothing, with no placeholders left, is the end. A read that came and went inside the
	// wait still counts: the new cards push the end further down, so another scroll is owed.
	for (let i = 0; i < 40; i++) {
		const before = reads.length
		await bottom()
		await sleep(1000)
		const stuck = await page.evaluate(() => document.body.innerText.includes("Couldn't load more"))
		if (!stuck && reads.length === before && (await placeholders()) === 0) break
	}
	answer.endCards = await cards()
	const readsAtEnd = reads.length
	await bottom()
	await sleep(1500)
	answer.readsAfterEnd = reads.length - readsAtEnd
	answer.endPlaceholders = await placeholders()
	answer.uniqueCards = new Set(await page.locator('article h2 a').evaluateAll((as) => as.map((a) => a.getAttribute('href')))).size

	// A search reaches a Prototype that was never loaded on screen... by asking the server.
	await page.getByLabel('Search prototypes').fill(search)
	await page.waitForFunction(() => document.querySelectorAll('article').length === 1, null, { timeout: 20000 }).catch(() => {})
	answer.searchCards = await page.locator('article h2 a').allInnerTexts()
	answer.searchUsedServer = reads.some((url) => new URL(url).searchParams.get('search') === search)

	// No results: the server's answer, its own message, and the search box stays to change it.
	await page.getByLabel('Search prototypes').fill('d2t nothing is called this')
	await page.getByText('No prototypes match').waitFor({ timeout: 20000 }).catch(() => {})
	answer.noResults = await page.getByText('No prototypes match "d2t nothing is called this"').count()
	answer.noResultsToolbar = await page.getByLabel('Search prototypes').count()

	// Phone width.
	await page.getByLabel('Search prototypes').fill('')
	await page.setViewportSize({ width: 390, height: 844 })
	await page.waitForFunction((n) => document.querySelectorAll('article').length >= n, 24, { timeout: 20000 }).catch(() => {})
	await sleep(800)
	answer.phoneCards = await cards()
	answer.phoneOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
	await shot('feed-phone')
	answer.errors = logs.filter((line) => !line.includes('500'))

	// Signed out: the same first batch under the hero, and no toolbar.
	const guest = await browser.newContext({ viewport: { width: 1280, height: 800 } })
	const visitor = await guest.newPage()
	await visitor.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
	await visitor.locator('article').first().waitFor({ timeout: BOOT_MS })
	await sleep(500)
	answer.guestFirst = await visitor.locator('article').count()
	answer.guestToolbar = await visitor.getByLabel('Search prototypes').count()
	if (shots) await visitor.screenshot({ path: `${shots}/feed-signed-out.png` })

	// First use: nothing public anywhere. The answer is stubbed, because the shared site is never empty.
	await visitor.route('**/api/v2/method/sketch.api.public_prototypes*', (route) =>
		route.fulfill({ contentType: 'application/json', body: JSON.stringify({ data: { items: [], next: null } }) }),
	)
	await visitor.goto(`${ORIGIN}/about`, { waitUntil: 'load', timeout: BOOT_MS })
	await visitor.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
	await visitor.getByText('No public prototypes yet').waitFor({ timeout: 20000 }).catch(() => {})
	answer.firstUse = await visitor.getByText('No public prototypes yet').count()
	answer.firstUsePlaceholders = await visitor.locator('[data-feed-placeholder]').count()
	await guest.close()
} finally {
	await context.close()
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
