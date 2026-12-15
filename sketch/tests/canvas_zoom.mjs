// A set whose own box looks the same in every option zooms its tiles to what changes elsewhere on the page.
// `test_canvas_zoom.py` reads the JSON this prints on stdout and makes the assertions.
//
//   node canvas_zoom.mjs <playwright entry> <esbuild> <node_modules for the bundle> <runtime/variants folder>
//
// It bundles zoom.ts (`paintOf`, what a page paints, and `zoomOf`, the crop), layout.ts (`layoutPick`, the columns) and
// hosts.ts (`drawElsewhere`, the other pages a set outside every page tries, with a draw that paints pages given here)
// and runs them in a real page, so `paintOf` reads real boxes and computed styles. No server is needed.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [, , playwrightEntry, esbuild, modules, variants] = process.argv
const { chromium } = await import(pathToFileURL(playwrightEntry).href)

const work = mkdtempSync(join(tmpdir(), 'canvas-zoom-'))
writeFileSync(
  join(work, 'entry.ts'),
  `import { paintOf, zoomOf } from ${JSON.stringify(join(variants, 'zoom.ts'))}\n` +
    `import { layoutPick } from ${JSON.stringify(join(variants, 'layout.ts'))}\n` +
    `import { drawElsewhere } from ${JSON.stringify(join(variants, 'hosts.ts'))}\n` +
    'window.__zoom = { paintOf, zoomOf, layoutPick, drawElsewhere }\n',
)
const bundle = join(work, 'bundle.js')
execFileSync(esbuild, [join(work, 'entry.ts'), '--bundle', '--format=iife', '--platform=browser', `--outfile=${bundle}`, '--log-level=error'], {
  env: { ...process.env, NODE_PATH: modules },
})

// Every page: the set's own switch, the same in every option, and a 1200 by 800 page around it.
const W = 1200
const H = 800
const own = '<button id="own" style="position:absolute;left:20px;top:20px;width:120px;height:32px;background:#eee;border:1px solid #999">Switch</button>'
const at = (x, y, html, style = '') => `<div style="position:absolute;left:${x}px;top:${y}px;${style}">${html}</div>`

// A grid of cards; card 10 shows `status`, and a clock in the corner shows `clock` when given.
function cards(status, clock) {
  let html = own
  for (let i = 0; i < 16; i++) {
    const x = 220 + (i % 4) * 250
    const y = 100 + Math.floor(i / 4) * 130
    const text = i === 10 ? `<span id="spot">${status}</span>` : `Card ${i}`
    html += at(x, y, text, 'width:240px;height:120px;background:#f4f4f4;border:1px solid #ddd')
  }
  if (clock) html += at(1040, 740, clock, 'font-family:monospace')
  return html
}
// A list of rows, with a banner above them when `banner`: the rows only slide down.
function rows(banner) {
  let list = banner ? '<div id="banner" style="height:40px;background:#fde68a">Heads up</div>' : ''
  for (let i = 0; i < 20; i++) list += `<div style="height:28px;border-bottom:1px solid #eee">Row ${i}</div>`
  return own + at(220, 100, list, 'width:700px')
}
// A count, with a dialog drawn over it when `dialog`.
function covered(count, dialog) {
  const over = dialog ? at(200, 200, 'Dialog', 'z-index:10;width:500px;height:300px;background:#fff') : ''
  return own + at(300, 300, `Count ${count}`) + over
}
// Text in every part of the page, all of it different in each option.
function everywhere(word) {
  let html = own
  for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) html += at(40 + c * 145, 80 + r * 90, `${word} ${r}-${c}`)
  return html
}

const pages = {
  spot: [cards('Draft'), cards('Live')],
  slide: [rows(false), rows(true)],
  covered: [covered(3, true), covered(4, true)],
  uncovered: [covered(3, false), covered(4, false)],
  most: [everywhere('Alpha'), everywhere('Beta')],
}
// The first option drawn twice: the clock moved on between the two, by itself.
const ticking = { options: [cards('Draft', '10:01'), cards('Live', '10:02')], again: cards('Draft', '10:03') }
// The other pages a set outside every page may draw on, by its two options: one where nothing changes, one where
// something does, one where its own switch differs.
const elsewhere = {
  '/same': { a: cards('Draft'), b: cards('Draft') },
  '/changes': { a: cards('Draft'), b: cards('Live') },
  '/fails': { a: cards('Draft'), b: cards('Live') },
  '/own': { a: cards('Draft'), b: cards('Draft').replace('>Switch<', '>Toggle<') },
}

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const errors = []
page.on('pageerror', (e) => errors.push(String(e).slice(0, 300)))
await page.setContent(`<body style="margin:0"><div id="root" style="position:relative;width:${W}px;height:${H}px;overflow:hidden;font:14px/20px sans-serif"></div></body>`)
await page.addScriptTag({ path: bundle })

