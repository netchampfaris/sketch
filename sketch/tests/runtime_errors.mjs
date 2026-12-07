// The Runtime error classes, driven headless. `test_runtime_errors.py` reads
// the JSON this prints on stdout and makes the assertions.
//
// A port of runtime/test-errors.mjs. It carries its own good tree and its own
// three-line harness, so it never breaks when another agent edits the Runtime
// sample folder.
//
//   node runtime_errors.mjs <playwright entry> <viewer url>
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, viewerUrl] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

// --------------------------------------------------------------- the harness
// The renderer's serialiser. `<` must be escaped, or the `</script>` in any
// SFC closes the JSON block early (trap 1).
function serialise(payload) {
	return JSON.stringify(payload)
		.replace(/</g, '\\u003c')
		.replace(/>/g, '\\u003e')
		.replace(/&/g, '\\u0026')
}

async function openViewer(context, files) {
	const data = serialise({
		files,
		name: 'd2t-runtime-errors',
		title: 'Runtime errors',
		slug: 'd2t-runtime-errors',
		pin: 'harness',
		is_public: false,
		is_owner: true,
		theme: 'light',
	})

	const page = await context.newPage()
	await page.route(viewerUrl, async (route) => {
		const response = await route.fetch()
		const body = await response.text()
		// One replace, and a function replacement, so `$&` in a source file is
		// not read as a back-reference.
		route.fulfill({
			status: 200,
			contentType: 'text/html; charset=utf-8',
			body: body.replace('SKETCH_DATA', () => data),
		})
	})
	await page.goto(viewerUrl, { waitUntil: 'commit' })
	await page.waitForFunction(() => window.__sketch, null, { timeout: 60000 })
	return page
}

// ----------------------------------------------------------------- good tree
const good = {
	'src/App.vue': `<script setup lang="ts">
import { Button } from 'frappe-ui'
</script>

<template>
  <div class="h-screen w-full bg-surface-base p-4 text-ink-gray-9">
    <Button label="Nothing" />
    <router-view />
  </div>
</template>
`,
	'src/router.ts': `import type { RouteRecordRaw } from 'vue-router'
import Home from './pages/Home.vue'
import About from './pages/About.vue'

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'Home', component: Home },
  { path: '/about', name: 'About', component: About },
]

export default routes
`,
	'src/data.ts': `import { ref } from 'vue'

export interface Item {
  name: string
  title: string
}

export const items = ref<Item[]>([{ name: 'one', title: 'One' }])
`,
	'src/pages/Home.vue': `<script setup lang="ts">
import { items } from '../data'
</script>

<template>
  <h1 id="home">Home</h1>
  <p v-for="item in items" :key="item.name">{{ item.title }}</p>
</template>
`,
	'src/pages/About.vue': `<template>
  <h1 id="about">About</h1>
</template>
`,
}

