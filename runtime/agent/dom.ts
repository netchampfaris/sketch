// The page's DOM, read for the annotate tools: which element an event is aimed at, a stable selector for it,
// which of the Prototype's components drew it, what a dragged box covers, and the distances between two boxes.
// It runs where the Prototype's document is, in the Viewer shell's frame (runtime/agent/pick.ts, tweakPick.ts). It
// never draws and holds no state but the source file names.
import { MAX_REVEAL, type BoxInfo, type ElInfo, type Rect, type RevealStep, type Seek } from '../shared/protocol'

export type { BoxInfo, ElInfo, Rect, RevealStep, Seek }

// The Prototype's source paths, by component name (componentOf, labelOf). Set once the tree is known.
let source: Record<string, string> = {}
export function setSourceFiles(files: Record<string, string>) {
  source = files
  fileMap = null
  named = new WeakMap()
}

// The tree itself, for Tweak's hard-coded copy (tweakDom.ts copySource). Never sent on.
export const sourceFiles = () => source

import { typing } from '../shared/dom'
export { clamp, typing } from '../shared/dom'
// Capture-phase document listeners, all removed by the returned function.
export function listen(handlers: [string, (e: any) => void][]): () => void {
  for (const [type, fn] of handlers) document.addEventListener(type, fn, true)
  return () => {
    for (const [type, fn] of handlers) document.removeEventListener(type, fn, true)
  }
}


// ---- Our own UI is never a target ------------------------------------------------------
export const UI_ATTR = 'data-annotate-ui'
// Tooltips and toasts (an Undo is pressed while picking) from the component library are portalled out of our markup;
// treat them as ours too. Menus are not: the page's own are commented on, and Sketch's open in hosts of ours.
const OURS = `[${UI_ATTR}],[data-sketch-ui],[data-slot^="tooltip"],[role="tooltip"],[data-sonner-toaster]`
export const isOurs = (el: Node | null | undefined) => {
  const e = el instanceof Element ? el : el?.parentElement
  return !!e?.closest(OURS)
}
// A page menu, popover, list or dialog is open (reka marks each with data-dismissable-layer): it takes
// Escape first. Tooltips come and go with the pointer, so they never hold Escape back.
export const pageLayerOpen = () =>
  [...document.querySelectorAll('[data-dismissable-layer]')].some((l) => !isOurs(l) && !l.querySelector('[role="tooltip"]'))
// One of our own menus is open, such as a comment's ⋯ menu or a tile's. Only menus: our non-modal popovers (the
// @mention list) leave the page's layers as they are.
export const ownMenuOpen = () => [...document.querySelectorAll('[role="menu"][data-state="open"]')].some(isOurs)
// The page element an event is aimed at; never one of ours.
export const targetOf = (e: Event) => {
  const t = e.target
  return t instanceof Element && !isOurs(t) ? t : null
}

// ---- Element info ----------------------------------------------------------------------
// Attributes that change with state, not identity: never a stable handle.
const UNSTABLE = /^data-(v-|state|orientation|highlighted|disabled|selected|side|align|reka|radix|annotate|motion|active|open|slot$)/

// Ids a library makes up on each load (reka-popover-trigger-v-3, :r1:, headlessui-menu-2): not handles.
export const generatedId = (id: string) => /^(reka-|radix-|v-|headlessui-)|-v-\d+(-|$)|:r\w+:|\d{3,}|-\d+$/.test(id)

function segmentOf(el: Element, byChild: boolean, stable = false): string {
  if (el.id && !(stable && generatedId(el.id))) return `#${CSS.escape(el.id)}`
  const tag = el.tagName.toLowerCase()
  const sibs = el.parentElement ? Array.from(el.parentElement.children) : [el]
  if (byChild) return `${tag}:nth-child(${sibs.indexOf(el) + 1})`
  for (const a of Array.from(el.attributes)) {
    if (a.name.startsWith('data-') && !UNSTABLE.test(a.name) && a.value && a.value.length < 40) {
      return `${tag}[${a.name}="${CSS.escape(a.value)}"]`
    }
  }
  const same = sibs.filter((c) => c.tagName === el.tagName)
  return same.length > 1 ? `${tag}:nth-of-type(${same.indexOf(el) + 1})` : tag
}

// Climb until the path matches exactly one element. Attribute and nth-of-type segments first;
// if that never gets unique, nth-child all the way up, which always does. With `root`, the path is unique inside it
// and never climbs past it.
function climb(el: Element, byChild: boolean, stable = false, root?: Element): string | null {
  const parts: string[] = []
  for (let cur: Element | null = el; cur && cur !== document.documentElement && cur !== root; cur = cur.parentElement) {
    if (cur === document.body) continue
    const seg = segmentOf(cur, byChild, stable)
    parts.unshift(seg)
    const path = parts.join(' > ')
    try {
      if ((root ?? document).querySelectorAll(path).length === 1) return path
    } catch {}
    if (seg.startsWith('#')) break
  }
  return null
}

