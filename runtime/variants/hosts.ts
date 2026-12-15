// The sets a Prototype's source writes, and where the canvas draws the ones no page draws as it opens. A set is one
// tag, its file and its name (state.ts rowOf), however many pages draw it. The Viewer hands over every `<Variants>` the
// compiler read (runtime-entry/compiler.js variantsIn), every file's imports and every path the source writes as text
// (boot.js catalogOf), so every tag is listed whether or not a page draws it.
import type { Component } from 'vue'
import type { Router } from 'vue-router'
import type { PageModel, PageSet } from './layout'
import { errorSnap, type RegInfo, type Settled, type Snap } from './snapshot'
import { budget, candidates, type Budget, type Demo, type Now } from './demo'
import { mergeOptions } from './extras'
import { mainFirst } from './picker'
import { humanise, rowOf, setId, slugOf, slugOfRoute, titleOfRoute } from './state'
import { drawnOf, sameOwn, zoomOf } from './zoom'

// What a tile's render takes beyond its page: every Dialog around the set open, or the tag drawn on its own. `stuck`:
// nothing drew it, and its tiles say it needs its page.
export type How = { around?: boolean; only?: Component; stuck?: boolean }
// A tag as the compiler read it. `name` is null when it is bound to something only a render knows.
export type Tag = {
  file: string
  name: string | null
  slots: string[]
  default?: string
  branches?: string
  at: [number, number]
  template: [number, number]
  shownIf: [number, number][]
}
type Route = { path: string; component?: any }
// A render, under one demo value other than the canvas's when given, or null once the canvas has closed.
type Render = (path: string, how: How, demo?: Demo) => Promise<Snap | null>
// A page as the canvas already drew it, as it is, under the lens it draws with now, if it has.
type Drawn = (path: string) => Snap | undefined
type Host = { path: string; file?: string; scope: string; page?: PageModel; route?: Route }

const catalog = {
  tags: [] as Tag[],
  imports: {} as Record<string, string[]>,
  paths: [] as string[],
  isolate: async (_t: Tag): Promise<unknown> => undefined,
}
export function registerCatalog(c: { tags: Tag[]; imports: Record<string, string[]>; paths: string[] }, isolate: (t: Tag) => Promise<unknown>) {
  Object.assign(catalog, c, { isolate })
  names.clear()
}

// A set as a render drew it, listed on the page whose picks it takes (`scope`, the render's own page key by default).
export function drawnSet(s: RegInfo['sets'][number], snap: Snap, scope = s.path): PageSet {
  const meta = snap.sets.find((m) => m.id === setId(s)) ?? null
  return { key: s.key, label: s.label, name: s.name, file: s.file, options: s.options, meta, scope, tag: rowOf(s), also: [], drawn: { at: s.path, key: s.key, label: s.label } }
}

// Lists a set on a page. Two sets of one name there (one outside every page, or a tag no page drew) are told apart the
// way Variants.vue tells twins apart: the second is "Name 2", and its rows and links say so. Its render still knows it
// by its own key and label (`drawn`).
export function listOn(sets: PageSet[], set: PageSet) {
  let n = 1
  const numbered = () => (n === 1 ? set.key : `${set.key}-${n}`)
  while (sets.some((s) => s.key === numbered())) n++
  sets.push(n === 1 ? set : { ...set, key: numbered(), label: `${set.label} ${n}` })
}

