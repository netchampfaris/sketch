// Snapshots: a rendered frame turned into a static HTML string plus the scroll positions to restore.
import { shallowReactive, shallowRef } from 'vue'
import { boxIn, lift, withCard } from './lift'
import type { DGroup, Opt, Reg, VSet } from './state'
import { setId } from './state'
import { paintOf, type Paint } from './zoom'
import type { Demo } from './demo'
import type { How } from './hosts'
import type { PageSet } from './layout'

// Where a set sits in its page. `card` is set when the set draws its own card (lift.ts `ownCard`): the corner radius of
// the one element that has a background and an edge, so its tile drops the frame and shows the element as it is.
export type Crop = { x: number; y: number; w: number; h: number; card?: string }
// `id`: the set's id in the render (state.ts setId).
export type SetMeta = { id: string; x: number; y: number; w: number; h: number }
export type RegInfo = {
  states: { key: string; label: string; path: string; options: string[]; groups?: DGroup[]; of?: string }[]
  sets: { key: string; label: string; name: string; file: string; path: string; options: Opt[] }[]
}
export type Snap = {
  html: string
  // The target set was lifted out of the page (lift.ts): `html` carries its marks, and its entry in `sets` is where it
  // sits in the lifted page.
  lifted?: boolean
  scrolls: [number, number, number][]
  sets: SetMeta[]
  reg: RegInfo
  error?: string
  // A set no render drew, on its page, in a dialog around it or on its own: the tile says so, and offers its page when
  // one is known to draw it (hosts.ts).
  needsPage?: { known: boolean }
  // A set tile's render: the page as it painted before the lift, to find what its options change elsewhere (zoom.ts).
  paint?: Paint
}

// Per (tile, lens values, window size), for the session.
export const cache = shallowReactive<Record<string, Snap>>({})
// How a set's tiles draw, settled per lens (Canvas.vue): what is found under one lens's values never applies under another.
// - `how`, `drawn`, `meta`: a set no page drew, once its search found where it draws (hosts.ts drawHidden): what its
//   render takes (`how.stuck`: nothing drew it), and the id and box that render gave it.
// - `at`: the page its tiles draw, when it is not the one it is listed on.
// - `demo`: the demo value its tiles draw under, when its options only differ under one other than the lens's (demo.ts).
// - `zoom`: the part of the page every tile shows (zoom.ts), null for the set's own box; absent until its tiles drew.
// - `left`: what the search for where it draws left of its budget (demo.ts Budget), for the demo values tried on its
//   options under the same lens.
// - `searching`: other pages or demo values are being tried; until then the tiles keep what they have.
export type Settled = {
  how?: How
  drawn?: PageSet['drawn']
  meta?: Crop | null
  at?: string
  demo?: Demo
  zoom?: Crop | null
  left?: number
  searching?: boolean
}
// Per (set, lens values, window size), for the session.
export const settled = shallowReactive<Record<string, Settled>>({})
// What the canvas learned about the pages, and the last pan and zoom.
export const session = {
  model: null as any[] | null,
  modelKey: '',
}
// The pages the canvas found, once it has looked (reactive, so the Demo card's Open canvas can follow it).
export const pagesModel = shallowRef<any[] | null>(null)

export const nextFrames = (n = 2) =>
  new Promise<void>((res) => {
    const step = (i: number) => requestAnimationFrame(() => (i <= 1 ? res() : step(i - 1)))
    step(n)
  })

export const errorSnap = (error: string): Snap => ({
  html: '',
  scrolls: [],
  sets: [],
  reg: { states: [], sets: [] },
  error,
})
export const needsPage = (known: boolean): Snap => ({ html: '', scrolls: [], sets: [], reg: { states: [], sets: [] }, needsPage: { known } })

