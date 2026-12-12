// A set whose options change something elsewhere on the page (a switch that only sets a shared value, a `<Variants>`
// whose own box looks the same in every option): its tiles show the page around what changes, all cropped to one box.
//
// Each render of a set option paints a coarse map of the whole page as it opens (`paintOf`): the window cut into
// CELL-sized squares, each holding a hash of what paints there (text, fills, edges, images and icons, each with its own
// place in the square). Comparing the maps of every option finds the squares that differ, much like a pixel diff, but read
// from the DOM, so the same page gives the same map every time. A box that grows changes only the squares it newly
// covers, and a class on a wrapper that paints nothing changes nothing.
import type { Crop } from './snapshot'

export const CELL = 8
// The page around the change that the crop keeps, so you still see where you are.
export const PAD = 48
// A change that covers more than this share of the page is the whole page: there is nothing to zoom into.
export const MOST = 0.5
// The crop is never narrower or shorter than this (the page allowing), so a thin change still shows what is around it.
export const MIN = 320

// `cells`: one hash per square, row by row. `own`: a hash of what the set's own elements paint, where they paint it
// in their own box: options whose `own` match look the same in their own box.
export type Paint = { w: number; h: number; cells: Uint32Array; own: number }

const FNV = 2166136261
const mix = (h: number, n: number) => Math.imul(h ^ n, 16777619) >>> 0
function hashStr(s: string, h = FNV) {
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  return h >>> 0
}

const clear = (c: string) => c === 'transparent' || /(,|\/)\s*0(\.0+)?\s*\)$/.test(c)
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

// The page in `root` as it paints now. `own`: the set's own elements.
export function paintOf(root: HTMLElement, own: Element[]): Paint {
  const w = root.offsetWidth
  const h = root.offsetHeight
  const fr = root.getBoundingClientRect()
  const k = w ? fr.width / w : 1
  const cols = Math.ceil(w / CELL)
  const rows = Math.ceil(h / CELL)
  const cells = new Uint32Array(cols * rows)
  const ownSet = new Set(own)
  let ownHash = FNV
  let ownAt: { x: number; y: number } | null = null
  const win: Box = { x0: 0, y0: 0, x1: w, y1: h }

  const boxOf = (el: Element): Box => {
    const r = el.getBoundingClientRect()
    const x0 = Math.round((r.left - fr.left) / k)
    const y0 = Math.round((r.top - fr.top) / k)
    return { x0, y0, x1: x0 + Math.round(r.width / k), y1: y0 + Math.round(r.height / k) }
  }
  const mark = (sig: number, b: Box) => {
    if (b.x1 <= b.x0 || b.y1 <= b.y0) return
    const c0 = Math.floor(b.x0 / CELL), c1 = Math.ceil(b.x1 / CELL)
    const r0 = Math.floor(b.y0 / CELL), r1 = Math.ceil(b.y1 / CELL)
    for (let r = r0; r < r1; r++) {
      const cy = r * CELL
      const ry0 = Math.max(b.y0 - cy, 0), ry1 = Math.min(b.y1 - cy, CELL)
      for (let c = c0; c < c1; c++) {
        const cx = c * CELL
        // Where in the square it paints: a box that covers the square whole adds the same, however big it is.
        const part = mix(mix(mix(mix(sig, Math.max(b.x0 - cx, 0)), ry0), Math.min(b.x1 - cx, CELL)), ry1)
        const i = r * cols + c
        cells[i] = mix(cells[i], part)
      }
    }
  }

  const walk = (el: Element, clip: Box, inOwn: boolean) => {
    const tag = el.localName
    if (SKIP.has(tag)) return
    const cs = getComputedStyle(el)
    if (cs.display === 'none' || parseFloat(cs.opacity) < 0.01) return
    const mine = inOwn || ownSet.has(el)
    const box = boxOf(el)
    // A fixed box is clipped by the window only.
    const at = cs.position === 'fixed' ? win : clip
    if (cs.visibility === 'visible') {
      const sig = sigOf(el, cs, tag)
      if (sig) {
        const hs = hashStr(sig)
        mark(hs, cut(box, at))
        if (mine) {
          ownAt ??= { x: box.x0, y: box.y0 }
          ownHash = mix(mix(mix(mix(mix(ownHash, hs), box.x0 - ownAt.x), box.y0 - ownAt.y), box.x1 - box.x0), box.y1 - box.y0)
        }
      }
    }
    if (LEAF.has(tag)) return
    const inner = cs.overflowX !== 'visible' || cs.overflowY !== 'visible' ? cut(at, box) : at
    for (const c of el.children) walk(c, inner, mine)
  }
  for (const c of root.children) walk(c, win, false)
  return { w, h, cells, own: ownHash }
}

// Every option paints the same in its own box, and they can be compared: what the set changes is elsewhere, if anywhere.
export const sameOwn = (paints: Paint[]) =>
  paints.length > 1 && paints.every((p) => p.own === paints[0].own && p.w === paints[0].w && p.h === paints[0].h)

// The one box every tile of a set shows, from its options' paint maps (`again`: the first option drawn a second time; a
// square that differs between the two moves by itself, and never counts): the squares where any two options differ, with
// PAD of the page around them, at least MIN each way. The whole page when the change covers most of it. Null when the
// set keeps its own box: its own elements differ between options, fewer than two options drew, or nothing on the page
// differs.
export function zoomOf(paints: Paint[], again: Paint): Crop | null {
  if (!sameOwn([...paints, again])) return null
  const [first] = paints
  const { w, h } = first
  const cols = Math.ceil(w / CELL)
  let c0 = Infinity, r0 = Infinity, c1 = -1, r1 = -1
  for (let i = 0; i < first.cells.length; i++) {
    const v = first.cells[i]
    if (again.cells[i] !== v || paints.every((p) => p.cells[i] === v)) continue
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
