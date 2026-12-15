// A set whose options all look the same under the canvas's demo values is tried under the prototype's other ones.
// `test_canvas_demo.py` reads the JSON this prints on stdout and makes the assertions.
//
//   node canvas_demo.mjs <playwright entry> <esbuild> <node_modules for the bundle> <runtime/variants folder>
//
// It bundles demo.ts (`candidates`, what is tried and in what order, and `demoText`, the header's words) and hosts.ts
// (`drawHidden`, where a set no page drew is looked for), and layout.ts (`layoutPick`, the tiles that follow what it found
// under one lens) and runs them in a real page, with a render that records what it
// was asked to draw. No server is needed.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, esbuild, modules, variants] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const work = mkdtempSync(join(tmpdir(), 'canvas-demo-'))
writeFileSync(
  join(work, 'entry.ts'),
  `import { candidates, demoText, TRIES } from ${JSON.stringify(join(variants, 'demo.ts'))}\n` +
    `import { drawHidden, registerCatalog } from ${JSON.stringify(join(variants, 'hosts.ts'))}\n` +
    `import { layoutPick } from ${JSON.stringify(join(variants, 'layout.ts'))}\n` +
    'window.__demo = { candidates, demoText, TRIES, drawHidden, registerCatalog, layoutPick }\n',
)
const bundle = join(work, 'bundle.js')
execFileSync(esbuild, [join(work, 'entry.ts'), '--bundle', '--format=iife', '--platform=browser', `--outfile=${bundle}`, '--log-level=error'], {
  env: { ...process.env, NODE_PATH: modules },
})

const browser = await chromium.launch()
const page = await browser.newPage()
const errors = []
page.on('pageerror', (e) => errors.push(String(e).slice(0, 300)))
await page.setContent('<body></body>')
await page.addScriptTag({ path: bundle })

const answer = await page.evaluate(async () => {
  const { candidates, demoText, TRIES, drawHidden, registerCatalog, layoutPick } = window.__demo

  // A page's own state is declared first, then the app-wide ones; a component state (`of`), a state with one value and
  // a second copy of View as are not demo values to try.
  const states = [
    { key: 'tab', label: 'Tab', path: '/', options: ['One', 'Two', 'Three'] },
    { key: 'view-as', label: 'View as', path: '', options: ['Swarali', 'Faris', 'Guest'] },
    { key: 'role', label: 'Role', path: '', options: ['Admin', 'Guest'] },
    { key: 'data', label: 'Data', path: '', options: ['Empty', 'Full'] },
    { key: 'expanded', label: 'Expanded', path: '/', options: ['No', 'Yes'], of: 'Card/Open' },
    { key: 'solo', label: 'Solo', path: '/', options: ['Only'] },
    { key: 'view-as', label: 'View as', path: '', options: ['Swarali', 'Faris', 'Guest'] },
  ]
  // The canvas views as Faris, as an Admin; Data and the page's Tab are at their first value.
  const lens = { '::view-as': 'Faris', '::role': 'Admin' }
  const now = (id, options) => lens[id] ?? options[0]
  const order = candidates(states, now).map((d) => `${d.label}=${d.value}`)

  const texts = [
    demoText({ id: '::view-as', label: 'View as', value: 'Swarali' }),
    demoText({ id: '::viewing-as', label: 'Viewing as', value: 'Swarali' }),
    demoText({ id: '::role', label: 'Role', value: 'Guest' }),
  ]

  // A guest-only view that no page drew under the Admin role. It lives in Home.vue, listed on '/', and '/b' and '/c'
  // reach that file too. The render records each draw and finds the set only where `foundAt` says.
  registerCatalog({ tags: [], imports: {}, paths: [] }, async () => undefined)
  const tag = { file: 'src/Home.vue', name: 'Guest home', slots: [], at: [0, 0], template: [0, 0], shownIf: [] }
  const setOf = () => ({
    key: 'guest-home',
    label: 'Guest home',
    name: 'Guest home',
    file: tag.file,
    options: [{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }],
    meta: null,
    scope: '/',
    tag: 'src/Home.vue::guest-home',
    also: [],
    drawn: { at: '', key: 'guest-home', label: 'Guest home' },
    hidden: { tag, reached: true, unvisited: false, others: ['/b', '/c'] },
  })
  // A page's drawing, holding the set on '/b' when `found`.
  const drawing = (found) => {
    const sets = found ? [{ key: 'guest-home', label: 'Guest home', name: 'Guest home', file: tag.file, path: '/b', options: [] }] : []
    return { html: '', scrolls: [], sets: found ? [{ id: '/b::guest-home', x: 10, y: 20, w: 300, h: 200 }] : [], reg: { states, sets } }
  }
  // The other pages as the canvas listed them, under its lens above: neither holds the set.
  const listed = (path) => (['/b', '/c'].includes(path) ? { html: '', scrolls: [], sets: [], reg: { states, sets: [] } } : undefined)
  // `under`: the lens's own values for this search, and `drawn` the pages it already drew, when not the canvas's above.
  const search = async (foundAt, under = now, drawn = listed) => {
    const draws = []
    const render = async (path, how, demo) => {
      const value = demo ? `${demo.label}=${demo.value}` : null
      draws.push({ path, around: !!how.around, demo: value })
      return drawing(!!foundAt && foundAt.path === path && value === foundAt.demo)
    }
    const out = await drawHidden('/', setOf(), render, under, drawn)
    return { draws, out }
  }
  const nowhere = await search(null)
  const found = await search({ path: '/b', demo: 'View as=Guest' })
  // After Open page and Back, the lens views as Guest, the value it was found under above, and the canvas has drawn no
  // page under it yet: it draws on '/b' as it is.
  const asFound = await search({ path: '/b', demo: null }, (id, options) => ({ ...lens, '::view-as': 'Guest' })[id] ?? options[0], () => undefined)

  // The tiles under the lens it was found in, and under another lens, where nothing is found yet.
  const page = { path: '/', slug: 'home', title: 'Home', states: [], sets: [setOf()] }
  const tilesUnder = (found) =>
    layoutPick(
      { kind: 'set', page, key: 'guest-home' },
      { win: { w: 1200, h: 800 }, vp: { w: 1440, h: 900 }, phone: false, sizeOf: () => null, statesOf: () => null, settledOf: () => found },
    ).tiles.map((t) => ({ setRef: t.setRef, at: t.at ?? null, cacheId: t.cacheId }))
  // The canvas already drew '/b' under the Guest lens, and it holds the set: no render.
  const known = await search(null, (id, options) => ({ ...lens, '::view-as': 'Guest' })[id] ?? options[0], (path) => (path === '/b' ? drawing(true) : undefined))
  return { order, texts, tries: TRIES, nowhere, found, asFound, known, tiles: { found: tilesUnder(found.out), other: tilesUnder(undefined) } }
})
answer.errors = errors
console.log(JSON.stringify(answer))
await browser.close()