export function selectorOf(el: Element, stable = false): string {
  return climb(el, false, stable) ?? climb(el, true, stable) ?? el.tagName.toLowerCase()
}

// ---- Inside a canvas tile's drawing ----------------------------------------------------
// A tile draws its page twice over its life: a snapshot (an inert copy, runtime/variants/snapshot.ts) and the live
// render. A selector inside the drawing, without the ids a library makes up on each render, finds the same element in both.
export const selectorIn = (el: Element, root: Element) => climb(el, false, true, root) ?? climb(el, true, true, root) ?? ''
export function resolveIn(root: Element, selector: string): Element | null {
  try {
    return selector ? root.querySelector(selector) : null
  } catch {
    return null
  }
}
// The element a pointer in a drawing is on: the one the plain page would take there (pick.ts takes the event's target).
// A snapshot is inert and takes no pointer, so it is let take one for the moment of asking; the smallest box under the
// point stands in when nothing answers.
export function targetAt(root: Element, x: number, y: number): Element | null {
  return hitIn(root as HTMLElement, x, y) ?? elementAt(root, x, y)
}
function hitIn(root: HTMLElement, x: number, y: number): Element | null {
  const { inert } = root
  const pointer = root.style.pointerEvents
  root.inert = false
  root.style.pointerEvents = 'auto'
  try {
    return document.elementsFromPoint(x, y).find((el) => el !== root && root.contains(el)) ?? null
  } finally {
    root.inert = inert
    root.style.pointerEvents = pointer
  }
}
// What finds a tile's element again when its selector misses: its tag, its words and its aria-label.
export const traitsOf = (el: Element) => ({ tag: el.tagName.toLowerCase(), text: textOf(el), label: el.getAttribute('aria-label') ?? '' })
export const alike = (el: Element, t: { tag: string; text: string; label: string }) => {
  const own = traitsOf(el)
  return own.tag === t.tag && own.text === t.text && own.label === t.label
}
// A tile's element in its drawing now. The selector first, while it finds the same element; else, a sibling added or
// removed above it having shifted the selector's places, the visible element with the same tag, words and label nearest
// to `near` (the pin's old spot on the screen). An element with no words and no label has nothing to be found by.
export function findIn(root: Element, t: { selector: string; tag: string; text: string; label: string }, near: { x: number; y: number }): Element | null {
  const at = resolveIn(root, t.selector)
  if (!t.tag) return at
  if (at && alike(at, t)) return at
  if (!t.text && !t.label) return null
  let best: Element | null = null
  let far = Infinity
  for (const el of root.querySelectorAll(t.tag)) {
    const r = el.getBoundingClientRect()
    if (!r.width || !r.height || !alike(el, t) || getComputedStyle(el).visibility !== 'visible') continue
    const d = Math.hypot(r.left + r.width / 2 - near.x, r.top + r.height / 2 - near.y)
    if (d < far) [best, far] = [el, d]
  }
  return best
}
// The element drawn under a point: the smallest visible box holding it, the deepest on a tie. A snapshot takes no
// pointer, so this reads the boxes rather than asking the document what is under the point.
export function elementAt(root: Element, x: number, y: number): Element | null {
  let best: Element | null = null
  let area = Infinity
  for (const el of root.querySelectorAll('*')) {
    const r = el.getBoundingClientRect()
    if (!r.width || !r.height || x < r.left || x > r.right || y < r.top || y > r.bottom || r.width * r.height > area) continue
    if (getComputedStyle(el).visibility !== 'visible') continue
    best = el
    area = r.width * r.height
  }
  return best
}

export function resolve(selector: string): Element | null {
  try {
    const el = document.querySelector(selector)
    return el && !isOurs(el) ? el : null
  } catch {
    return null
  }
}

