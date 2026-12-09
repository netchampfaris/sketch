// The Prototype's frame with a script Sketch did not write, the way a proxy adds one. `test_frame_foreign_scripts.py`
// makes the Prototypes, reads the JSON this prints on stdout and makes the assertions.
//
//   node frame_foreign_scripts.mjs <playwright entry> <host> <port> <cases json> [evidence dir]
//
// Each case is { name, path, inject, probe }: `path` is a signed frame URL (the document `check` opens). With `inject`, the
// served document gets Cloudflare's bot-check script before </body>, the way the proxy appends it, and keeps every
// header the renderer sent, so the sandbox holds and the script's SecurityError really fires. With `probe`, the page
// then dispatches made-up errors and rejections, one per rule, and records which ones the Runtime counted.
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, host, port, casesJson, evidence] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const ORIGIN = `http://${host}:${port}`
const BOOT_MS = 60000
// The injected script throws from a DOMContentLoaded listener. A moment past the report lets a late error land too.
const SETTLE_MS = 1500

// Cloudflare's "JavaScript Detections" script as the proxy appends it, with a dummy ray id and token. It makes a
// hidden frame and reads its document, which an opaque origin forbids.
const INJECTED =
	"<script>(function(){function c(){var b=a.contentDocument||(a.contentWindow&&a.contentWindow.document);if(b){var d=b.createElement('script');d.innerHTML=\"window.__CF$cv$params={r:'0000000000000000',t:'MDAwMDAwMDAwMA=='};var l=window.parent.location,o;try{o=new URL(l.origin).origin}catch(e){try{o=new URL(new URL(l.href).origin).origin}catch(e){o=''}}var u='/cdn-cgi/challenge-platform/scripts/jsd/main.js?ray=0000000000000000',a=document.createElement('script');a.src=o?new URL(u,o).href:u;document.getElementsByTagName('head')[0].appendChild(a);\";b.getElementsByTagName('head')[0].appendChild(d)}}if(document.body){var a=document.createElement('iframe');a.height=1;a.width=1;a.style.position='absolute';a.style.top=0;a.style.left=0;a.style.border='none';a.style.visibility='hidden';document.body.appendChild(a);if('loading'!==document.readyState)c();else if(window.addEventListener)document.addEventListener('DOMContentLoaded',c);else{var e=document.onreadystatechange||function(){};document.onreadystatechange=function(b){e(b);'loading'!==document.readyState&&(document.onreadystatechange=e,c())}}}})();</script>"

// One made-up event per rule, dispatched in the page: `counted` is what the Runtime must do with it.
function probe(injectedLine) {
	const page = location.href.split('#')[0]
	const cases = [
		{ name: 'the injected line', error: { filename: page, lineno: injectedLine }, counted: false },
		{ name: 'the injected line after the router set a hash', error: { filename: `${page}#/`, lineno: injectedLine }, counted: false },
		{ name: "Cloudflare's second stage", error: { filename: `${location.origin}/cdn-cgi/challenge-platform/scripts/jsd/main.js`, lineno: 1 }, counted: false },
		{ name: 'an extension script', error: { filename: 'chrome-extension://abcdefgh/inject.js', lineno: 3 }, counted: false },
		{ name: 'an inline handler the Prototype added', error: { filename: `${page}#/`, lineno: 1 }, counted: true },
		{ name: 'the page URL past the injected script', error: { filename: page, lineno: injectedLine + 20 }, counted: true },
		{ name: "the Prototype's own file on the injected line", error: { filename: 'src/App.vue', lineno: injectedLine }, counted: true },
		{ name: 'a script the Prototype added', error: { filename: '', lineno: 1 }, counted: true },
		{ name: "the Runtime's own bundle", error: { filename: `${location.origin}/sketch-runtime/x/vue.js`, lineno: 7 }, counted: true },
		{ name: 'a rejection from the second stage', reason: { message: 'p1', stack: `Error: p1\n    at f (${location.origin}/cdn-cgi/challenge-platform/scripts/jsd/main.js:1:200)` }, counted: false },
		{ name: 'a rejection from an extension', reason: { message: 'p2', stack: 'g@moz-extension://abcdefgh/inject.js:4:1' }, counted: false },
		{ name: "a rejection from the Prototype's file", reason: { message: 'p3', stack: `Error: p3\n    at eval (src/App.vue:5:3)\n    at f (${location.origin}/cdn-cgi/x.js:1:1)` }, counted: true },
		{ name: 'a rejection with no stack', reason: 'p4', counted: true },
	]
	const errors = window.__sketch.errors
	return cases.map((c) => {
		const before = errors.length
		const message = `probe: ${c.name}`
		if (c.error) window.dispatchEvent(new ErrorEvent('error', { message, ...c.error }))
		else window.dispatchEvent(new PromiseRejectionEvent('unhandledrejection', { promise: Promise.resolve(), reason: c.reason }))
		return { name: c.name, want: c.counted, got: errors.length > before }
	})
}

// A document the test fulfils counts as public, so Chromium's local network checks would block every Runtime asset
// it asks the loopback server for. The real frame is fetched from the same server as its assets, so they never apply.
const browser = await chromium.launch({
	args: [
		`--host-resolver-rules=MAP ${host} 127.0.0.1`,
		'--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights',
	],
})
const answers = {}
try {
	for (const { name, path, inject, probe: probing } of JSON.parse(casesJson)) {
		const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
		const page = await context.newPage()
		const answer = { pageErrors: [] }
		answers[name] = answer
		page.on('pageerror', (e) => answer.pageErrors.push(String(e.message || e).slice(0, 300)))
		const url = ORIGIN + path
		await page.route(url, async (route) => {
			const response = await route.fetch()
			let body = await response.text()
			if (inject) {
				body = body.replace('</body>', () => `  ${INJECTED}\n  </body>`)
				answer.injectedLine = body.slice(0, body.indexOf(INJECTED)).split('\n').length
			}
			// Every header the renderer sent, the sandbox first. The body is decoded text now, so its encoding and
			// length go.
			const headers = { ...response.headers() }
			delete headers['content-encoding']
			delete headers['content-length']
			answer.csp = headers['content-security-policy'] || ''
			route.fulfill({ status: response.status(), headers, body })
		})
		try {
			await page.goto(url, { waitUntil: 'commit' })
			await page.waitForFunction(() => window.__sketch, null, { timeout: BOOT_MS })
			await page.waitForTimeout(SETTLE_MS)
			Object.assign(
				answer,
				await page.evaluate(() => ({
					origin: String(window.origin),
					status: window.__sketch.status,
					errors: window.__sketch.errors,
					heading: document.querySelector('.sk-status p')?.textContent || null,
					app: document.getElementById('app')?.innerText.slice(0, 300) || '',
				})),
			)
			if (evidence) await page.screenshot({ path: `${evidence}/evidence-frame-foreign-${name}.png` })
			if (probing) answer.probe = await page.evaluate(probe, answer.injectedLine)
		} catch (e) {
			answer.harnessError = String(e?.stack || e).slice(0, 2000)
		}
		await context.close()
	}
} finally {
	await browser.close()
}
console.log(JSON.stringify(answers))