// Measure every set as the page lays it out, then lift the target set out of the page (lift.ts) and serialise. A set that
// is the page keeps the whole window. `grow`: a state tile, where the set shows at its full content height (lift.ts).
export function capture(frame: HTMLElement, reg: Reg, target: VSet | null, grow = false): Snap {
  frame.scrollTop = 0
  frame.scrollLeft = 0
  const whole = { x: 0, y: 0, w: frame.offsetWidth, h: frame.offsetHeight }

  const sets: SetMeta[] = []
  for (const s of reg.sets) {
    const els = s.elements()
    const c = s.page() ? whole : withCard(boxIn(frame, els), els)
    if (c) sets.push({ id: setId(s), ...c })
  }
  let lifted = false
  let paint: Paint | undefined
  if (target && !target.page()) {
    const els = target.elements()
    if (!grow) paint = paintOf(frame, els)
    if (els.length) {
      lift(frame, els, grow)
      const c = withCard(boxIn(frame, els), els)
      if (c) {
        const at = sets.findIndex((m) => m.id === setId(target))
        if (at >= 0) sets[at] = { id: setId(target), ...c }
        else sets.push({ id: setId(target), ...c })
        lifted = true
      }
    }
  }

  // Typed text lives in a property, not the markup, so copy it over.
  frame.querySelectorAll('input').forEach((el) => el.setAttribute('value', el.value))
  frame.querySelectorAll('textarea').forEach((el) => (el.textContent = el.value))
  const scrolls: [number, number, number][] = []
  frame.querySelectorAll('*').forEach((el, i) => {
    if (el.scrollTop || el.scrollLeft) scrolls.push([i, el.scrollTop, el.scrollLeft])
  })

  return {
    html: frame.innerHTML,
    lifted,
    scrolls,
    sets,
    paint,
    reg: {
      states: reg.states.map((s) => ({ key: s.key, label: s.label, path: s.path, options: s.options, groups: s.groups, of: s.of })),
      sets: reg.sets.map((s) => ({ key: s.key, label: s.label, name: s.name, file: s.file, path: s.path, options: s.options() })),
    },
  }
}

// Which of the page's components wrote each element, written into the render before it is copied: a snapshot has no
// components behind it, so a Note or Comment on a tile reads the names from here (runtime/agent/dom.ts authorsOf), as
// the live page reads them from Vue. Nearest writer first, as Vue records it on each vnode (`ctx`), up to `stop` (the
// render's own Frame). An element is marked only where its writers differ from its parent's: the rest inherit them.
const AUTHORS_ATTR = 'data-annotate-by'
export function markAuthors(tree: any, stop: any) {
  const by = new Map<Element, string>()
  const writers = (vn: any) => {
    const names: string[] = []
    const seen = new Set()
    for (let i = vn.ctx; i && i !== stop && !seen.has(i) && names.length < 12; i = i.vnode?.ctx ?? i.parent) {
      seen.add(i)
      const name = i.type?.__name || i.type?.name
      if (name && !names.includes(name)) names.push(name)
    }
    return names.join(' ')
  }
  const walk = (vn: any) => {
    if (!vn || typeof vn !== 'object') return
    if (Array.isArray(vn)) return vn.forEach(walk)
    if (vn.component) return walk(vn.component.subTree)
    if (typeof vn.type === 'string' && vn.el instanceof Element) by.set(vn.el, writers(vn))
    if (vn.suspense) walk(vn.suspense.activeBranch)
    if (Array.isArray(vn.children)) vn.children.forEach(walk)
  }
  walk(tree)
  for (const [el, names] of by) if (names && by.get(el.parentElement!) !== names) el.setAttribute(AUTHORS_ATTR, names)
}

export function restoreScrolls(root: HTMLElement, scrolls: [number, number, number][]) {
  if (!scrolls.length) return
  const all = root.querySelectorAll('*')
  for (const [i, t, l] of scrolls) {
    const el = all[i]
    if (el) {
      el.scrollTop = t
      el.scrollLeft = l
    }
  }
}