// ---- Floating layers --------------------------------------------------------------------
// A dialog, sheet, popover, menu or list drawn over the page: reka marks its own with data-dismissable-layer, a dialog
// or sheet says role="dialog", and a native one is a <dialog>.
export const LAYER = '[role="dialog"],[role="alertdialog"],[data-dismissable-layer],dialog[open]'
export const layerOf = (el: Element): Element | null => {
  const l = el.closest(LAYER)
  return l && !isOurs(l) ? l : null
}
// The modal layer on top of the page, or null: an open dialog or sheet (a popover says role="dialog" too, but sits in
// reka's popper wrapper), one that says aria-modal, or a native modal <dialog>. Portals are appended as they open, so
// the last one in the document is the topmost; one closing (its leave animation playing) no longer counts.
const MODAL = '[role="dialog"],[role="alertdialog"],dialog'
function isModal(d: Element): boolean {
  if (isOurs(d)) return false
  if (d instanceof HTMLDialogElement) return d.matches(':modal')
  if (d.getAttribute('data-state') === 'closed' || d.closest('[data-reka-popper-content-wrapper]')) return false
  return d.getAttribute('aria-modal') === 'true' || d.getAttribute('data-state') === 'open'
}
export function topModal(): Element | null {
  let top: Element | null = null
  for (const d of document.querySelectorAll(MODAL)) if (isModal(d)) top = d
  return top
}
// The element sits behind `modal`: outside it, and outside any layer opened over it (its own menu or popover, portalled
// after it).
export function isBehind(el: Element, modal: Element): boolean {
  if (modal.contains(el)) return false
  const l = layerOf(el)
  return !l || !(modal.compareDocumentPosition(l) & Node.DOCUMENT_POSITION_FOLLOWING)
}

