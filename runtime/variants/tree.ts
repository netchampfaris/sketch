// The canvas world for a set whose options record which option each is a take on: a tree, in rounds, beside the options
// with no branches. layout.ts `layoutPick` sends a set here once one option has a parent; the grid's own pieces come from
// there. Nothing here reads them while the modules load, so the two can import each other.
import { MIN_ZOOM } from './panzoom'
import { AUTHOR, build, fitOf, GAP, LABEL, PAD, READABLE, TOP } from './layout'
import type { Desc, Dim, Fit, Head, Layout, LayoutCtx, Line, TileBox } from './layout'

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
function zones(descs: Desc[], dims: Dim[], up: (number | undefined)[], cols: number, inv: number) {
  const { kids, parents, rest } = familiesOf(up)
  const left = rest.length ? build(rest.map((i) => descs[i]), rest.map((i) => dims[i]), cols, inv) : null
  const right = rounds(descs, dims, up, kids, parents, inv)
  const dx = left ? left.bounds.w + GAP * 2 : 0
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

export function layoutTree(descs: Desc[], dims: Dim[], up: (number | undefined)[], ctx: LayoutCtx): Layout {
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
