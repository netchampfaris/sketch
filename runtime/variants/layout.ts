// The canvas world for one pick: one grid of tiles in canvas units (CSS px at 100% zoom). It is computed
// once per view, window size and panel state, with the largest gaps it needs, and zoom never touches it.
import { defaultOf, type DGroup, type Opt } from './state'
import { MIN_ZOOM } from './panzoom'
import type { Pick } from './picker'
import type { Crop } from './snapshot'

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
  states: StateInfo[]
  sets: { key: string; label: string; name: string; file: string; options: Opt[]; meta: Crop | null }[]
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
  sizeOf: (cacheId: string, setKey: string) => { w: number; h: number; card?: string } | null
  // The states a drawn page declared, by tile: null until it is drawn, 'error' when it could not be.
  statesOf: (cacheId: string) => StateInfo[] | 'error' | null
}

// The drawing an option's own view reads its states from: the set at its full height.
export const fullOptionId = (path: string, setKey: string, value: string) => `${path}|v|${setKey}|${value}|full`

type Desc = Omit<TileBox, 'x' | 'y' | 'w' | 'h'>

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
    const set = pick.page.sets.find((s) => s.key === pick.key)
    if (!set) return []
    const p = pick.page
    return set.options.map((o, i) => ({
      id: `${p.path}|v|${set.key}|${o.value}`,
      cacheId: `${p.path}|v|${set.key}|${o.value}`,
      ...base(p),
      caption: o.label,
      n: i + 1,
      opt: o.label,
      author: o.author,
      kind: 'set' as const,
      setKey: set.key,
      setLabel: set.label,
      setName: set.name,
      setFile: set.file,
      setOptions: set.options,
      option: o.value,
      from: o.from,
      isDefault: o.value === defaultOf(set.options),
      meta: set.meta ?? undefined,
    }))
  }
  const p = pick.page
  if (pick.kind === 'opt') {
    const set = p.sets.find((s) => s.key === pick.key)
    const opt = set?.options.find((o) => o.value === pick.value)
    if (!set || !opt) return []
    // Its own drawings: a state tile shows the set at its full height, the set view's tile as the page shows it.
    const cacheId = fullOptionId(p.path, set.key, opt.value)
    const pin = { setKey: set.key, setLabel: set.label, setOption: opt.value, setOptionLabel: opt.label, meta: set.meta ?? undefined }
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
// says so (`card`).
type Dim = { w: number; h: number; card?: string }
function dimsOf(descs: Desc[], ctx: LayoutCtx): Dim[] {
  const sizes = descs.map((d) => (d.setKey ? ctx.sizeOf(d.cacheId, d.setKey) : null))
  const known = sizes.every((s, i) => s || !descs[i].setKey)
  return descs.map((d, i) => {
    if (!d.setKey) return { w: ctx.win.w, h: ctx.win.h }
    const s = known ? sizes[i]! : d.meta ?? { w: 480, h: 320 }
    const m = s.card === undefined ? MARGIN : 0
    return { w: s.w + m * 2, h: s.h + m * 2, card: s.card }
  })
}

// The grid: sections one under another, a heading over each that has one, the same column count in all of them. Each tile
// is its own size: a row's tiles sit left to right with a gap between, sharing the row's top edge, and the row is as tall
// as its tallest tile. The grid is as wide as its widest row.
function build(descs: Desc[], dims: Dim[], cols: number, inv: number) {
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

function fitOf(b: { w: number; h: number }, ctx: LayoutCtx, byWidth: boolean): Fit {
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
const READABLE = 0.5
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

// ---- A set whose options record which option each is a take on: a tree, in rounds.
// Room between one round's author rows and the next round's label rows, for the connectors, in on-screen px at the fit
// zoom. A line ends 4px above the label row, and its across sits 16px above that: 12px under the round above.
const CONN = 32
const LAST_LEG = 16
// Line ends, in on-screen px at any zoom: the gap a line keeps to what it joins, and how far down the "by …" row's ink
// reaches under the tile (8px in, then centred in its 24px row: 8 + 12 + 19.5 / 2), in label px. Corners, at the fit zoom.
export const LINE_GAP = 4
export const AUTHOR_INK = 29.75
const RADIUS = 8

// Each option's parent, by index: the option its `from` names, when the set has it. One naming itself, or in a cycle,
// stands at the top; so does one whose parent is missing.
export function parentsOf(descs: { option?: string; from?: string }[]): (number | undefined)[] {
  const at = new Map(descs.map((d, i) => [d.option, i]))
  const up = descs.map((d, i) => {
    const p = d.from ? at.get(d.from) : undefined
    return p === i ? undefined : p
  })
  const cyclic = (i: number) => {
    let p = up[i]
    for (let k = 0; p !== undefined && k < up.length; k++, p = up[p]) if (p === i) return true
    return false
  }
  return up.map((p, i) => (cyclic(i) ? undefined : p))
}

// Each option's branches, by index, in the order they were made; and the top-level options split in two: `parents`, the
// ones with branches, in the order each got its first (so the newest family is last and a family never moves when
// another option gets its first branch), and `rest`, the ones with none, in the order they were made.
function familiesOf(up: (number | undefined)[]) {
  const kids = up.map(() => [] as number[])
  up.forEach((p, i) => p !== undefined && kids[p].push(i))
  const roots = up.flatMap((p, i) => (p === undefined ? [i] : []))
  const parents = roots.filter((i) => kids[i].length).sort((a, b) => kids[a][0] - kids[b][0])
  const rest = roots.filter((i) => !kids[i].length)
  return { kids, parents, rest }
}

// Rounds: the parents in a row, and each later round a row of the branches of the round above. Every option owns a
// band as wide as it or its branches, whichever is wider; its branches share its band in the order they were made, and
// it stands centred over them. Bands never overlap, so no family's lines touch another's. Families sit 2 gaps apart,
// leaves of one parent 1 gap. Starts at x 0.
function rounds(descs: Desc[], dims: Dim[], up: (number | undefined)[], kids: number[][], parents: number[], inv: number) {
  const sep = (a: number, b: number) => (kids[a].length || kids[b].length ? GAP * 2 : GAP)
  const band = new Map<number, number>()
  const inner = (i: number) => kids[i].reduce((w, k, j) => w + (j ? sep(kids[i][j - 1], k) : 0) + bandOf(k), 0)
  const bandOf = (i: number): number => {
    if (!band.has(i)) band.set(i, Math.max(dims[i].w, inner(i)))
    return band.get(i)!
  }
  // The rows, and each row's top: the tallest tile of the row above, then its author row, the lines and the labels.
  const rows: number[][] = []
  for (let row = parents; row.length; row = row.flatMap((i) => kids[i])) rows.push(row)
  const tops = [LABEL * inv]
  rows.forEach((row, d) => tops.push(tops[d] + Math.max(...row.map((i) => dims[i].h)) + (AUTHOR + CONN + LABEL) * inv))
  const at = new Map<number, { x: number; y: number }>()
  const place = (i: number, left: number, d: number) => {
    at.set(i, { x: left + (bandOf(i) - dims[i].w) / 2, y: tops[d] })
    let x = left + (bandOf(i) - inner(i)) / 2
    kids[i].forEach((k, j) => {
      if (j) x += sep(kids[i][j - 1], k)
      place(k, x, d + 1)
      x += bandOf(k)
    })
  }
  let left = 0
  parents.forEach((p, j) => {
    if (j) left += GAP * 2
    place(p, left, 0)
    left += bandOf(p)
  })
  const tiles: TileBox[] = [...at].map(([i, a]) => {
    const p = up[i]
    return { ...descs[i], x: a.x, y: a.y, ...dims[i], tree: true, branches: kids[i].length, parent: p === undefined ? undefined : descs[p].id, parentLabel: p === undefined ? undefined : descs[p].caption }
  })
  const w = Math.max(0, ...tiles.map((t) => t.x + t.w))
  const h = Math.max(0, ...tiles.map((t) => t.y + t.h)) + AUTHOR * inv
  return { tiles, bounds: { w, h } }
}

// The two zones side by side: on the left the options nobody branched from, wrapped in `cols` columns exactly as the
// grid draws a set; on the right, 2 gaps further, the parents with their trees in rounds. Top edges level.
const ZONE_GAP = GAP * 2
function zones(descs: Desc[], dims: Dim[], up: (number | undefined)[], cols: number, inv: number) {
  const { kids, parents, rest } = familiesOf(up)
  const left = rest.length ? build(rest.map((i) => descs[i]), rest.map((i) => dims[i]), cols, inv) : null
  const right = rounds(descs, dims, up, kids, parents, inv)
  const dx = left ? left.bounds.w + ZONE_GAP : 0
  const restTiles: TileBox[] = (left?.tiles ?? []).map((t) => ({ ...t, tree: true, branches: 0 }))
  // In the set's order, as every other layout keeps them: the shell walks them for the next tile.
  const order = new Map(descs.map((d, i) => [d.id, i]))
  const tiles = [...restTiles, ...right.tiles.map((t) => ({ ...t, x: t.x + dx }))].sort((a, b) => order.get(a.id)! - order.get(b.id)!)
  const byId = new Map(tiles.map((t) => [t.id, t]))
  const lines: Line[] = tiles.flatMap((t) => {
    const p = t.parent ? byId.get(t.parent) : undefined
    if (!p) return []
    return [{ child: t.id, parent: p.id, x0: p.x + p.w / 2, bottom: p.y + p.h, author: !!p.author, x1: t.x + t.w / 2, top: t.y, mid: t.y - (LABEL + LINE_GAP + LAST_LEG) * inv, r: RADIUS * inv }]
  })
  const bounds = { w: dx + right.bounds.w, h: Math.max(left?.bounds.h ?? 0, right.bounds.h) }
  return { tiles, heads: [] as Head[], lines, bounds, rest: rest.length }
}

// Where a tree too big to read whole opens, at zoom `z`: from the top-left, where a set's grid starts (left padding, the top
// row clear of the title pill), then moved only as far as it takes to show the newest option's tile whole, its name row
// and "by …" row too, clear of the pill, the toolbar and zoom pill at the bottom and the panel. Already in view: no move.
// Moving down goes on, if it must, until no name row is left in the band of the title pill: each is clear below it, or
// wholly off the top of the screen.
const BOTTOM = 64
const ROW = 24
function openOn(t: TileBox, tiles: TileBox[], ctx: LayoutCtx, z: number, inv: number): Fit {
  const side = ctx.phone ? 16 : PAD
  // How far past the room's far edge the tile reaches, at most as far as keeps its near edge in view.
  const shift = (near: number, far: number, room: number) => Math.max(0, Math.min(far * z - room, near * z))
  const x = side - shift(t.x, t.x + t.w, ctx.vp.w - side * 2)
  const down = shift(t.y - LABEL * inv, t.y + t.h + AUTHOR * inv, ctx.vp.h - BOTTOM - TOP)
  if (down <= 0) return { x, y: TOP, z }
  // Each name row's top, below the canvas's top edge on screen; moved by `by`, it sits at TOP - by + row.
  const rows = tiles.map((u) => (u.y - LABEL * inv) * z)
  const clear = (by: number) => rows.every((r) => TOP - by + r <= -ROW || TOP - by + r >= TOP - 8)
  const most = (t.y - LABEL * inv) * z
  const tries = [down, ...rows, ...rows.map((r) => r + TOP + ROW)].filter((by) => by >= down - 0.5 && by <= most + 0.5)
  const by = tries.sort((a, b) => a - b).find(clear) ?? most
  return { x, y: TOP - by, z }
}

// The whole tree on screen. A phone's grid fits its width only; a tree's whole fit counts the height too.
function wholeOf(b: { w: number; h: number }, ctx: LayoutCtx): Fit {
  const f = fitOf(b, ctx, false)
  return ctx.phone ? { ...f, z: Math.max(MIN_ZOOM, Math.min(f.z, (ctx.vp.h - TOP - PAD) / b.h)) } : f
}

function layoutTree(descs: Desc[], dims: Dim[], up: (number | undefined)[], ctx: LayoutCtx): Layout {
  // The rest wraps as the set's own grid would in this window (layoutPick): one column on a phone.
  const { rest } = familiesOf(up)
  const cols = ctx.phone ? 1 : Math.max(1, Math.min(rest.length, Math.round(ctx.vp.w / 400)))
  // Labels keep their on-screen size at the zoom the view opens at: the whole fit, never under the readable zoom.
  // Opened whole, its bottom row's "by …" stays clear of the toolbar and zoom pill as well.
  const clear = { ...ctx, vp: { w: ctx.vp.w, h: ctx.vp.h - (BOTTOM - PAD) } }
  let inv = 1
  let out = zones(descs, dims, up, cols, inv)
  for (let i = 0; i < 4; i++) {
    inv = Math.max(1, 1 / Math.max(READABLE, wholeOf(out.bounds, clear).z))
    out = zones(descs, dims, up, cols, inv)
  }
  const whole = wholeOf(out.bounds, ctx)
  const opened = wholeOf(out.bounds, clear)
  const newest = out.tiles.reduce((a, t) => ((t.n ?? 0) > (a.n ?? 0) ? t : a), out.tiles[0])
  const fit = opened.z >= READABLE ? opened : openOn(newest, out.tiles, ctx, READABLE, inv)
  inv = Math.max(inv, 1 / fit.z)
  const sig = `tree|${cols}|${dims.map((d) => `${d.w}x${d.h}${d.card === undefined ? '' : 'c'}`).join(',')}|${ctx.vp.w}x${ctx.vp.h}|${ctx.phone}|${descs.map((d, i) => `${d.id}<${up[i] ?? ''}`).join(',')}`
  return { tiles: out.tiles, heads: out.heads, lines: out.lines, bounds: out.bounds, fit, all: whole.z, invFit: inv, sig }
}

// A path through the given corners, rounded at each by up to r.
export function elbow(pts: [number, number][], r: number) {
  let d = `M${pts[0][0]} ${pts[0][1]}`
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1]
    const [cx, cy] = pts[i]
    const [nx, ny] = pts[i + 1]
    const l1 = Math.hypot(cx - px, cy - py)
    const l2 = Math.hypot(nx - cx, ny - cy)
    const k = Math.min(r, l1 / 2, l2 / 2)
    if (k < 0.5) {
      d += ` L${cx} ${cy}`
      continue
    }
    d += ` L${cx - ((cx - px) / l1) * k} ${cy - ((cy - py) / l1) * k} Q${cx} ${cy} ${cx + ((nx - cx) / l2) * k} ${cy + ((ny - cy) / l2) * k}`
  }
  const last = pts[pts.length - 1]
  return `${d} L${last[0]} ${last[1]}`
}

// A connector at zoom `z` with labels at scale `ls`: down from 4px under the parent (or its "by …" row), across, and down
// to 4px above the branch's label row. The across and the corners stay where the layout put them.
export function linePath(l: Line, z: number, ls: number) {
  const gap = LINE_GAP / z
  const y0 = l.bottom + (l.author ? AUTHOR_INK * ls : 0) + gap
  const y1 = l.top - LABEL * ls - gap
  return elbow([[l.x0, y0], [l.x0, l.mid], [l.x1, l.mid], [l.x1, y1]], l.r)
}

export function layoutPick(pick: Pick | null, ctx: LayoutCtx): Layout {
  const descs = pick ? descsOf(pick, ctx) : []
  if (!descs.length) return empty
  if (pick?.kind === 'opt') return layoutRows(descs, ctx)
  const isSet = !!descs[0].setKey
  const dims = dimsOf(descs, ctx)
  const n = descs.length
  // A set with no recorded branches is the grid below, as it always was.
  if (pick?.kind === 'set') {
    const up = parentsOf(descs)
    if (up.some((p) => p !== undefined)) return layoutTree(descs, dims, up, ctx)
  }

  let cols = 1
  if (!ctx.phone) {
    if (isSet) cols = Math.max(1, Math.min(n, Math.round(ctx.vp.w / 400)))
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