// ---- Finding a pinned element again -----------------------------------------------------
// What a pin keeps of its element, besides the selector (protocol.ts Seek).
export const seekOf = (el: Element): Seek => ({ ...traitsOf(el), comp: componentOf(el).component, layer: !!layerOf(el) })
// How far a look-alike may be from where the pin's element was last seen: a line added or taken away above it.
const NEAR_PX = 64
type Point = { x: number; y: number }
// An element counts as the pin's only when what the pin kept of it agrees: the tag, the words and the aria-label, the
// floating layer, and, last because it walks the component tree, the component of ours that drew it. A pin saved before
// the layer was kept (`layer` unknown) named its component otherwise (the wrapper its element sat in) and read its words
// with the pointer on it: its selector's element needs the tag and, when its words changed, to be where it was
// (`bySelector`, `near`); a look-alike needs the tag and the words. Either way, an element inside something that a
// control other than the pin's way opened is never its own.
export function agrees(el: Element, s: Seek, bySelector = false, near = s.at): boolean {
  if (isOurs(el) || el.tagName.toLowerCase() !== s.tag || !onItsWay(el, s)) return false
  if (s.layer === undefined) return alike(el, s) || (bySelector && isNear(el, near))
  if (!alike(el, s) || !!layerOf(el) !== s.layer) return false
  return !s.comp || componentOf(el).component === s.comp
}
// The pin's element on the page now, or null: what the selector finds first (firstChoice); else, its places having
// shifted, the nearest look-alike (isLookAlike). With no words and no label, or no place it was seen, the selector is
// all there is. Without a tag (a pin from before any of this was kept) the selector is all there is too.
export function findOn(selector: string, s: Seek | undefined, near = s?.at): Element | null {
  const first = firstChoice(selector, s, near)
  if (first || !s?.tag || (!s.text && !s.label) || !near) return first
  const scope = scopeOf(selector)
  if (!scope) return null
  // Most elements of a tag share no words with the pin's: their raw text rules them out before any layout is read.
  const squash = (t: string) => t.replace(/\s+/g, '').toLowerCase()
  const needle = squash(s.text).slice(0, 24)
  let all: NodeListOf<Element>
  try {
    all = scope.querySelectorAll(s.text ? s.tag : `${s.tag}[aria-label="${CSS.escape(s.label)}"]`)
  } catch {
    return null
  }
  let best: Element | null = null
  let far = Infinity
  for (const el of all) {
    if (needle && !squash(el.textContent ?? '').includes(needle)) continue
    if (!isLookAlike(el, selector, s, near, scope)) continue
    const d = distance(el, near)
    if (d <= far) [best, far] = [el, d]
  }
  return best
}
// What findOn takes before any look-alike: the selector's element when it agrees with the pin, or, for a pin with no
// tag, whatever it finds. A selector that now finds some other element gives nothing.
export function firstChoice(selector: string, s: Seek | undefined, near = s?.at): Element | null {
  const at = resolve(selector)
  if (!s?.tag) return at
  return at && agrees(at, s, true, near) ? at : null
}
// A look-alike findOn may take when the selector gives nothing: drawn, of the pin's tag and words, inside what the
// selector's last stable handle finds (scopeOf), within NEAR_PX of `near` (where the pin's element was last seen), and
// agreeing with the rest of what the pin kept.
export function isLookAlike(el: Element, selector: string, s: Seek, near: Point | undefined, scope = scopeOf(selector)): boolean {
  if (!near || (!s.text && !s.label) || !scope?.contains(el) || !drawn(el) || !alike(el, s)) return false
  return distance(el, near) <= NEAR_PX && agrees(el, s)
}
const distance = (el: Element, p: Point) => {
  const r = el.getBoundingClientRect()
  return Math.hypot(r.left + r.width / 2 - p.x, r.top + r.height / 2 - p.y)
}
const isNear = (el: Element, p: Point | undefined) => !!p && drawn(el) && distance(el, p) <= NEAR_PX
// Where a look-alike must sit: what the selector's deepest stable handle (an id or an attribute) finds, its places
// above the element being all that may have shifted; the whole page when it has none; null when that handle finds
// nothing, so the element is not on the page.
function scopeOf(selector: string): Element | null {
  const parts = selector.split(' > ')
  for (let i = parts.length - 1; i > 0; i--) {
    if (!/^#|\[/.test(parts[i - 1])) continue
    try {
      return document.querySelector(parts.slice(0, i).join(' > '))
    } catch {
      break
    }
  }
  return document.body
}
// The element is not inside something opened by a control other than the pin's way (protocol.ts Seek `way`). Only a
// control the page knows opened it counts: a layer that opened by itself has none.
function onItsWay(el: Element, s: Seek): boolean {
  if (!s.way) return true
  const o = openerAbove(el)
  return !o || o === resolve(s.way)
}

// A handle for a control that survives a reload: the aria-label (under the nearest stable id, when it has one),
// else the structural path with generated ids skipped. Each is kept only if it finds this element.
export function openerSelector(o: Element): string {
  const label = o.getAttribute('aria-label')
  if (label) {
    const q = `[aria-label="${CSS.escape(label)}"]`
    let scope = ''
    for (let p = o.parentElement; p && p !== document.body; p = p.parentElement) if (p.id && !generatedId(p.id)) { scope = `#${CSS.escape(p.id)} `; break }
    for (const s of [scope + q, q]) if (resolve(s) === o) return s
  }
  return selectorOf(o, true)
}

// On the page and drawn: an element under a closed section (v-show) or an unpicked tab is in the DOM with no box.
export const drawn = (el: Element | null): el is Element => !!el && el.getClientRects().length > 0

// ---- The way back to an element inside something that closes ----------------------------------
// What was open around an element, outermost first: a trigger with aria-expanded="true" whose aria-controls panel holds
// it (a popover, menu, dialog or collapsible section; popovers and dialogs are portalled, so the panel is found by its
// id, not by the DOM's ancestors), a selected tab whose panel holds it, the summary of an open <details>, or the plain
// control seen opening a floating layer (`openerOfLayer`, runtime/agent/openers.ts). A trigger may itself sit in
// something opened (a section inside a popover), so the walk goes on from it.
let openerOfLayer: (layer: Element) => { el: Element; layer: string } | null = () => null
export const setOpeners = (fn: typeof openerOfLayer) => (openerOfLayer = fn)
export function revealOf(el: Element): RevealStep[] {
  const steps: RevealStep[] = []
  const seen = new Set<Element>()
  let from: Element = el
  for (let cur: Element | null = el.parentElement; cur && cur !== document.body && !seen.has(cur); cur = cur.parentElement) {
    seen.add(cur)
    const step = openerOf(cur, from)
    from = cur
    if (!step) continue
    if (steps.length === MAX_REVEAL) return []
    steps.unshift(step.kind === 'press' ? { sel: openerSelector(step.el), kind: 'press', text: textOf(step.el), layer: step.layer } : { sel: openerSelector(step.el), kind: step.kind })
    from = step.el
    cur = step.el
  }
  return steps
}
// The control that opened the nearest thing the element sits in (the last step of revealOf), or null.
function openerAbove(el: Element): Element | null {
  let from: Element = el
  for (let cur: Element | null = el.parentElement; cur && cur !== document.body; cur = cur.parentElement) {
    const step = openerOf(cur, from)
    if (step) return step.el
    from = cur
  }
  return null
}
function openerOf(panel: Element, child: Element): { el: Element; kind: RevealStep['kind']; layer?: string } | null {
  if (panel instanceof HTMLDetailsElement && panel.open) {
    const summary = panel.querySelector(':scope > summary')
    return summary && summary !== child ? { el: summary, kind: 'details' } : null
  }
  if (panel.id) {
    for (const t of document.querySelectorAll(`[aria-controls~="${CSS.escape(panel.id)}"]`)) {
      if (isOurs(t) || t.contains(panel)) continue
      if (t.getAttribute('role') === 'tab' && t.getAttribute('aria-selected') === 'true') return { el: t, kind: 'tab' }
      if (t.getAttribute('aria-expanded') === 'true') return { el: t, kind: 'expanded' }
    }
  }
  const o = openerOfLayer(panel)
  return o && o.el.isConnected && !panel.contains(o.el) ? { el: o.el, kind: 'press', layer: o.layer } : null
}
// The control a step names, as that kind of control: a selector that now finds something else is never pressed.
export function isOpener(el: Element, step: RevealStep): boolean {
  if (step.kind === 'tab') return el.getAttribute('role') === 'tab'
  if (step.kind === 'details') return el.tagName === 'SUMMARY'
  if (step.kind === 'press') return step.text !== undefined && textOf(el) === step.text
  return el.hasAttribute('aria-expanded')
}
// Already open, so pressing it again would close it. A plain control does not say: its layer is open while the next
// step on the way, or the element itself, is on the page, which the shell checks before it asks for a press.
export function isOpen(trigger: Element, kind: RevealStep['kind']): boolean {
  if (kind === 'tab') return trigger.getAttribute('aria-selected') === 'true'
  if (kind === 'details') return !!trigger.parentElement?.hasAttribute('open')
  if (kind === 'press') return false
  return trigger.getAttribute('aria-expanded') === 'true'
}
// A press as a pointer makes it: reka's tabs change on mousedown, its popovers, menus and sections on click. Focus before
// the click, as a click in Chrome gives it, so a dialog it opens hands focus back to it on close (openers.ts) in every
// browser. Even from a field typed in earlier: this press is the shell's, never the person's mid-typing.
export function press(el: Element) {
  const at = { bubbles: true, cancelable: true, composed: true, button: 0 }
  const down = new PointerEvent('pointerdown', { ...at, pointerType: 'mouse', isPrimary: true })
  const mouse = new MouseEvent('mousedown', at)
  el.dispatchEvent(down)
  el.dispatchEvent(mouse)
  if (!down.defaultPrevented && !mouse.defaultPrevented) takeFocus(el)
  el.dispatchEvent(new PointerEvent('pointerup', { ...at, pointerType: 'mouse', isPrimary: true }))
  el.dispatchEvent(new MouseEvent('mouseup', at))
  el.dispatchEvent(new MouseEvent('click', at))
}
// Safari never focuses a button it clicks: focus a pressed control that takes focus. Not when the page kept focus where
// it was by preventing the press (a password's eye, an editor's Copy), and never away from a field being typed in.
export function focusPressed(el: Element, downs: (Event | null)[]) {
  if (downs.some((e) => e?.defaultPrevented) || typing(document.activeElement)) return
  takeFocus(el)
}
// Without scrolling to it.
function takeFocus(el: Element) {
  if (el instanceof HTMLElement && el.tabIndex >= 0 && document.activeElement !== el) el.focus({ preventScroll: true })
}

// The Prototype's own components, by name: the runtime compiler names a <script setup> component
// after its file, so the name leads back to the path. Frappe-ui internals are not in this map.
let fileMap: Map<string, string> | null = null
function files(): Map<string, string> {
  if (!fileMap) {
    fileMap = new Map()
    for (const path of Object.keys(source)) {
      if (!path.startsWith('src/') || !path.endsWith('.vue')) continue
      const name = path.slice(path.lastIndexOf('/') + 1, -4)
      if (!fileMap.has(name)) fileMap.set(name, path)
    }
  }
  return fileMap
}
const FILE_OF = { has: (n: string) => files().has(n), get: (n: string) => files().get(n) }
export const isOursName = (n: string | undefined) => !!n && FILE_OF.has(n)
export const fileOfName = (n: string | undefined) => (n ? FILE_OF.get(n) : undefined)

// The attribute a snapshot's render names each element's writers in (runtime/variants/snapshot.ts AUTHORS_ATTR).
const AUTHORS_ATTR = 'data-annotate-by'

// Production Vue drops __vueParentComponent from elements, so walk the vnode tree from the
// app root down to the element instead, collecting component instances on the way.
export type Hit = { vn: any; stack: any[] }
function trail(vn: any, target: Element, stack: any[]): Hit | null {
  if (!vn || typeof vn !== 'object') return null
  if (vn.component) return trail(vn.component.subTree, target, [...stack, vn.component])
  if (vn.el === target && typeof vn.type === 'string') return { vn, stack }
  if (vn.suspense) {
    const r = trail(vn.suspense.activeBranch, target, stack)
    if (r) return r
  }
  if (Array.isArray(vn.children)) {
    for (const ch of vn.children) {
      const r = trail(ch, target, stack)
      if (r) return r
    }
  }
  return null
}

// The vnode of the element and the instances around it, outermost first. Not every element has its
// own vnode (v-html, frappe-ui internals): climb until one does.
export function vnodeOf(el: Element): Hit | null {
  const root = (document.querySelector('#app') as any)?._vnode
  let found: Hit | null = null
  for (let e: Element | null = el; e && !found; e = e.parentElement) found = trail(root, e, [])
  return found
}
export const nameOfType = (t: any): string | undefined => t?.__name || t?.name
// The components that wrote the element, nearest first: the one whose own template holds it, then the one whose
// template holds that component's tag, and on up. Slot content is written by the component that passed it, so a
// wrapper that only renders its slot (a Section, a Card) is not among them. Vue records the writer on each vnode
// (`ctx`); where it kept none, the components the element renders inside stand in, nearest first.
function authorsOf(el: Element): any[] {
  // A canvas tile's snapshot is a copy with no components behind it: its render wrote their names into it
  // (runtime/variants/snapshot.ts markAuthors).
  const marked = el.closest(`[${AUTHORS_ATTR}]`)
  if (marked) return marked.getAttribute(AUTHORS_ATTR)!.split(' ').map((name) => ({ type: { __name: name } }))
  const hit = vnodeOf(el)
  if (!hit) return []
  const out: any[] = []
  for (let i = hit.vn.ctx; i && !out.includes(i); i = i.vnode?.ctx ?? i.parent) out.push(i)
  return out.length ? out : [...hit.stack].reverse()
}

export type ComponentInfo = { component: string; chain: string[]; file?: string }

// Naming an element walks the vnode tree from the app root, and a pin is found again on every change to the page: the
// name of an element on the page is kept until the source files change (the writer of a live element never does).
let named = new WeakMap<Element, ComponentInfo>()
export function componentOf(el: Element): ComponentInfo {
  let c = named.get(el)
  if (!c) {
    c = componentNow(el)
    if (el.isConnected) named.set(el, c)
  }
  return { ...c, chain: [...c.chain] }
}
function componentNow(el: Element): ComponentInfo {
  const names: string[] = []
  for (const inst of authorsOf(el)) {
    const name = nameOfType(inst.type)
    // Frappe-ui internals have no file of ours, so they drop out here.
    if (name && FILE_OF.has(name) && !names.includes(name)) names.push(name)
  }
  const component = names[0] ?? ''
  return { component, chain: names.slice(0, 3).reverse(), file: FILE_OF.get(component) }
}

// Primitive props of the nearest component of ours that wrote it: what the element was showing when it was picked.
export function stateOf(el: Element): string {
  const inst = authorsOf(el).find((i) => FILE_OF.has(nameOfType(i.type) ?? ''))
  const parts: string[] = []
  for (const [k, v] of Object.entries(inst?.props ?? {})) {
    if (parts.length >= 6) break
    if (typeof v === 'string') {
      if (v.length <= 40) parts.push(`${k}: ${JSON.stringify(v)}`)
    } else if ((typeof v === 'number' && Number.isFinite(v)) || typeof v === 'boolean') parts.push(`${k}: ${v}`)
  }
  return parts.join(', ')
}

export function summaryOf(el: Element): string {
  const classes = Array.from(el.classList).filter((c) => !c.includes(':') && !c.includes('[')).slice(0, 2)
  let s = el.tagName.toLowerCase() + classes.map((c) => `.${c}`).join('')
  const role = el.getAttribute('role')
  const label = el.getAttribute('aria-label')
  if (role) s += ` role=${role}`
  if (label) s += ` aria-label="${label}"`
  return s
}

// frappe-ui components we name when no component of ours is closer to the element.
const LIB = new Set('Button Badge Avatar Dialog Dropdown Tabs TabButtons FormControl TextInput Textarea Select MultiSelect Combobox Checkbox Switch Radio RadioGroup Slider Progress Alert Popover Breadcrumbs DatePicker TimePicker DateTimePicker DateRangePicker Sidebar SidebarItem PageHeader ListRow ListCell ListHeader Tree Rating Password FileUploader Skeleton Spinner KeyboardShortcut'.split(' '))

// What an element is called in the UI: our component, else a frappe-ui one, else its tag. Never a selector.
export function labelOf(el: Element): string {
  // The nearest one wins, so a Button inside an InboxRow is a Button.
  for (const inst of authorsOf(el)) {
    const name = nameOfType(inst.type)
    if (name && (FILE_OF.has(name) || LIB.has(name))) return name
  }
  return el.tagName.toLowerCase()
}

// The tag over the hover outline: the component a note on the element is named after (componentOf), then, when the
// element is a frappe-ui component written there, its kind: "Cases · Button". A plain element is the component alone.
export function tagOf(el: Element): string {
  const owner = componentOf(el).component
  let kind = ''
  for (const inst of authorsOf(el)) {
    const name = nameOfType(inst.type)
    if (!name || FILE_OF.has(name)) break
    if (LIB.has(name) && !kind) kind = name
  }
  if (!owner) return kind || el.tagName.toLowerCase()
  return kind ? `${owner} · ${kind}` : owner
}

export function textOf(el: Element, max = 80): string {
  return ((el as HTMLElement).innerText || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, max)
}

// The selector skips generated ids: a popover's or section's content gets a new one each time it opens, and a pin must
// find its element again after that.
export function infoOf(el: Element): ElInfo {
  return { selector: selectorOf(el, true), component: componentOf(el).component, element: summaryOf(el), text: textOf(el), state: stateOf(el), layer: !!layerOf(el) }
}

// The route a note belongs to: the full path without the ?v= cache-buster, the open canvas (and any old ?annotate).
export function routeKey(route: { path: string; query: Record<string, any> }): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(route.query)) {
    if (k === 'annotate' || k === 'v' || k === 'canvas') continue
    for (const x of Array.isArray(v) ? v : [v]) if (x != null) q.append(k, String(x))
  }
  const s = q.toString()
  return s ? `${route.path}?${s}` : route.path
}