// Every tag no render drew, listed on the page whose component reaches its file through its imports: a page already
// drawn (a main page first), else a route with params, added as a page at a path the source links to. A tag in App.vue,
// or only in what App.vue imports, goes on the first page. Its tiles find where it draws as they draw (drawHidden). A
// tag bound to a name only a render knows is drawn now, the same way, to learn its name.
export async function listUndrawn(pages: PageModel[], snaps: Snap[], router: Router, render: Render) {
  const routes = router.options.routes as Route[]
  const out = [...pages]
  const drawn = snaps.flatMap((d) => d.reg.sets)
  const seen = new Set(drawn.map(rowOf))
  const hosts = hostsOf(out, router, snaps.map((d) => d.html))
  for (const tag of catalog.tags) {
    const named = tag.name !== null
    const row = rowOf({ ...tag, path: '', key: '' })
    if (named ? seen.has(row) : drawsUnnamed(tag, drawn)) continue
    const place = placeOf(tag, hosts)
    if (!place) continue
    const { host, scope, reached } = place
    const page = host.page ?? (host.page = asPage(host, out))
    // The other pages drawn that reach its file: under another demo value, it may draw on one of them and not on this one.
    const others = hosts.filter((h) => h !== host && h.page && h.file && reach(h.file).has(tag.file)).map((h) => h.path)
    const hidden = { tag, reached, unvisited: !!host.route, others }
    if (named) {
      const key = slugOf(tag.name!)
      const options = mergeOptions(
        tag.slots.map((value) => ({ value, label: humanise(value) })),
        { name: tag.name!, wrapper: false, file: tag.file, default: tag.default, branches: tag.branches },
      )
      const set = { key, label: tag.name!, name: tag.name!, file: tag.file, options, meta: null, scope, tag: row, also: [] }
      listOn(page.sets, { ...set, drawn: { at: '', key, label: tag.name! }, hidden })
      // A second tag of this name in this file is this set too (Variants.vue shares it as it draws).
      seen.add(row)
      continue
    }
    // Listed once for every lens, so it is not looked for under other demo values (`now` null).
    const found = await ladder(page.path, hidden, render, (s) => s.file === tag.file && !written(tag.file).has(s.name), null, () => undefined, budget())
    if (found === 'closed') return out
    for (const s of found?.sets ?? []) listOn(page.sets, { ...drawnSet(s, found!.snap, scope), hidden: { ...hidden, how: found!.how } })
  }
  return out
}

// Where a set no page drew shows, the first place that works: its page as it opens (a route with params, which nothing
// drew yet), that page with every dialog around the set open, each other page that reaches its file, then its page under
// another demo value (a guest-only view, under Role: Guest), there or on those other pages, then its tag on its own.
// `now`: the value each demo state has as the canvas draws, `drawn` the pages it already drew with them. Returns all it
// found, for the canvas to keep under its lens (snapshot.ts Settled): what its render takes, the id and box that render
// gave it, the demo value and page when they are not the canvas's, and what is left of its budget for the demo values
// tried on its options. Nothing works: `how.stuck`, and its tiles say so. Closed mid-search: the next canvas searches
// again.
export async function drawHidden(path: string, set: PageSet, render: Render, now: Now, drawn: Drawn): Promise<Settled | 'closed'> {
  const left = budget()
  const found = await ladder(path, set.hidden!, render, (s) => rowOf(s) === set.tag, now, drawn, left)
  if (found === 'closed') return found
  if (!found) return { how: { stuck: true } }
  const s = found.sets[0]
  const meta = found.snap.sets.find((m) => m.id === setId(s)) ?? null
  const out: Settled = { how: found.how, drawn: { at: s.path, key: s.key, label: s.label }, meta, left: left.left }
  if (found.demo) out.demo = found.demo
  if (found.at !== path) out.at = found.at
  return out
}

// An option of a set drawn on a page, or null once the canvas has closed or moved on.
type DrawOption = (path: string, value: string) => Promise<Snap | null>

// Where a set outside every page (App.vue) draws its tiles when its options change nothing on the page it is listed on:
// the first of `paths` where they change something, the part of that page they show (zoom.ts), and its options'
// drawings there, in `values` order. Null when no page does, 'closed' when the canvas closed or moved on mid-search.
export async function drawElsewhere(paths: string[], values: string[], draw: DrawOption) {
  for (const at of paths) {
    const snaps: Snap[] = []
    for (const value of values) {
      const snap = await draw(at, value)
      if (!snap) return 'closed' as const
      snaps.push(snap)
    }
    const zoom = await zoomOn(at, values, snaps, draw)
    if (zoom === 'closed') return zoom
    if (typeof zoom === 'object' && zoom) return { at, zoom, snaps }
  }
  return null
}

