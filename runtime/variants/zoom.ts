// A set whose options change something elsewhere on the page (a switch that only sets a shared value, a `<Variants>`
// whose own box looks the same in every option): its tiles show the page around what changes, all cropped to one box.
//
// Each render of a set option lists what paints on the whole page as it opens (`paintOf`): every element that paints
// something (text, a fill, an edge, an image or icon, a field), as a hash of what it paints and its box. Comparing the
// lists of every option finds what differs, much like a pixel diff, but read from the DOM, so the same page gives the
// same answer every time. Three things that look like change are not:
// - Content that only slid: when an option makes a row taller, everything below it moves down by the same amount. A
//   thing found again at the same place shifted by such a slide is the same thing.
// - A box that grew or shrank (a card, a panel): only the strips it newly covers, or no longer covers, change.
// - What sits under an opaque overlay (a popover, a dialog): it does not show, so it does not count.
import type { Crop, Snap } from './snapshot'

// The grid the change is measured on, in px.
export const CELL = 8
// The page around the change that the crop keeps, so you still see where you are.
export const PAD = 48
// A change that covers more than this share of the page is the whole page: there is nothing to zoom into.
export const MOST = 0.5
// The crop is never narrower or shorter than this (the page allowing), so a thin change still shows what is around it.
export const MIN = 320
// A move counts as a slide when at least this many things, and this share of what shows, move by it together.
const SLID_MIN = 8
const SLID_SHARE = 0.2

// One thing that paints: `s` a hash of what it paints, its box on the page, `c` the part of it that shows (null: none,
// clipped away or under an overlay).
type Item = { s: number; x0: number; y0: number; x1: number; y1: number; c: Box | null }
// `own`: a hash of what the set's own elements paint, where they paint it in their own box: options whose `own` match look
// the same in their own box.
export type Paint = { w: number; h: number; items: Item[]; own: number }

const FNV = 2166136261
const mix = (h: number, n: number) => Math.imul(h ^ n, 16777619) >>> 0
function hashStr(s: string, h = FNV) {
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  return h >>> 0
}

const clear = (c: string) => c === 'transparent' || /(,|\/)\s*0(\.0+)?\s*\)$/.test(c)
const opaque = (c: string) => !clear(c) && !/(,|\/)\s*0?\.\d+\s*\)$/.test(c)
const SIDES = ['Top', 'Right', 'Bottom', 'Left'] as const
const LEAF = new Set(['svg', 'img', 'input', 'textarea', 'select', 'canvas', 'video', 'iframe', 'picture'])
const SKIP = new Set(['script', 'style', 'template', 'noscript'])

// What an element paints itself, as text, or '' when it paints nothing.
function sigOf(el: Element, cs: CSSStyleDeclaration, tag: string): string {
  const parts: string[] = []
  let text = ''
  for (const n of el.childNodes) if (n.nodeType === 3) text += n.nodeValue
  text = text.replace(/\s+/g, ' ').trim()
  if (text) parts.push('t', text, cs.color, cs.fontSize, cs.fontWeight, cs.fontStyle, cs.fontFamily, cs.textDecorationLine, cs.textAlign)
  if (!clear(cs.backgroundColor) || cs.backgroundImage !== 'none') parts.push('b', cs.backgroundColor, cs.backgroundImage, cs.borderRadius)
  for (const s of SIDES) {
    const style = cs[`border${s}Style`]
    if (style !== 'none' && style !== 'hidden' && parseFloat(cs[`border${s}Width`]) > 0 && !clear(cs[`border${s}Color`]))
      parts.push(s, style, cs[`border${s}Width`], cs[`border${s}Color`])
  }
  if (cs.boxShadow !== 'none') parts.push('s', cs.boxShadow)
  if (tag === 'svg') parts.push('svg', el.innerHTML, cs.color, cs.fill, cs.stroke)
  else if (tag === 'img') parts.push('img', (el as HTMLImageElement).currentSrc || el.getAttribute('src') || '')
  else if (tag === 'input' || tag === 'textarea' || tag === 'select')
    parts.push(tag, (el as HTMLInputElement).value ?? '', el.getAttribute('placeholder') ?? '', String((el as HTMLInputElement).checked ?? ''))
  else if (LEAF.has(tag)) parts.push(tag)
  return parts.join('\u0001')
}

type Box = { x0: number; y0: number; x1: number; y1: number }
const cut = (a: Box, b: Box): Box => ({ x0: Math.max(a.x0, b.x0), y0: Math.max(a.y0, b.y0), x1: Math.min(a.x1, b.x1), y1: Math.min(a.y1, b.y1) })
const empty = (b: Box) => b.x1 <= b.x0 || b.y1 <= b.y0
const inside = (a: Box, b: Box) => a.x0 >= b.x0 && a.y0 >= b.y0 && a.x1 <= b.x1 && a.y1 <= b.y1