// ---- Geometry --------------------------------------------------------------------------

const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'LINK', 'META', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'BR'])
const nonZero = (r: DOMRect) => r.width > 0 && r.height > 0
const sameRect = (a: DOMRect, b: DOMRect) => a.left === b.left && a.top === b.top && a.width === b.width && a.height === b.height
const usable = (el: Element) => !isOurs(el) && !SKIP_TAGS.has(el.tagName) && nonZero(el.getBoundingClientRect())

// Climb past ancestors that look identical, never above the app's first child.
export function parentOf(el: Element): Element | null {
  const first = document.querySelector('#app')?.firstElementChild
  const r = el.getBoundingClientRect()
  for (let cur: Element = el; cur !== first; ) {
    const p: Element | null = cur.parentElement
    if (!p || p === document.body || p === document.documentElement) return null
    if (!sameRect(p.getBoundingClientRect(), r)) return p
    cur = p
  }
  return null
}

export function childOf(el: Element): Element | null {
  return Array.from(el.children).find(usable) ?? null
}


export function fracRect(c: DOMRect, f: { fx: number; fy: number; fw: number; fh: number }): Rect {
  return { x: c.left + f.fx * c.width, y: c.top + f.fy * c.height, w: f.fw * c.width, h: f.fh * c.height }
}

