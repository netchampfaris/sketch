// What the canvas can show, and how a pick is written in the URL: `set:<page>/<key>`, `page:<path>`, and
// `opt:<page>/<set>/<option>` for one option's component states. Everything here is plain data in, plain data out.
import type { PageModel } from './layout'
import { slugOf } from './state'

export type Pick =
  | { kind: 'set'; page: PageModel; key: string }
  | { kind: 'page'; page: PageModel }
  | { kind: 'opt'; page: PageModel; key: string; value: string }
// `options` on a set row: the values of its options, for the dot that says some of them are new.
export type PickItem = { value: string; label: string; sub?: string; short: string; group: 'sets' | 'pages'; options?: string[] }

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
export const hasItems = (p: PageModel) => p.states.length > 0 || p.sets.length > 0
const stateCount = (p: PageModel) => p.states.reduce((n, s) => n + s.options.length - 1, 0)
const size = (p: PageModel) => p.sets.length + p.states.length

export const valueOfPick = (p: Pick) =>
  p.kind === 'set' ? `set:${p.page.slug}/${p.key}` : p.kind === 'opt' ? `opt:${p.page.slug}/${p.key}/${p.value}` : `page:${p.page.path}`

export function pickItems(pages: PageModel[]): PickItem[] {
  const sets = pages.flatMap((p) =>
    p.sets.map((s) => ({ value: `set:${p.slug}/${s.key}`, label: s.label, sub: p.title, short: String(s.options.length), group: 'sets' as const, options: s.options.map((o) => o.value), path: p.path })),
  )
  const pg = pages.filter((p) => p.states.length).map((p) => ({ value: `page:${p.path}`, label: p.title, short: count(stateCount(p), 'state'), group: 'pages' as const, path: p.path }))
  return withPaths([...sets, ...pg])
}

// Two rows that would read the same (two pages with one title) each name their route in the grey sub-label.
function withPaths(rows: (PickItem & { path: string })[]): PickItem[] {
  const said = (r: PickItem) => `${r.group}|${r.label}|${r.sub ?? ''}`
  const seen = new Map<string, number>()
  for (const r of rows) seen.set(said(r), (seen.get(said(r)) ?? 0) + 1)
  return rows.map(({ path, ...r }) => (seen.get(said(r))! > 1 ? { ...r, sub: r.sub ? `${r.sub} · ${path}` : path } : r))
}

// Two routes that render one page component (`/`, and a `/demo/new` that opens a dialog as the page mounts) are one page.
// It renders from the route that lists the most; on a tie, from a route that passes the page no props (the plain one, not
// a demo of it), then the first in the router. Another route of it folds in when everything it lists is listed there, and
// its path and slug then open that page. A route that lists something more stays a page of its own, with only what it
// adds: a set or state the main page lists is listed there once. Then every page gets a slug of its own (uniqueSlugs).
export function foldRoutes(pages: PageModel[], recordOf: (p: PageModel) => { component?: unknown; props?: unknown } | undefined): PageModel[] {
  const plain = (p: PageModel) => (recordOf(p)?.props ? 0 : 1)
  const keys = (p: PageModel) => [...p.sets.map((s) => `v:${s.key}`), ...p.states.map((s) => `s:${s.key}`)]
  const componentOf = (p: PageModel) => recordOf(p)?.component
  const main = new Map<unknown, PageModel>()
  for (const p of pages) {
    const was = main.get(componentOf(p))
    if (!was || size(p) > size(was) || (size(p) === size(was) && plain(p) > plain(was))) main.set(componentOf(p), p)
  }
  const kept: PageModel[] = []
  const folded = new Map<PageModel, PageModel['aliases']>()
  for (const p of pages) {
    const m = main.get(componentOf(p))!
    const listed = new Set(keys(m))
    if (m === p || !keys(p).every((k) => listed.has(k))) kept.push(p)
    else folded.set(m, [...(folded.get(m) ?? []), { path: p.path, slug: p.slug }])
  }
  return uniqueSlugs(
    kept.map((p) => {
      const m = main.get(componentOf(p))!
      const aliases = [...p.aliases, ...(folded.get(p) ?? [])]
      if (m === p) return { ...p, aliases }
      const onMain = (s: { key: string }, list: { key: string }[]) => list.some((x) => x.key === s.key)
      return { ...p, aliases, main: m.path, sets: p.sets.filter((s) => !onMain(s, m.sets)), states: p.states.filter((s) => !onMain(s, m.states)) }
    }),
  )
}