const answer = await page.evaluate(
  async ({ pages, ticking, elsewhere, W, H }) => {
    const { paintOf, zoomOf, layoutPick, drawElsewhere } = window.__zoom
    const root = document.getElementById('root')
    const boxOf = (id) => {
      const el = document.getElementById(id)
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.left, y: r.top, w: r.width, h: r.height }
    }
    // Each option drawn, the first once more, and where the parts the case names sat in the last option.
    const paint = (html) => {
      root.innerHTML = html
      return paintOf(root, [document.getElementById('own')])
    }
    const cropOf = (options, again = options[0]) => {
      const paints = options.map(paint)
      const crop = zoomOf(paints, paint(again))
      paint(options[options.length - 1])
      return { crop, spot: boxOf('spot'), banner: boxOf('banner') }
    }
    const crops = Object.fromEntries(Object.entries(pages).map(([k, options]) => [k, cropOf(options)]))
    crops.ticking = cropOf(ticking.options, ticking.again)
    // The same options with a first option that drew the same twice: the clock counts as a change.
    crops.still = cropOf(ticking.options)

    // A set of three options, its tiles zoomed to `zoom` (or not), in a view `vp` wide: each tile's x, and the fit.
    const options = ['a', 'b', 'c'].map((value) => ({ value, label: value.toUpperCase() }))
    const set = { key: 'k', label: 'K', name: 'K', file: '', options, meta: { x: 0, y: 0, w: 200, h: 100 }, scope: '/', drawn: { at: '/', key: 'k', label: 'K' } }
    const model = { path: '/', slug: 'home', title: 'Home', states: [], sets: [set] }
    const columns = (zoom, vp) => {
      const out = layoutPick(
        { kind: 'set', page: model, key: 'k' },
        {
          win: { w: W, h: H },
          vp: { w: vp, h: 900 },
          phone: false,
          sizeOf: () => ({ w: 200, h: 100 }),
          statesOf: () => null,
          settledOf: () => (zoom ? { zoom } : undefined),
        },
      )
      return { xs: out.tiles.map((t) => t.x), widths: out.tiles.map((t) => t.w), z: out.fit.z }
    }
    const layouts = {
      wide: columns({ x: 0, y: 0, w: 680, h: 320 }, 1066),
      narrow: columns({ x: 0, y: 0, w: 300, h: 320 }, 1066),
      unzoomed: columns(null, 1066),
    }
    // drawElsewhere over `paths`, with a draw that paints `elsewhere`'s pages and records each draw. `failAgain`: the page
    // whose second drawing of the first option fails; `closeAfter`: the draws before the canvas closes.
    const search = async (paths, { failAgain, closeAfter } = {}) => {
      const draws = []
      const draw = async (path, value) => {
        if (closeAfter !== undefined && draws.length >= closeAfter) return null
        draws.push(`${path}:${value}`)
        const snap = { html: '', scrolls: [], sets: [], reg: { states: [], sets: [] } }
        if (path === failAgain && draws.filter((d) => d.startsWith(path)).length > 2) return { ...snap, error: 'Timed out while drawing' }
        return { ...snap, paint: paint(elsewhere[path][value]) }
      }
      const out = await drawElsewhere(paths, ['a', 'b'], draw)
      return { at: out && out !== 'closed' ? out.at : out, zoom: out && out !== 'closed' ? out.zoom : null, draws }
    }
    const searches = {
      second: await search(['/same', '/changes']),
      failed: await search(['/fails', '/changes'], { failAgain: '/fails' }),
      own: await search(['/own', '/changes']),
      closed: await search(['/same', '/changes'], { closeAfter: 1 }),
      none: await search(['/same']),
    }
    return { crops, layouts, searches, page: { w: W, h: H } }
  },
  { pages, ticking, elsewhere, W, H },
)
answer.errors = errors
console.log(JSON.stringify(answer))
await browser.close()