// ---- Box analysis ----------------------------------------------------------------------
export type BoxAnalysis = Omit<BoxInfo, 'fx' | 'fy' | 'fw' | 'fh'> & { container: Element }

// The first piece of text inside an element, not all of it: "Write a handover note", not the whole row.
function firstText(el: Element, max = 40): string {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const p = n.parentElement
    if (!p || SKIP_TAGS.has(p.tagName)) continue
    const t = (n.textContent ?? '').replace(/\s+/g, ' ').trim()
    if (t) return t.slice(0, max)
  }
  return ''
}

function pageEls(): { el: Element; r: DOMRect }[] {
  const out: { el: Element; r: DOMRect }[] = []
  for (const el of Array.from(document.body.querySelectorAll('*'))) {
    if (SKIP_TAGS.has(el.tagName) || isOurs(el)) continue
    const r = el.getBoundingClientRect()
    if (nonZero(r)) out.push({ el, r })
  }
  return out
}

export function analyzeBox(b: Rect): BoxAnalysis {
  const T = 1
  const within = (r: DOMRect) => r.left >= b.x - T && r.top >= b.y - T && r.right <= b.x + b.w + T && r.bottom <= b.y + b.h + T
  const holds = (r: DOMRect) => r.left <= b.x + T && r.top <= b.y + T && r.right >= b.x + b.w - T && r.bottom >= b.y + b.h - T
  const all = pageEls()
  const fallback = (document.querySelector('#app') as Element | null) ?? document.body

  // Top-level elements inside the box: inside it while their parent is not.
  const inside = all.filter(({ el, r }) => {
    if (!within(r)) return false
    const p = el.parentElement
    if (!p || p === document.body || p === document.documentElement) return true
    const pr = p.getBoundingClientRect()
    return !(nonZero(pr) && within(pr))
  })

  if (inside.length) {
    const els = inside.map((x) => x.el)
    let c: Element | null = els[0]
    while (c && !els.every((e) => c!.contains(e))) c = c.parentElement
    if (!c || c === document.body || c === document.documentElement) c = fallback
    // Name what the box covers one level down: the container's children it mostly overlaps.
    const kids = Array.from(c.children)
      .filter(usable)
      .map((el) => ({ el, r: el.getBoundingClientRect() }))
    const spread = (f: (r: DOMRect) => number) => (kids.length ? Math.max(...kids.map((k) => f(k.r))) - Math.min(...kids.map((k) => f(k.r))) : 0)
    const vertical = spread((r) => r.top) >= spread((r) => r.left)
    const hit = kids.filter(({ r }) => {
      const ox = Math.min(r.right, b.x + b.w) - Math.max(r.left, b.x)
      const oy = Math.min(r.bottom, b.y + b.h) - Math.max(r.top, b.y)
      return ox > 0 && oy > 0 && (vertical ? oy / r.height : ox / r.width) >= 0.5
    })
    let labels = hit.map((k) => firstText(k.el)).filter(Boolean)
    if (!labels.length) labels = els.map((e) => textOf(e, 40)).filter(Boolean)
    return { container: c, kind: 'content', covers: labels.slice(0, 6), coversMore: Math.max(0, labels.length - 6) }
  }

  // Empty space: the smallest element that holds the whole box, then its neighbours.
  let best: { el: Element; area: number } | null = null
  for (const { el, r } of all) {
    if (!holds(r)) continue
    const area = r.width * r.height
    if (!best || area < best.area) best = { el, area }
  }
  const container = best?.el ?? fallback
  const kids = Array.from(container.children)
    .filter(usable)
    .map((el) => ({ el, r: el.getBoundingClientRect() }))
  const cx = b.x + b.w / 2
  const cy = b.y + b.h / 2
  const pick = (before: (r: DOMRect) => boolean, after: (r: DOMRect) => boolean, edgeB: (r: DOMRect) => number, edgeA: (r: DOMRect) => number) => ({
    b: kids.filter((k) => before(k.r)).sort((x, y) => edgeB(y.r) - edgeB(x.r))[0],
    a: kids.filter((k) => after(k.r)).sort((x, y) => edgeA(x.r) - edgeA(y.r))[0],
  })
  const v = pick((r) => r.bottom <= cy, (r) => r.top >= cy, (r) => r.bottom, (r) => r.top)
  const h = pick((r) => r.right <= cx, (r) => r.left >= cx, (r) => r.right, (r) => r.left)
  // Vertical first: horizontal wins only when it has a full pair and vertical does not.
  let axis: 'vertical' | 'horizontal' = 'vertical'
  if (!(v.b && v.a) && ((h.b && h.a) || (!(v.b || v.a) && (h.b || h.a)))) axis = 'horizontal'
  const p = axis === 'vertical' ? v : h
  const label = (k?: { el: Element }) => (k ? textOf(k.el, 40) || summaryOf(k.el) : undefined)
  const gap = p.b && p.a ? Math.round(Math.max(0, axis === 'vertical' ? p.a.r.top - p.b.r.bottom : p.a.r.left - p.b.r.right)) : undefined
  return { container, kind: 'empty', before: label(p.b), after: label(p.a), gap, axis }
}