// Pages that share a slug (one component on two routes, or two components with one title): a component's main page keeps
// it over its other routes (foldRoutes chose it); else the one that lists the most, the first in the router on a tie, so
// the links written before stay its own. Each other one takes its route path as a suffix ("gallery-demo-new") and keeps
// the old slug as an alias, so an old link to what it lists still opens.
function uniqueSlugs(pages: PageModel[]): PageModel[] {
  const beats = (p: PageModel, was: PageModel) => (!p.main !== !was.main ? !p.main : size(p) > size(was))
  const keeper = new Map<string, PageModel>()
  for (const p of pages) if (!keeper.has(p.slug) || beats(p, keeper.get(p.slug)!)) keeper.set(p.slug, p)
  const taken = new Set(pages.map((p) => p.slug))
  return pages.map((p) => {
    if (keeper.get(p.slug) === p) return p
    const base = suffixed(p.slug, p.path)
    let slug = base
    for (let n = 2; taken.has(slug); n++) slug = `${base}-${n}`
    taken.add(slug)
    return { ...p, slug, aliases: [...p.aliases, { path: p.path, slug: p.slug }] }
  })
}

const suffixed = (slug: string, path: string) => `${slug}-${slugOf(path) || 'home'}`
// Whether `slug` may name the page of route `path`, whose title slug is `was`, before uniqueSlugs has run: `was`, or the
// slug uniqueSlugs would rename it to.
export function mayName(slug: string, was: string, path: string) {
  const base = suffixed(was, path)
  return slug === was || slug === base || (slug.startsWith(`${base}-`) && /^\d+$/.test(slug.slice(base.length + 1)))
}

// The page a `set:` or `opt:` link names: by slug, else by an old slug it kept, and of those the one that lists the set.
function pageWithSet(pages: PageModel[], slug: string, key: string) {
  const named = [...pages.filter((p) => p.slug === slug), ...pages.filter((p) => p.slug !== slug && p.aliases.some((a) => a.slug === slug))]
  return named.find((p) => p.sets.some((s) => s.key === key)) ?? named[0]
}
const byPath = (pages: PageModel[], path: string) => pages.find((p) => p.path === path) ?? pages.find((p) => p.aliases.some((a) => a.path === path))
const mainOf = (pages: PageModel[], p: PageModel | undefined) => (p?.main ? pages.find((x) => x.path === p.main) : undefined)

// The view that shows a set of a route: its page's, or the main page's when the set is listed there.
export function setView(pages: PageModel[], path: string, key: string): string | null {
  const here = byPath(pages, path)
  const page = here?.sets.some((s) => s.key === key) ? here : mainOf(pages, here)
  return page ? `set:${page.slug}/${key}` : null
}

// A value that names nothing the canvas has (an old `state:` link) is no pick, and the canvas shows its default view.
export function parsePick(raw: string, pages: PageModel[]): Pick | null {
  const i = raw.indexOf(':')
  if (i < 0) return null
  const kind = raw.slice(0, i), rest = raw.slice(i + 1)
  if (kind === 'set') {
    const [slug, key] = rest.split('/')
    const page = pageWithSet(pages, slug, key)
    return page?.sets.some((s) => s.key === key) ? { kind: 'set', page, key } : null
  }
  if (kind === 'opt') {
    const [slug, key, ...value] = rest.split('/')
    const page = pageWithSet(pages, slug, key)
    const v = value.join('/')
    return page?.sets.find((s) => s.key === key)?.options.some((o) => o.value === v) ? { kind: 'opt', page, key, value: v } : null
  }
  if (kind === 'page') {
    const page = byPath(pages, rest)
    return page?.states.length ? { kind: 'page', page } : null
  }
  return null
}

// First open with nothing remembered: the current page's first set (or its main page's, when this route of it adds
// none), else the current page, else the first item.
export function fallbackPick(pages: PageModel[], path: string): string | null {
  const here = byPath(pages, path)
  const withSets = here?.sets.length ? here : mainOf(pages, here)
  if (withSets?.sets.length) return `set:${withSets.slug}/${withSets.sets[0].key}`
  if (here?.states.length) return `page:${here.path}`
  return pickItems(pages)[0]?.value ?? null
}

export function pickLabel(p: Pick) {
  return p.kind === 'page' ? p.page.title : (p.page.sets.find((s) => s.key === p.key)?.label ?? p.key)
}

export function pickSummary(p: Pick) {
  if (p.kind === 'set') return `${p.page.title} · ${count(p.page.sets.find((s) => s.key === p.key)?.options.length ?? 0, 'option')}`
  if (p.kind === 'page') return count(stateCount(p.page), 'state')
  return ''
}