// --------------------------------------------------------------- the cases
// `probe` runs after the case boots. It reports the one fact the case is about.
const cases = {
	'missing-end-tag': {
		files: { ...good, 'src/pages/About.vue': '<template>\n  <div class="p-4">\n    <span>oops\n  </div>\n</template>\n' },
	},
	'ts-syntax': { files: { ...good, 'src/data.ts': 'export const items = ref<Item[]>(\n' } },
	'bad-import': {
		files: { ...good, 'src/router.ts': good['src/router.ts'].replace('./pages/About.vue', './pages/Missing.vue') },
	},
	'bad-named-import': {
		files: {
			...good,
			'src/pages/About.vue': `<script setup lang="ts">\nimport { Badgee } from 'frappe-ui'\n</script>\n<template>\n  <Badgee />\n</template>\n`,
		},
	},
	'runtime-throw': {
		files: { ...good, 'src/pages/Home.vue': '<script setup>\nnull.boom()\n</script>\n<template><div/></template>\n' },
	},
	empty: { files: {} },
	'no-app': { files: { 'src/router.ts': good['src/router.ts'], 'src/pages/About.vue': good['src/pages/About.vue'] } },

	cycle: {
		files: {
			...good,
			'src/cycle-a.ts': "import { b } from './cycle-b'\nexport const a = 'A'\nexport function fromA() {\n  return a + b()\n}\n",
			'src/cycle-b.ts': "import { a } from './cycle-a'\nexport function b() {\n  return a\n}\n",
			'src/pages/About.vue': `<script setup lang="ts">\nimport { fromA } from '../cycle-a'\nconst cycle = fromA()\n</script>\n<template>\n  <p id="cycle">{{ cycle }}</p>\n</template>\n`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			return { cycle: await page.textContent('#cycle') }
		},
	},

	vueuse: {
		files: {
			...good,
			'src/pages/About.vue': `<script setup lang="ts">\nimport { useCounter } from '@vueuse/core'\nconst { count, inc } = useCounter(1)\ninc(2)\n</script>\n<template>\n  <p id="vueuse">{{ count }}</p>\n</template>\n`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			return { counter: await page.textContent('#vueuse') }
		},
	},

	css: {
		files: {
			...good,
			'src/style.css': '#css-probe { color: rgb(1, 2, 3); }\n',
			'src/pages/About.vue': `<script setup lang="ts">\nimport '../style.css'\n</script>\n<template>\n  <p id="css-probe">styled by an imported stylesheet</p>\n</template>\n`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			return {
				colour: await page.evaluate(() => getComputedStyle(document.querySelector('#css-probe')).color),
				styleTags: await page.evaluate(() =>
					[...document.querySelectorAll('style[data-sketch-css]')].map((s) => s.dataset.sketchCss),
				),
			}
		},
	},

	// The escaping trap, end to end in a browser. Every SFC with a script block
	// ends with `</script>`, so a file that also holds one as text must survive.
	'closing-script-tag': {
		files: {
			...good,
			'src/pages/About.vue': `<script setup lang="ts">\nconst closing = '\\u003c/script\\u003e'\n</script>\n<template>\n  <p id="closing">{{ closing }}</p>\n</template>\n`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			return { closing: await page.textContent('#closing') }
		},
	},

	// Words that look like an import, in a comment, a string, a template literal
	// and template text, beside every real form: a multi-line list, both quote
	// styles, a side-effect import, `export … from` and a dynamic import.
	'import-lookalikes': {
		files: {
			...good,
			'src/note.css': '#reply { color: rgb(4, 5, 6); }\n',
			'src/extra.ts': "export const extra = 'extra'\n",
			'src/lookalike.ts': `// from "Become a partner"
/* import "nowhere" and import("nowhere") */
export { items } from './data'
export * from "./extra"
export const label = 'Reply from "the team"'
export const tpl = \`import("ghost") from "ghost"\`
`,
			'src/pages/About.vue': `<script setup lang="ts">
// from "Become a partner"
// import { Nope } from 'frappe-ui'
import {
  Badge,
  Button,
} from "frappe-ui"
import "../note.css"
import { label, tpl, extra } from '../lookalike'
import { ref } from 'vue'
const partner = { name: 'Acme' }
const lazy = ref('')
import('../data').then((m) => { lazy.value = m.items.value[0].title })
</script>
<template>
  <p id="reply">Reply from {{ partner.name }} <b>today</b></p>
  <p id="said">{{ label }} {{ tpl }} {{ extra }}</p>
  <p id="lazy">{{ lazy }}</p>
  <Badge label="badge" /><Button label="button" />
</template>
`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			await page.waitForFunction(() => document.querySelector('#lazy')?.textContent, null, { timeout: 10000 })
			return {
				reply: await page.textContent('#reply'),
				said: await page.textContent('#said'),
				lazy: await page.textContent('#lazy'),
				colour: await page.evaluate(() => getComputedStyle(document.querySelector('#reply')).color),
			}
		},
	},

	// A comment beside a component's single root element. Vite's production
	// build drops it, so the root takes the class its parent passes.
	'root-comment': {
		files: {
			...good,
			'src/components/Box.vue': '<template>\n  <!-- the box -->\n  <div id="box">box</div>\n</template>\n',
			'src/pages/About.vue': `<script setup lang="ts">\nimport Box from '../components/Box.vue'\n</script>\n<template>\n  <Box class="flex-1" />\n</template>\n`,
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			await page.waitForSelector('#box')
			return { boxClass: await page.getAttribute('#box', 'class') }
		},
	},

	// frappe-ui's spacing scale: every half step up to 19.5 and every whole
	// step up to 128.
	'half-steps': {
		files: {
			...good,
			'src/pages/About.vue': '<template>\n  <div id="half" class="size-15.5 px-4.5 py-0.5 mt-19.5 w-100">half</div>\n</template>\n',
		},
		probe: async (page) => {
			await page.evaluate(() => window.__sketchGoto('/about'))
			await page.waitForSelector('#half')
			// Tailwind writes its CSS after the page renders, so wait for the rule.
			await page.waitForFunction(() => getComputedStyle(document.querySelector('#half')).paddingLeft !== '0px', null, {
				timeout: 5000,
			}).catch(() => {})
			return await page.evaluate(() => {
				const s = getComputedStyle(document.querySelector('#half'))
				return { height: s.height, width: s.width, paddingLeft: s.paddingLeft, paddingTop: s.paddingTop, marginTop: s.marginTop }
			})
		},
	},
}

// ------------------------------------------------------------------- the run
const browser = await chromium.launch()
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
const answers = {}

for (const [name, spec] of Object.entries(cases)) {
	let page = null
	try {
		page = await openViewer(context, spec.files)
		const report = await page.evaluate(() => window.__sketch)
		answers[name] = {
			status: report.status,
			errors: report.errors || [],
			warnings: report.warnings || [],
			consoleErrors: report.consoleErrors || [],
			routes: report.routes || [],
		}
		// A case that did not boot has nothing to probe; its status says why.
		if (spec.probe && report.status === 'ok') answers[name].probe = await spec.probe(page)
	} catch (e) {
		answers[name] = { harnessError: String(e?.message || e) }
	} finally {
		if (page) await page.close()
	}
}

await browser.close()
process.stdout.write(JSON.stringify(answers))