// The part of page `at` a set's tiles show, from its options' drawings there (`snaps`, in `values` order): its first
// option is drawn again, and what differs between the two moves by itself and never counts (zoom.ts zoomOf). 'own' when
// the options differ in their own box, so the tiles show it as it is. 'same' when nothing differs on the page, so another
// page or demo value may show more. Null when there is nothing to learn here: none drew, or the second drawing failed
// (it timed out, the page threw). 'closed' when the canvas closed or moved on.
export async function zoomOn(at: string, values: string[], snaps: (Snap | undefined)[], draw: DrawOption) {
  const d = drawnOf(snaps)
  if (!d) return null
  if (!sameOwn(d.paints)) return 'own' as const
  // Nothing differs at all, even what moves by itself: no second drawing to pay for.
  if (!zoomOf(d.paints, d.paints[0])) return 'same' as const
  const again = await draw(at, values[d.first])
  if (!again) return 'closed' as const
  if (!again.paint) return null
  return zoomOf(d.paints, again.paint) ?? ('same' as const)
}

// An option of a set drawn on a page under one demo value, or null once the canvas has closed or moved on.
type DrawUnder = (path: string, value: string, demo: Demo) => Promise<Snap | null>

// A set whose options look the same everywhere under the canvas's demo values: two of its options (`first`, `other`)
// drawn on page `at` under each other demo value in turn (demo.ts candidates of `states`), within `budget`, and the
// first value under which they differ, in their own box or anywhere on the page (zoomOn), with those two drawings. Null
// when none does, 'closed' when the canvas closed or moved on.
export async function searchDemos(at: string, first: string, other: string, states: RegInfo['states'], now: Now, budget: Budget, draw: DrawUnder) {
  for (const demo of candidates(states, now)) {
    if (budget.left < 2) break
    budget.left -= 2
    const a = await draw(at, first, demo)
    const b = await draw(at, other, demo)
    if (!a || !b) return 'closed' as const
    if (!a.paint || !b.paint || a.error || b.error) continue
    // The first drawn again keeps one render back: under the value found, the canvas draws the first again once every
    // option drew, to settle their crop (Canvas.vue settleZoom). Out of renders, it paints nothing, and tells nothing.
    const again = (path: string, value: string) => {
      if (budget.left < 2) return Promise.resolve(errorSnap('No renders left'))
      budget.left--
      return draw(path, value, demo)
    }
    const zoom = await zoomOn(at, [first, other], [a, b], again)
    if (zoom === 'closed') return zoom
    if (!zoom || zoom === 'same') continue
    if (zoom !== 'own') budget.left--
    return { demo, snaps: [a, b] }
  }
  return null
}

async function ladder(
  path: string,
  hidden: NonNullable<PageSet['hidden']>,
  render: Render,
  match: (s: RegInfo['sets'][number]) => boolean,
  now: Now | null,
  drawn: Drawn,
  budget: Budget,
) {
  type Found = { how: How; snap: Snap; sets: RegInfo['sets']; at: string; demo?: Demo }
  const check = (snap: Snap, at: string, how: How, demo?: Demo): Found | Snap => {
    const sets = snap.error ? [] : snap.reg.sets.filter(match)
    return sets.length ? { how, snap, sets, at, demo } : snap
  }
  const draw = async (at: string, how: How, demo?: Demo): Promise<Found | 'closed' | Snap> => {
    const snap = await render(at, how, demo)
    return snap ? check(snap, at, how, demo) : 'closed'
  }
  const done = (r: Found | 'closed' | Snap): r is Found | 'closed' => r === 'closed' || 'how' in r
  // In its page: as it opens, then with every dialog around it open. The demo values that page declares are what the
  // next step tries.
  let states: RegInfo['states'] = []
  for (const how of [hidden.unvisited ? {} : null, { around: true }]) {
    if (!how) continue
    const r = await draw(path, how)
    if (done(r)) return r
    if (!r.error) states = r.reg.states
  }
  // On each other page that reaches its file, as the canvas draws: under this lens it may draw there and not on its own
  // page (a value another lens found it under, now this lens's own). A page the canvas already drew under this lens
  // answers without a render: under the lens the pages were listed with, every page the canvas drew lacks it, and the
  // budget stays whole. A page it never drew (a route with params), or whose drawing failed, costs one render.
  for (const at of now ? hidden.others : []) {
    const known = drawn(at)
    if (known && !known.error) {
      const r = check(known, at, {})
      if (done(r)) return r
      continue
    }
    if (budget.left <= 0) break
    budget.left--
    const r = await draw(at, {})
    if (done(r)) return r
  }
  // In its page under another demo value, one at a time, on its page and then each other page that reaches its file, at
  // most what is left of `budget`: a page drawn for a guest, or for a person with data, beats the tag drawn on its own.
  search: for (const demo of now ? candidates(states, now) : []) {
    for (const at of [path, ...hidden.others]) {
      if (budget.left <= 0) break search
      budget.left--
      const r = await draw(at, {}, demo)
      if (done(r)) return r
    }
  }
  // Its tag on its own.
  const only = await catalog.isolate(hidden.tag).catch(() => undefined)
  if (!only) return null
  const r = await draw(path, { only: only as Component })
  return done(r) ? r : null
}