// The page in `root` as it paints now. `own`: the set's own elements.
export function paintOf(root: HTMLElement, own: Element[]): Paint {
  const w = root.offsetWidth
  const h = root.offsetHeight
  const fr = root.getBoundingClientRect()
  const k = w ? fr.width / w : 1
  const ownSet = new Set(own)
  let ownHash = FNV
  let ownAt: { x: number; y: number } | null = null
  const win: Box = { x0: 0, y0: 0, x1: w, y1: h }
  const found: { item: Item; el: Element }[] = []
  // Boxes drawn over the page with a solid fill (a popover, a dialog, a menu): what lies under one, outside it, is hidden.
  const covers: { box: Box; el: Element }[] = []

  const boxOf = (el: Element): Box => {
    const r = el.getBoundingClientRect()
    const x0 = Math.round((r.left - fr.left) / k)
    const y0 = Math.round((r.top - fr.top) / k)
    return { x0, y0, x1: x0 + Math.round(r.width / k), y1: y0 + Math.round(r.height / k) }
  }

  // `layer`: the box drawn over the page that `el` sits in (fixed or absolute, stacked above it), if any.
  const walk = (el: Element, clip: Box, inOwn: boolean, layer: Element | null) => {
    const tag = el.localName
    if (SKIP.has(tag)) return
    const cs = getComputedStyle(el)
    if (cs.display === 'none' || parseFloat(cs.opacity) < 0.01) return
    const mine = inOwn || ownSet.has(el)
    if ((cs.position === 'fixed' || cs.position === 'absolute') && cs.zIndex !== 'auto' && +cs.zIndex > 0) layer ??= el
    const box = boxOf(el)
    // A fixed box is clipped by the window only.
    const at = cs.position === 'fixed' ? win : clip
    if (cs.visibility === 'visible') {
      const sig = sigOf(el, cs, tag)
      if (sig) {
        const s = hashStr(sig)
        const c = cut(box, at)
        found.push({ item: { s, ...box, c: empty(c) ? null : c }, el })
        if (mine) {
          ownAt ??= { x: box.x0, y: box.y0 }
          ownHash = mix(mix(mix(mix(mix(ownHash, s), box.x0 - ownAt.x), box.y0 - ownAt.y), box.x1 - box.x0), box.y1 - box.y0)
        }
        if (layer && opaque(cs.backgroundColor) && !empty(c) && c.x1 - c.x0 >= 32 && c.y1 - c.y0 >= 32) covers.push({ box: c, el: layer })
      }
    }
    if (LEAF.has(tag)) return
    const inner = cs.overflowX !== 'visible' || cs.overflowY !== 'visible' ? cut(at, box) : at
    for (const ch of el.children) walk(ch, inner, mine, layer)
  }
  for (const ch of root.children) walk(ch, win, false, null)
  for (const { item, el } of found)
    if (item.c && covers.some((o) => !o.el.contains(el) && !el.contains(o.el) && inside(item.c!, o.box))) item.c = null
  return { w, h, items: found.map((f) => f.item), own: ownHash }
}

// The paint lists of a set's drawings once every one has drawn, and `first`, the index of the first drawing that has one:
// the option to draw again. Null until then, or when none has one.
export function drawnOf(snaps: (Snap | undefined)[]) {
  if (!snaps.every(Boolean)) return null
  const has = (s: Snap | undefined) => !!s?.paint && !s.error
  const first = snaps.findIndex(has)
  return first < 0 ? null : { paints: snaps.filter(has).map((s) => s!.paint!), first }
}

// Every option paints the same in its own box, and they can be compared: what the set changes is elsewhere, if anywhere.
export const sameOwn = (paints: Paint[]) =>
  paints.length > 1 && paints.every((p) => p.own === paints[0].own && p.w === paints[0].w && p.h === paints[0].h)

