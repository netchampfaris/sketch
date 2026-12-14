// The canvas world for one pick: one grid of tiles in canvas units (CSS px at 100% zoom). It is computed
// once per view, window size and panel state, with the largest gaps it needs, and zoom never touches it.
import { defaultOf, idOf, type DGroup, type Opt } from './state'
import { MIN_ZOOM } from './panzoom'
import type { Pick } from './picker'
import type { Crop, Settled } from './snapshot'
import type { Demo } from './demo'
import type { How, Tag } from './hosts'
import { layoutTree, parentsOf } from './tree'

export const GAP = 48
// The tile's labels, in on-screen px at the fit zoom. Above: the name row (24, it holds the ⋯), 8 below it. Under: 8, the author row (24).
export const LABEL = 32
export const AUTHOR = 32
export const PAD = 32
// The top keeps clear of the floating title pill (12 inset, 36 tall, 12 below it).
export const TOP = 60
// A heading over a section of tiles: its row (24) and the room under it (16), in on-screen px at the fit zoom.
export const HEAD = 40
// A set tile shows the set's own box with this much tile background around it. A set that draws its own card has no
// frame: its tile is the card's box, and a margin this size only bleeds outside it for the shadow (Tile.vue).
export const MARGIN = 16

// A state switch the canvas found: `options` is the flat list, first one the default. `of` is set on a component state
// ("Supplier card/Compact"); one with no set to belong to is shown on its page, under that name.
export type StateInfo = { key: string; label: string; options: string[]; groups?: DGroup[]; of?: string }
export type PageModel = {
  path: string
  slug: string
  title: string
  // Other routes of the same page component that list nothing more (picker.ts foldRoutes). Their links open this page.
  aliases: { path: string; slug: string }[]
  // A route that lists more than its component's main page: that page's path. What both list is on the main page only.
  main?: string
  states: StateInfo[]
  sets: PageSet[]
}
// A set is listed on one page only (picker.ts oncePerSet), under `key`, unique on that page, and its picks go under
// page key `scope` on the live page. `drawn`: how its tiles' render knows it, its page key ('' outside every page, or
// drawn on its own), key and label. `tag` is its file and name (state.ts rowOf), `also` the other pages that draw it.
// `hidden`: a tag no page drew as the canvas opened, listed from the source (hosts.ts). Where its tiles draw is found
// per lens (snapshot.ts Settled, read through asDrawn); `how` is set here only for a tag bound to a name only a render
// knows, drawn as it is listed.
export type PageSet = {
  key: string
  label: string
  name: string
  file: string
  options: Opt[]
  meta: Crop | null
  scope: string
  tag: string
  also: { path: string; slug: string }[]
  drawn: { at: string; key: string; label: string }
  hidden?: { tag: Tag; reached: boolean; unvisited: boolean; how?: How; others: string[] }
}
// A set's id in its tiles' render (state.ts setId).
export const refOf = (s: PageSet) => idOf(s.drawn.at, s.drawn.key)
// A set as its tiles draw it under the canvas's lens. A set no page drew takes what its search found under this lens
// (snapshot.ts Settled): what its render takes, and the id and box that render gave it. Drawn on another page, its picks
// go under that page.
export function asDrawn(set: PageSet, s: Settled | undefined): PageSet {
  if (!set.hidden || !s?.how) return set
  const drawn = s.drawn ?? set.drawn
  return { ...set, drawn, meta: 'meta' in s ? (s.meta ?? null) : set.meta, scope: s.at ? drawn.at : set.scope, hidden: { ...set.hidden, how: s.how } }
}
export type TileBox = {
  id: string
  cacheId: string
  path: string
  slug: string
  pageTitle: string
  caption: string
  // Order of the option in its set, from 1.
  n?: number
  // The username of the teammate who made this option, absent for the owner's own.
  author?: string
  // The option this tile shows, for its accessible name.
  opt?: string
  kind: 'default' | 'state' | 'set'
  // The heading this tile sits under, when it has one.
  section?: string
  stateKey?: string
  stateLabel?: string
  setKey?: string
  // The set's id in the tile's render (refOf).
  setRef?: string
  setLabel?: string
  // A state tile of one option's component states: the option the page is pinned to, by value and by label. It is clipped
  // to the set's box, as a set tile is.
  setOption?: string
  setOptionLabel?: string
  // What Make default needs to rewrite the source: the tag's name, its file and the set's options in order.
  setName?: string
  setFile?: string
  setOptions?: Opt[]
  option?: string
  isDefault?: boolean
  // Set tiles: the set's box when the page was first drawn.
  meta?: Crop
  // The option it is a take on, as written (Opt `from`). In a set drawn as a tree: the parent's tile and name, how many
  // branches hang from it, and `tree` on every tile.
  from?: string
  parent?: string
  parentLabel?: string
  branches?: number
  tree?: boolean
  // The set draws its own card (lift.ts `ownCard`): its corner radius. The tile drops its frame and shows it as it is.
  card?: string
  // A set whose options change the page elsewhere: the part of the page every tile of the set shows (zoom.ts), in
  // place of the set's own box. `at`: the page its tiles draw, when it is not `path` (a set outside every page that
  // changes nothing on the page it is listed on).
  zoom?: Crop
  at?: string
  x: number
  y: number
  w: number
  h: number
}
export type Fit = { x: number; y: number; z: number }
// `small`: a state group's label at the start of its row in one option's states, rather than a section heading.
export type Head = { text: string; x: number; y: number; small?: boolean }
// `all`: the zoom that fits the whole layout on screen, width and height. `fit` is where the view opens, which for a
// set fits the width only; `all` is how far out the view may go (Canvas.vue).
// One connector, parent to branch (their tile ids), in canvas units: the parent's bottom centre (and whether a "by …" row shows under it),
// the branch's top centre, the across between them and the corner radius. `linePath` sets the ends for the zoom.
export type Line = { child: string; parent: string; x0: number; bottom: number; author: boolean; x1: number; top: number; mid: number; r: number }
export type Layout = { tiles: TileBox[]; heads: Head[]; lines: Line[]; bounds: { w: number; h: number }; fit: Fit; all: number; invFit: number; sig: string }
export type LayoutCtx = {
  win: { w: number; h: number }
  // The room the grid has on screen.
  vp: { w: number; h: number }
  phone: boolean
  // The size of one option's own set box once it has been drawn.
  sizeOf: (cacheId: string, setRef: string) => { w: number; h: number; card?: string } | null
  // The states a drawn page declared, by tile: null until it is drawn, 'error' when it could not be.
  statesOf: (cacheId: string) => StateInfo[] | 'error' | null
  // How a set's tiles draw under the lens (snapshot.ts `Settled`): where its search found it, the box they share, the page
  // and the demo value they draw under.
  settledOf: (path: string, setKey: string) => Settled | undefined
}

