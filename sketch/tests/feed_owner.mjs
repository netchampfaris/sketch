// /feed?owner=<username> in a real browser, with the feed read in batches.
// `test_feed_owner.py` writes the Prototypes, reads the JSON this prints on stdout and makes the assertions.
//
//   node feed_owner.mjs <playwright entry> <host> <port> <sid> <owner with many> <owner with few>
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, sid, many, few] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
const answer = {}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ args: [`--host-resolver-rules=MAP ${host} 127.0.0.1`] })

async function open(signedIn, width = 1280) {
	const context = await browser.newContext({ viewport: { width, height: 800 } })
	if (signedIn) await context.addCookies([{ name: 'sid', value: sid, url: ORIGIN }])
	const page = await context.newPage()
	const reads = []
	page.on('request', (r) => r.url().includes('sketch.api.public_prototypes') && reads.push(r.url()))
	page.on('pageerror', (e) => (answer.errors ??= []).push(String(e).slice(0, 300)))
	page.on('console', (m) => {
		// A signed-out visitor's session read answers 403 on every page. That is the Guest, not a fault.
		if (m.type() === 'error' && !m.text().includes('403')) (answer.errors ??= []).push(m.text().slice(0, 300))
	})
	return { context, page, reads }
}

const cards = (page) => page.locator('article').count()
const links = (page) => page.locator('article h2 a').evaluateAll((as) => as.map((a) => a.getAttribute('href')))
const bottom = (page) =>
	page.evaluate(() => {
		let node = [...document.querySelectorAll('article')].at(-1)
		while (node && !/(auto|scroll)/.test(getComputedStyle(node).overflowY)) node = node.parentElement
		;(node ?? document.scrollingElement).scrollTop = 1e9
	})

// A scroll that asked for nothing, with no placeholders left, is the end.
async function toEnd(page, reads) {
	for (let i = 0; i < 40; i++) {
		const before = reads.length
		await bottom(page)
		await sleep(1000)
		if (reads.length === before && (await page.locator('[data-feed-placeholder]').count()) === 0) break
	}
}

async function boot(page, path) {
	await page.goto(`${ORIGIN}${path}`, { waitUntil: 'load', timeout: BOOT_MS })
	await page.locator('article').first().waitFor({ timeout: BOOT_MS })
	await sleep(600)
}

/** The owner header: the name, then the count under it. A card's title is an h2 too, so cards are left out. */
const header = (page) =>
	page.locator('h2').evaluateAll((hs) =>
		hs.filter((h) => !h.closest('article')).flatMap((h) => [h.textContent.trim(), h.nextElementSibling?.textContent.trim()]),
	)

try {
	// Signed out, an owner in the address: the picker, the owner's header and their whole set past one batch.
	{
		const { context, page, reads } = await open(false)
		await boot(page, `/feed?owner=${many}`)
		answer.guest = {
			toolbar: await page.getByLabel('Search prototypes').count(),
			header: await header(page),
			first: await cards(page),
			firstReads: reads.length,
		}
		await toEnd(page, reads)
		const hrefs = await links(page)
		answer.guest.end = hrefs.length
		answer.guest.unique = new Set(hrefs).size
		answer.guest.onlyThatOwner = hrefs.every((href) => href.startsWith(`/u/${many}/`))
		await context.close()
	}

	// An owner with two: a short first batch, and no later read.
	{
		const { context, page, reads } = await open(false)
		await boot(page, `/feed?owner=${few}`)
		await bottom(page)
		await sleep(1200)
		answer.few = { cards: await cards(page), header: await header(page), reads: reads.length }
		await context.close()
	}

	// An owner nobody has is ignored: the feed shows everyone, with no toolbar for a signed-out visitor.
	{
		const { context, page } = await open(false)
		await boot(page, '/feed?owner=d2t-nobody-has-this-name')
		answer.unknown = {
			first: await cards(page),
			header: (await header(page)).length,
			toolbar: await page.getByLabel('Search prototypes').count(),
		}
		await context.close()
	}

	// Signed in: pick an owner from the picker, search inside them, then take the pick out with "Everyone".
	{
		const { context, page, reads } = await open(true)
		await boot(page, '/feed')
		await page.locator('button', { hasText: 'Created by' }).first().click()
		await page.getByText('Sketch Test ownmany', { exact: true }).first().click()
		await page.waitForFunction(() => location.search.includes('owner='), null, { timeout: 20000 })
		await sleep(1200)
		answer.member = { pickedUrl: new URL(page.url()).pathname + new URL(page.url()).search }
		await toEnd(page, reads)
		answer.member.pickedEnd = (await links(page)).length

		await page.getByLabel('Search prototypes').fill('many 07')
		await sleep(1500)
		answer.member.searchAndOwner = await page.locator('article h2 a').allInnerTexts()
		await page.getByLabel('Search prototypes').fill('')
		await sleep(1200)

		await page.locator('button', { hasText: 'Sketch Test ownmany' }).first().click()
		await page.getByText('Everyone', { exact: true }).first().click()
		await page.waitForFunction(() => !location.search.includes('owner='), null, { timeout: 20000 })
		await sleep(1200)
		answer.member.clearedUrl = new URL(page.url()).pathname + new URL(page.url()).search
		answer.member.clearedFirst = await cards(page)
		await context.close()
	}

	// Phone width, an owner picked.
	{
		const { context, page } = await open(false, 390)
		await boot(page, `/feed?owner=${many}`)
		answer.phoneOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
		await context.close()
	}
	answer.errors ??= []
} finally {
	await browser.close()
}

process.stdout.write(JSON.stringify(answer))
