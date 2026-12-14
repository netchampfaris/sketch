// /feed when a first batch fails, in a real browser. `test_feed_first_load_error.py` writes the Prototypes, reads
// the JSON this prints on stdout and makes the assertions.
//
//   node feed_first_load_error.mjs <playwright entry> <host> <port> <sid> <search> [screenshot dir]
//
// Signed out at 1440: the first load fails, then Try again loads the cards behind the placeholders.
// Signed in at 1440: the first load and the people list both fail; the toolbar stays, the picker is disabled, and
// Try again brings both back without the toolbar moving.
// Signed in at 390: the first load fails, then a search's first batch fails too.
// Then, for the record, the two other empty states as they are today.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, search, shots] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const LISTING = '**/api/v2/method/sketch.api.public_prototypes*'
const OWNERS = '**/api/v2/method/sketch.api.public_owners*'
const BOOT_MS = 60000
const TITLE = "Couldn't load public prototypes"
const answer = { errors: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const shot = (page, name) => shots && page.screenshot({ path: `${shots}/${name}.png`, fullPage: true })

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function open(width, signedIn) {
	const context = await browser.newContext({ viewport: { width, height: width > 600 ? 900 : 844 } })
	if (signedIn) await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	page.on('pageerror', (e) => answer.errors.push(String(e).slice(0, 300)))
	return { context, page }
}

/** Fail every first batch (and the people list, when asked) until `heal()`; then hold the next first batch until `release()`. */
async function failFirstBatches(page, { owners = false } = {}) {
	let failing = true
	let release
	const held = new Promise((r) => (release = r))
	await page.route(LISTING, async (route) => {
		if (route.request().url().includes('cursor=')) return route.continue()
		if (failing) return route.fulfill({ status: 500, contentType: 'application/json', body: '{}' })
		await held
		return route.continue()
	})
	if (owners)
		await page.route(OWNERS, (route) =>
			failing ? route.fulfill({ status: 500, contentType: 'application/json', body: '{}' }) : route.continue(),
		)
	return { heal: () => (failing = false), release: () => release() }
}

async function readError(page) {
	const box = page.getByRole('alert').filter({ hasText: TITLE })
	await box.waitFor({ timeout: 20000 }).catch(() => {})
	const shown = await box.isVisible()
	return {
		shown,
		line: await page.getByText('Check your connection and try again.').count(),
		retry: shown ? await box.getByRole('button', { name: 'Try again' }).count() : 0,
		emptyCopy: await page.getByText('No public prototypes yet').count(),
		inlineRow: await page.getByText("Couldn't load more").count(),
		cards: await page.locator('article').count(),
		toolbar: await page.getByLabel('Search prototypes').count(),
		searchEnabled: (await page.getByLabel('Search prototypes').count())
			? await page.getByLabel('Search prototypes').isEnabled()
			: null,
		box: shown
			? await box.evaluate((el) => {
					const style = getComputedStyle(el)
					const holder = el.parentElement
					const room = holder.getBoundingClientRect()
					const pad = getComputedStyle(holder)
					const own = el.getBoundingClientRect()
					return {
						borderStyle: style.borderTopStyle,
						borderWidth: style.borderTopWidth,
						background: style.backgroundColor,
						radius: style.borderTopLeftRadius,
						paddingTop: style.paddingTop,
						left: Math.round(own.left - room.left - parseFloat(pad.paddingLeft)),
						right: Math.round(room.right - parseFloat(pad.paddingRight) - own.right),
						...(() => {
							const at = (node) => node.getBoundingClientRect()
							const icon = at(el.querySelector('.rounded-full'))
							const [title, line] = [...el.querySelectorAll('p')].map(at)
							const button = el.querySelector('button')
							return {
								iconToTitle: Math.round(title.top - icon.bottom),
								titleToLine: Math.round(line.top - title.bottom),
								lineToButton: Math.round(at(button).top - line.bottom),
								buttonHeight: Math.round(at(button).height),
								buttonFill: getComputedStyle(button).backgroundColor,
							}
						})(),
					}
				})
			: null,
	}
}

/** Where the search field is, or null when there is no toolbar. */
async function toolbarAt(page) {
	const field = page.getByLabel('Search prototypes')
	return (await field.count()) ? field.boundingBox() : null
}

/** Try again: placeholders while it runs, the toolbar where it was, then cards. */
async function retryAndLoad(page, gate) {
	const toolbarBefore = await toolbarAt(page)
	gate.heal()
	await page.getByRole('alert').getByRole('button', { name: 'Try again' }).click()
	await page.locator('[data-feed-placeholder]').first().waitFor({ timeout: 10000 }).catch(() => {})
	const placeholders = await page.locator('[data-feed-placeholder]').count()
	const toolbarDuring = await toolbarAt(page)
	gate.release()
	await page.locator('article').first().waitFor({ timeout: 20000 }).catch(() => {})
	await sleep(400)
	const toolbarAfter = await toolbarAt(page)
	const same = (a, b) => (!a && !b) || (a && b && Math.round(a.y) === Math.round(b.y))
	return {
		placeholders,
		cards: await page.locator('article').count(),
		errorAfter: await page.getByText(TITLE).count(),
		toolbarSteady: same(toolbarBefore, toolbarDuring) && same(toolbarBefore, toolbarAfter),
	}
}

async function pickerDisabled(page) {
	const trigger = page.locator('button', { hasText: 'Created by' }).first()
	return (await trigger.count()) ? await trigger.isDisabled() : null
}

try {
	// Signed out, 1440.
	{
		const { context, page } = await open(1440, false)
		const gate = await failFirstBatches(page)
		await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
		answer.guest = await readError(page)
		await shot(page, 'feed-error-signed-out-1440')
		answer.guestRetry = await retryAndLoad(page, gate)
		answer.thumbRadius = await page
			.locator('article [class*="aspect-[16/10]"]')
			.first()
			.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
		await context.close()
	}

	// Signed in, 1440, the people list failing too.
	{
		const { context, page } = await open(1440, true)
		const gate = await failFirstBatches(page, { owners: true })
		await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
		answer.member = await readError(page)
		answer.memberPickerDisabled = await pickerDisabled(page)
		await shot(page, 'feed-error-signed-in-1440')
		answer.memberRetry = await retryAndLoad(page, gate)
		await sleep(500)
		answer.memberPickerAfter = await pickerDisabled(page)
		await context.close()
	}

	// Signed in, 390: the first load fails, then a search's first batch fails.
	{
		const { context, page } = await open(390, true)
		const first = await failFirstBatches(page)
		await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
		answer.phone = await readError(page)
		answer.phoneOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
		await shot(page, 'feed-error-390')
		answer.phoneRetry = await retryAndLoad(page, first)
		await page.unroute(LISTING)

		const searching = await failFirstBatches(page)
		await page.getByLabel('Search prototypes').fill(search)
		answer.search = await readError(page)
		answer.searchRetry = await retryAndLoad(page, searching)
		answer.searchCards = await page.locator('article h2 a').allInnerTexts()
		await context.close()
	}

	// The other two empty states, as they are today, for the record.
	if (shots) {
		const { context, page } = await open(1440, true)
		await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
		await page.locator('article').first().waitFor({ timeout: BOOT_MS })
		await page.getByLabel('Search prototypes').fill('d2t nothing is called this')
		await page.getByText('No prototypes match').waitFor({ timeout: 20000 }).catch(() => {})
		await shot(page, 'feed-no-results-signed-in-1440')
		await context.close()

		for (const signedIn of [true, false]) {
			const { context, page } = await open(1440, signedIn)
			await page.route(LISTING, (route) =>
				route.fulfill({ contentType: 'application/json', body: JSON.stringify({ data: { items: [], next: null } }) }),
			)
			await page.route(OWNERS, (route) => route.fulfill({ contentType: 'application/json', body: '{"data": []}' }))
			await page.goto(`${ORIGIN}/feed`, { waitUntil: 'load', timeout: BOOT_MS })
			await page.getByText('No public prototypes yet').waitFor({ timeout: 20000 }).catch(() => {})
			await shot(page, `feed-first-use-${signedIn ? 'signed-in' : 'signed-out'}-1440`)
			await context.close()
		}
	}
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