// What in `a` is not in `b`: the parts of the page where `a` shows something `b` does not, as boxes.
function changed(a: Paint, b: Paint): Box[] {
  const at = new Map<string, number[]>()
  const across = new Map<string, Item[]>()
  const down = new Map<string, Item[]>()
  const add = <T>(m: Map<string, T[]>, key: string, v: T) => (m.get(key) ?? m.set(key, []).get(key)!).push(v)
  for (const it of b.items) {
    add(at, `${it.s}|${it.x0}|${it.x1}|${it.y1 - it.y0}`, it.y0)
    add(across, `${it.s}|${it.x0}|${it.x1}`, it)
    add(down, `${it.s}|${it.y0}|${it.y1}`, it)
  }
  const ys = (it: Item) => at.get(`${it.s}|${it.x0}|${it.x1}|${it.y1 - it.y0}`) ?? []
  // The slides: moves down or up that enough of what shows makes together.
  const moves = new Map<number, number>()
  const shown = a.items.filter((it) => it.c)
  for (const it of shown) {
    const y = ys(it)
    if (y.includes(it.y0)) continue
    for (const d of new Set(y.map((v) => v - it.y0))) moves.set(d, (moves.get(d) ?? 0) + 1)
  }
  const slides = [...moves].filter(([, n]) => n >= Math.max(SLID_MIN, SLID_SHARE * shown.length)).map(([d]) => d)
  const out: Box[] = []
  for (const it of shown) {
    const y = ys(it)
    if (y.includes(it.y0) || slides.some((d) => y.includes(it.y0 + d))) continue
    const c = it.c!
    // The same thing, grown or shrunk along one side: only the strips between its edges.
    const tall = (across.get(`${it.s}|${it.x0}|${it.x1}`) ?? []).find((o) => o.y0 < it.y1 && it.y0 < o.y1)
    const wide = (down.get(`${it.s}|${it.y0}|${it.y1}`) ?? []).find((o) => o.x0 < it.x1 && it.x0 < o.x1)
    const strips: Box[] = tall
      ? [{ ...c, y0: Math.min(it.y0, tall.y0), y1: Math.max(it.y0, tall.y0) }, { ...c, y0: Math.min(it.y1, tall.y1), y1: Math.max(it.y1, tall.y1) }]
      : wide
        ? [{ ...c, x0: Math.min(it.x0, wide.x0), x1: Math.max(it.x0, wide.x0) }, { ...c, x0: Math.min(it.x1, wide.x1), x1: Math.max(it.x1, wide.x1) }]
        : [c]
    for (const s of strips) {
      const v = cut(s, c)
      if (!empty(v)) out.push(v)
    }
  }
  return out
}

// The squares (CELL) of a w by h page that `boxes` touch.
function cellsOf(boxes: Box[], w: number, h: number) {
  const cols = Math.ceil(w / CELL)
  const on = new Uint8Array(cols * Math.ceil(h / CELL))
  for (const b of boxes)
    for (let r = Math.floor(b.y0 / CELL); r < Math.ceil(b.y1 / CELL); r++)
      for (let c = Math.floor(b.x0 / CELL); c < Math.ceil(b.x1 / CELL); c++) on[r * cols + c] = 1
  return on
}

// The last answer, per `again`: layout asks again each time it runs, with the same drawings.
const memo = new WeakMap<Paint, { paints: Paint[]; crop: Crop | null }>()

// The one box every tile of a set shows, from its options' paint lists (`again`: the first option drawn a second time;
// what differs between the two moves by itself, and never counts): where any option differs from the first, with PAD of
// the page around it, at least MIN each way. The whole page when the change covers most of it. Null when the set keeps
// its own box: its own elements differ between options, fewer than two options drew, or nothing on the page differs.
export function zoomOf(paints: Paint[], again: Paint): Crop | null {
  const last = memo.get(again)
  if (last && last.paints.length === paints.length && last.paints.every((p, i) => p === paints[i])) return last.crop
  const crop = zoomFrom(paints, again)
  memo.set(again, { paints, crop })
  return crop
}

function zoomFrom(paints: Paint[], again: Paint): Crop | null {
  if (!sameOwn([...paints, again])) return null
  const [first, ...rest] = paints
  const { w, h } = first
  const noise = cellsOf([...changed(first, again), ...changed(again, first)], w, h)
  const diff = cellsOf(rest.flatMap((p) => [...changed(first, p), ...changed(p, first)]), w, h)
  const cols = Math.ceil(w / CELL)
  let c0 = Infinity, r0 = Infinity, c1 = -1, r1 = -1
  for (let i = 0; i < diff.length; i++) {
    if (!diff[i] || noise[i]) continue
    const r = Math.floor(i / cols), c = i % cols
    if (c < c0) c0 = c
    if (c > c1) c1 = c
    if (r < r0) r0 = r
    if (r > r1) r1 = r
  }
  if (c1 < 0) return null
  const x0 = c0 * CELL, y0 = r0 * CELL
  const x1 = Math.min(w, (c1 + 1) * CELL), y1 = Math.min(h, (r1 + 1) * CELL)
  if ((x1 - x0) * (y1 - y0) > MOST * w * h) return { x: 0, y: 0, w, h }
  const [x, cw] = span(x0 - PAD, x1 + PAD, w)
  const [y, ch] = span(y0 - PAD, y1 + PAD, h)
  return { x, y, w: cw, h: ch }
}

// From `a` to `b`, grown about its middle to MIN when shorter, and kept inside 0 to `max`: its start and length. An end
// that comes within PAD of the page's edge goes to the edge, rather than cut a sliver off what sits there.
function span(a: number, b: number, max: number): [number, number] {
  const len = Math.min(max, Math.max(b - a, MIN))
  let start = Math.round(Math.min(Math.max(0, (a + b - len) / 2), max - len))
  let end = start + len
  if (start < PAD) start = 0
  if (max - end < PAD) end = max
  return [start, end - start]
}