// The pages a set can be listed on, in order: the pages drawn (main pages first), then each route with params at the
// first path that fills it.
function hostsOf(pages: PageModel[], router: Router, htmls: string[]): Host[] {
  const routes = router.options.routes as Route[]
  const fileOf = (path: string) => routes.find((r) => r.path === path)?.component?.__file as string | undefined
  const drawn = mainFirst(pages).map((page) => ({ path: page.path, file: fileOf(page.path), scope: page.path, page }))
  const links = [...catalog.paths, ...htmls.flatMap((h) => [...h.matchAll(/href="#?(\/[^"#?]*)/g)].map((m) => m[1]))]
  const withParams = routes
    .filter((r) => r.component && r.path.includes(':'))
    .map((route) => ({ path: filled(route, router, links), file: route.component.__file as string | undefined, scope: route.path, route }))
  return [...drawn, ...withParams]
}

// A path that opens a route with params: the first the source writes or a page links to that the router sends to that
// route (not '/issues/new' beside '/issues/:id', nor a pattern as router.ts writes it), else a route of the same
// component with none, else the pattern itself (its params read as written).
function filled(route: Route, router: Router, links: string[]) {
  const routes = router.options.routes as Route[]
  const opens = (l: string) => !l.includes('/:') && router.resolve(l).matched.at(-1)?.path === route.path
  return links.find(opens) ?? routes.find((r) => r.component === route.component && !r.path.includes(':'))?.path ?? route.path
}

// `scope`: the page key the set's picks go under on the live page. `reached`: some page is known to draw its file.
function placeOf(tag: Tag, hosts: Host[]) {
  const inPage = hosts.find((h) => h.file && reach(h.file).has(tag.file))
  if (inPage) return { host: inPage, scope: inPage.scope, reached: true }
  const first = hosts.find((h) => h.page) ?? hosts[0]
  // App.vue, or a file only it imports, draws on every page, outside it. A file nothing imports draws nowhere.
  return first ? { host: first, scope: '', reached: reach('src/App.vue').has(tag.file) } : null
}

function asPage(host: Host, pages: PageModel[]): PageModel {
  const taken = (slug: string) => pages.some((p) => p.slug === slug || p.aliases.some((a) => a.slug === slug))
  const slug = slugOfRoute(host.route)
  const page = { path: host.path, slug: taken(slug) ? `${slug}-${slugOf(host.path) || 'home'}` : slug, title: titleOfRoute(host.route), aliases: [], states: [], sets: [] }
  pages.push(page)
  return page
}

// The names a file writes, read once per catalog.
const names = new Map<string, Set<string | null>>()
const written = (file: string) => {
  if (!names.has(file)) names.set(file, new Set(catalog.tags.filter((t) => t.file === file && t.name !== null).map((t) => t.name)))
  return names.get(file)!
}
// A tag bound to a name only a render knows is drawn when its file drew a set that is none of the file's written names.
const drawsUnnamed = (tag: Tag, drawn: RegInfo['sets']) => drawn.some((s) => s.file === tag.file && !written(tag.file).has(s.name))

// The files a component can draw: its own and every file it imports.
function reach(file: string) {
  const out = new Set<string>()
  const todo = [file]
  while (todo.length) {
    const f = todo.pop()!
    if (out.has(f)) continue
    out.add(f)
    todo.push(...(catalog.imports[f] ?? []))
  }
  return out
}