// The drawing an option's own view reads its states from: the set at its full height, under the lens's demo values or
// `demo`, as its tiles draw it.
export const fullOptionId = (path: string, setKey: string, value: string, demo?: Demo) =>
  `${path}|v|${setKey}|${value}|full${demo ? `|${demo.id}=${demo.value}` : ''}`
// A set option's drawing, on its own page or on page `at`, under the lens's demo values or `demo`.
export const setOptionId = (path: string, setKey: string, value: string, at?: string, demo?: Demo) =>
  `${path}|v|${setKey}|${value}${at ? `|@${at}` : ''}${demo ? `|${demo.id}=${demo.value}` : ''}`

export type Desc = Omit<TileBox, 'x' | 'y' | 'w' | 'h'>

const empty: Layout = { tiles: [], heads: [], lines: [], bounds: { w: 0, h: 0 }, fit: { x: 0, y: 0, z: 1 }, all: 1, invFit: 1, sig: '' }

// The tiles of some state switches, in sections: one per switch, or per group of a grouped switch. A switch's first option
// is the default, so it has no tile of its own. A state that belongs to a set nobody has any more is headed by that
// set and option ("Supplier card · Compact"); `byOf` is off in a set option's own view, where that is the whole view.
function sectionsOf(states: StateInfo[], byOf: boolean) {
  const out: { title: string; picks: { s: StateInfo; o: string }[] }[] = []
  for (const s of states)
    for (const g of s.groups ?? [{ title: '', options: s.options }]) {
      const title = s.of && byOf ? s.of.replace('/', ' · ') : g.title ? `${s.label} · ${g.title}` : s.label
      const picks = g.options.filter((o) => o !== s.options[0]).map((o) => ({ s, o }))
      if (!picks.length) continue
      const last = out[out.length - 1]
      if (last?.title === title) last.picks.push(...picks)
      else out.push({ title, picks })
    }
  return out
}