// ---- Measuring (hold Alt) --------------------------------------------------------------
export type Redline = { x: number; y: number; w: number; h: number; label: string; lx: number; ly: number }

// Figma-style redlines: facing-edge distances when apart, the four inner distances when nested.
export function redlines(a: DOMRect, b: DOMRect): Redline[] {
  const out: Redline[] = []
  const line = (x1: number, y1: number, x2: number, y2: number) => {
    const horiz = y1 === y2
    const len = horiz ? Math.abs(x2 - x1) : Math.abs(y2 - y1)
    if (len < 0.5) return
    out.push({ x: Math.min(x1, x2), y: Math.min(y1, y2), w: horiz ? len : 1, h: horiz ? 1 : len, label: String(Math.round(len)), lx: (x1 + x2) / 2, ly: (y1 + y2) / 2 })
  }
  const holds = (o: DOMRect, i: DOMRect) => i.left >= o.left - 0.5 && i.top >= o.top - 0.5 && i.right <= o.right + 0.5 && i.bottom <= o.bottom + 0.5
  if (holds(a, b) || holds(b, a)) {
    const [o, i] = holds(a, b) ? [a, b] : [b, a]
    const cx = (i.left + i.right) / 2
    const cy = (i.top + i.bottom) / 2
    line(cx, o.top, cx, i.top)
    line(i.right, cy, o.right, cy)
    line(cx, i.bottom, cx, o.bottom)
    line(o.left, cy, i.left, cy)
    return out
  }
  const xo = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0
  const yo = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0
  // When the rects are diagonal the two lines meet in an L: horizontal at a's nearest edge, vertical at b's.
  const bx = b.left >= a.right ? b.left : b.right
  const ay = b.top >= a.bottom ? a.bottom : a.top
  if (!xo) {
    const y = yo ? (Math.max(a.top, b.top) + Math.min(a.bottom, b.bottom)) / 2 : ay
    if (a.right <= b.left) line(a.right, y, b.left, y)
    else line(b.right, y, a.left, y)
  }
  if (!yo) {
    const x = xo ? (Math.max(a.left, b.left) + Math.min(a.right, b.right)) / 2 : bx
    if (a.bottom <= b.top) line(x, a.bottom, x, b.top)
    else line(x, b.bottom, x, a.top)
  }
  return out
}