function descsOf(pick: Pick, ctx: LayoutCtx): Desc[] {
  const base = (p: PageModel) => ({ path: p.path, slug: p.slug, pageTitle: p.title })
  if (pick.kind === 'set') {
    const listed = pick.page.sets.find((s) => s.key === pick.key)
    if (!listed) return []
    const p = pick.page
    const settled = ctx.settledOf(p.path, listed.key)
    const set = asDrawn(listed, settled)
    const { zoom, at, demo } = settled ?? {}
    return set.options.map((o, i) => ({
      id: setOptionId(p.path, set.key, o.value),
      cacheId: setOptionId(p.path, set.key, o.value, at, demo),
      ...base(p),
      caption: o.label,
      n: i + 1,
      opt: o.label,
      author: o.author,
      kind: 'set' as const,
      setKey: set.key,
      setRef: refOf(set),
      setLabel: set.label,
      setName: set.name,
      setFile: set.file,
      setOptions: set.options,
      option: o.value,
      from: o.from,
      isDefault: o.value === defaultOf(set.options),
      meta: set.meta ?? undefined,
      zoom: zoom ?? undefined,
      at,
    }))
  }
  const p = pick.page
  if (pick.kind === 'opt') {
    const listed = p.sets.find((s) => s.key === pick.key)
    const settled = listed && ctx.settledOf(p.path, listed.key)
    const set = listed && asDrawn(listed, settled)
    const opt = set?.options.find((o) => o.value === pick.value)
    if (!set || !opt) return []
    // Its own drawings: a state tile shows the set at its full height, the set view's tile as the page shows it.
    const cacheId = fullOptionId(p.path, set.key, opt.value, settled?.demo)
    const pin = { setKey: set.key, setRef: refOf(set), setLabel: set.label, setOption: opt.value, setOptionLabel: opt.label, meta: set.meta ?? undefined }
    const found = ctx.statesOf(cacheId)
    // Declared nothing: no tiles, and the canvas says so. Until the option has been drawn once (or if it cannot be), there
    // is this one tile: the option as it is.
    if (Array.isArray(found) && !found.length) return []
    if (!Array.isArray(found)) return [{ id: `${cacheId}|probe`, cacheId, ...base(p), caption: 'Default', opt: 'Default', kind: 'default', ...pin }]
    const first = found[0]
    const secs = sectionsOf(found, false)
    // The option as it is opens the first row, the row of the switch it is the default of.
    const out: Desc[] = [
      { id: `${cacheId}|s|${first.key}|${first.options[0]}`, cacheId, ...base(p), caption: first.options[0], opt: first.options[0], kind: 'state', stateKey: first.key, stateLabel: first.label, option: first.options[0], section: secs[0]?.title, ...pin },
    ]
    for (const sec of secs)
      for (const { s, o } of sec.picks) {
        const id = `${cacheId}|s|${s.key}|${o}`
        out.push({ id, cacheId: id, ...base(p), caption: o, opt: o, kind: 'state', stateKey: s.key, stateLabel: s.label, option: o, section: sec.title, ...pin })
      }
    return out
  }
  const out: Desc[] = [{ id: `${p.path}|default`, cacheId: `${p.path}|default`, ...base(p), caption: 'Default', kind: 'default' }]
  for (const sec of sectionsOf(p.states, true))
    for (const { s, o } of sec.picks) {
      const id = `${p.path}|s|${s.key}|${o}`
      out.push({ id, cacheId: id, ...base(p), caption: o, kind: 'state', stateKey: s.key, stateLabel: s.label, option: o, section: sec.title })
    }
  return out
}

// Runs of tiles under one heading, as index lists: consecutive descs with the same `section`.
function runsOf(descs: Desc[]) {
  const runs: number[][] = []
  descs.forEach((d, i) => (i && d.section === descs[i - 1].section ? runs[runs.length - 1].push(i) : runs.push([i])))
  return runs
}

// Each tile's size: a set's own box (its real size only once every option has been drawn, so the grid settles once)
// with the margin around it (none for a card that draws itself), else the whole window. A set that draws its own card
// says so (`card`). A set zoomed to what its options change elsewhere is that part of the page, edge to edge.
export type Dim = { w: number; h: number; card?: string }
function dimsOf(descs: Desc[], ctx: LayoutCtx): Dim[] {
  const sizes = descs.map((d) => (d.setKey ? ctx.sizeOf(d.cacheId, d.setRef!) : null))
  const known = sizes.every((s, i) => s || !descs[i].setKey)
  return descs.map((d, i) => {
    if (!d.setKey) return { w: ctx.win.w, h: ctx.win.h }
    if (d.zoom) return { w: d.zoom.w, h: d.zoom.h }
    const s = known ? sizes[i]! : d.meta ?? { w: 480, h: 320 }
    const m = s.card === undefined ? MARGIN : 0
    return { w: s.w + m * 2, h: s.h + m * 2, card: s.card }
  })
}

// The grid: sections one under another, a heading over each that has one, the same column count in all of them. Each tile
// is its own size: a row's tiles sit left to right with a gap between, sharing the row's top edge, and the row is as tall
// as its tallest tile. The grid is as wide as its widest row.
export function build(descs: Desc[], dims: Dim[], cols: number, inv: number) {
  const rowGap = GAP + (LABEL + AUTHOR) * inv
  const sections = runsOf(descs)
  const tiles: TileBox[] = []
  const heads: Head[] = []
  let y = 0
  let w = 0
  sections.forEach((sec, si) => {
    if (si) y += GAP
    if (descs[sec[0]].section) {
      heads.push({ text: descs[sec[0]].section!, x: 0, y })
      y += HEAD * inv
    }
    y += LABEL * inv
    for (let r = 0; r < sec.length; r += cols) {
      const row = sec.slice(r, r + cols)
      if (r) y += rowGap
      let x = 0
      for (const i of row) {
        tiles.push({ ...descs[i], x, y, ...dims[i] })
        x += dims[i].w + GAP
      }
      w = Math.max(w, x - GAP)
      y += Math.max(...row.map((i) => dims[i].h))
    }
    y += AUTHOR * inv
  })
  return { tiles, heads, bounds: { w, h: y } }
}

export function fitOf(b: { w: number; h: number }, ctx: LayoutCtx, byWidth: boolean): Fit {
  const { vp } = ctx
  if (ctx.phone) return { x: 16, y: TOP, z: Math.max(MIN_ZOOM, Math.min(1, (vp.w - 32) / b.w)) }
  const room = vp.h - TOP - PAD
  let z = Math.min(1, (vp.w - PAD * 2) / b.w)
  if (!byWidth) z = Math.min(z, room / b.h)
  z = Math.max(MIN_ZOOM, z)
  const fitsHeight = b.h * z <= room
  return { x: (vp.w - b.w * z) / 2, y: fitsHeight ? TOP + (room - b.h * z) / 2 : TOP, z }
}

// One option's states: one row per state group, side by side in the order they are declared, each tile its own size
// (the set at its full content height) and the row's tiles sharing its top edge. A group's name labels its row's start.
// The view opens on the start of the rows, fitted to the tallest tile when that is readable, and pans along them.
export const READABLE = 0.5
function layoutRows(descs: Desc[], ctx: LayoutCtx): Layout {
  const dims = dimsOf(descs, ctx)
  const tallest = Math.max(...dims.map((d) => d.h))
  const room = ctx.vp.h - TOP - PAD
  const z = Math.max(MIN_ZOOM, Math.min(1, Math.max(READABLE, room / tallest)))
  const fit: Fit = { x: ctx.phone ? 16 : PAD, y: TOP, z }
  const inv = 1 / z

  const rows = runsOf(descs)
  const tiles: TileBox[] = []
  const heads: Head[] = []
  let y = 0
  let w = 0
  rows.forEach((row, ri) => {
    if (ri) y += GAP
    const title = descs[row[0]].section
    if (title && rows.length > 1) {
      heads.push({ text: title, x: 0, y, small: true })
      y += HEAD * inv
    }
    y += LABEL * inv
    let x = 0
    for (const i of row) {
      tiles.push({ ...descs[i], x, y, ...dims[i] })
      x += dims[i].w + GAP
    }
    w = Math.max(w, x - GAP)
    y += Math.max(...row.map((i) => dims[i].h)) + AUTHOR * inv
  })
  const sig = `rows|${dims.map((d) => `${d.w}x${d.h}${d.card === undefined ? '' : 'c'}`).join(',')}|${ctx.vp.w}x${ctx.vp.h}|${ctx.phone}|${descs.map((d) => d.id).join(',')}`
  return { tiles, heads, lines: [], bounds: { w, h: y }, fit, all: fitOf({ w, h: y }, ctx, false).z, invFit: inv, sig }
}

export function layoutPick(pick: Pick | null, ctx: LayoutCtx): Layout {
  const descs = pick ? descsOf(pick, ctx) : []
  if (!descs.length) return empty
  if (pick?.kind === 'opt') return layoutRows(descs, ctx)
  const isSet = !!descs[0].setKey
  const dims = dimsOf(descs, ctx)
  const n = descs.length
  // A set with recorded branches is a tree (tree.ts). One with none is the grid below, as it always was.
  if (pick?.kind === 'set') {
    const up = parentsOf(descs)
    if (up.some((p) => p !== undefined)) return layoutTree(descs, dims, up, ctx)
  }

  let cols = 1
  if (!ctx.phone) {
    // A set zoomed to part of its page (zoom.ts) can be as wide as the page: as many columns as fit at full size, gaps
    // and the view's padding included, so its tiles stay readable rather than shrink to fit in a row.
    const zoom = isSet ? descs[0].zoom : undefined
    if (zoom) cols = Math.max(1, Math.min(n, Math.floor((ctx.vp.w - PAD * 2 + GAP) / (zoom.w + GAP))))
    else if (isSet) cols = Math.max(1, Math.min(n, Math.round(ctx.vp.w / 400)))
    else {
      // The column count that lets the whole grid fit at the largest zoom.
      let bestZ = -1
      for (let c = 1; c <= n; c++) {
        const z = fitOf(build(descs, dims, c, 1).bounds, ctx, false).z
        if (z >= bestZ - 0.005) {
          bestZ = Math.max(bestZ, z)
          cols = c
        }
      }
    }
  }

  // Captions keep their on-screen size at the fit zoom, so the room under a tile is sized for it: the
  // largest the layout needs. Zoom afterwards only scales this layout.
  let inv = 1
  let out = build(descs, dims, cols, inv)
  for (let i = 0; i < 4; i++) {
    inv = Math.max(1, 1 / fitOf(out.bounds, ctx, isSet).z)
    out = build(descs, dims, cols, inv)
  }
  const fit = fitOf(out.bounds, ctx, isSet)
  inv = Math.max(inv, 1 / fit.z)
  return { ...out, lines: [], fit, all: fitOf(out.bounds, ctx, false).z, invFit: inv, sig: `${cols}|${dims.map((d) => `${d.w}x${d.h}${d.card === undefined ? '' : 'c'}`).join(',')}|${n}|${ctx.vp.w}x${ctx.vp.h}|${ctx.phone}|${descs.map((d) => d.id).join(',')}` }
}
