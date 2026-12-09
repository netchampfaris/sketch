// The shell's side of the frame, for everything drawn over it: what the frame last reported about the page
// (its route, layout and Demo; the canvas is variants.ts's), the rects of the elements the shell draws on, and the asks that wait
// for an answer. Shell.vue owns the iframe and hands every validated message to `receive`.
//
// Nothing sent from here is secret (runtime/shared/protocol.ts): selectors, refs, modes and rects only.
import { reactive, shallowRef, watch } from 'vue'
import { envelope, NEAR, type FromFrame, type Rect, type RevealStep, type Seek, type ToFrame } from '../shared/protocol'
import type { DemoEntry } from '../shared/picks'

const win = shallowRef<Window | null>(null)
export const setFrameWindow = (w: Window | null) => (win.value = w)

export function post<K extends keyof ToFrame>(type: K, data: ToFrame[K]) {
	// An opaque origin has no name to target. Nothing the shell sends the frame is secret. Plain data only: a
	// reactive object (a thread's anchor, say) cannot be cloned across.
	win.value?.postMessage(JSON.parse(JSON.stringify(envelope(type, data))), '*')
}

// What the frame last said about the page.
export const page = reactive({
	ready: false,
	status: '',
	routes: [] as string[],
	pages: [] as { path: string; title: string }[],
	fullPath: '/',
	path: '/',
	// The route a note belongs to (runtime/agent/dom.ts routeKey).
	key: '/',
	vw: 0,
	vh: 0,
	navBottom: 0,
	pageLayerOpen: false,
	dialogOpen: false,
	backdrop: '',
	layers: [] as Rect[],
	demo: [] as DemoEntry[],
})

// ---- Listeners for the messages the toolbar acts on -------------------------------------------
type Handler<K extends keyof FromFrame> = (d: FromFrame[K]) => void
const listeners: { [K in keyof FromFrame]?: Set<Handler<K>> } = {}
export function onFrame<K extends keyof FromFrame>(type: K, fn: Handler<K>): () => void {
	const set = (listeners[type] ??= new Set()) as Set<Handler<K>>
	set.add(fn)
	return () => set.delete(fn)
}

// ---- Tracked rects: id -> the element's box now, null when it is not on the page ---------------
// Each layer (the pins, the box's outline) adds its own entries; they are sent as one map, and the frame
// answers whenever any of them moves. A pin's `seek` is what must agree for an element to be its own, and `near` what
// stands in for its element while it is gone.
export type Target = { sel: string; ref?: string; near?: RevealStep[]; seek?: Seek }
export const rects = reactive<Record<string, Rect | null>>({})
// id -> the stand-in's box, for an element that is gone and has one on the page.
export const nearRects = reactive<Record<string, Rect>>({})
export const labels = reactive<Record<string, string>>({})
// The tracked ids whose element, or stand-in, sits behind the page's open dialog: their pins wait until it closes.
export const behind = reactive(new Set<string>())
const sources = reactive(new Map<symbol, () => Record<string, Target>>())

export function track(source: () => Record<string, Target>): () => void {
	const key = Symbol()
	sources.set(key, source)
	return () => sources.delete(key)
}
function collect(): ToFrame['track'] {
	const map: Record<string, string> = {}
	const refs: Record<string, string> = {}
	const near: Record<string, RevealStep[]> = {}
	const seek: Record<string, Seek> = {}
	for (const source of sources.values())
		for (const [id, t] of Object.entries(source())) {
			map[id] = t.sel
			if (t.ref) refs[id] = t.ref
			if (t.near?.length) near[id] = t.near
			if (t.seek) seek[id] = t.seek
		}
	return { map, refs, near, seek }
}

// While a pin's element is gone (its popover, section, tab or dialog closed), the pin sits on the nearest thing still
// there on the way to it: the deepest control of its reveal path on the page. A pin that kept no way has nothing to sit
// on: it is gone, never at a guessed spot.
export function nearOf(a: { reveal?: RevealStep[] }): RevealStep[] {
	return (a.reveal ?? []).map(({ sel, kind, text }) => (text === undefined ? { sel, kind } : { sel, kind, text })).reverse().slice(0, NEAR)
}
// What else must agree for an element to be an anchor's own: what was saved of it when it was picked. `element` is
// dom.ts summaryOf: the tag first, the aria-label last. Its box then is where a look-alike must be near, and the last
// step of its way the control that must have opened what holds it.
export type Findable = { selector: string; component: string; element: string; text: string; layer?: boolean; rect?: Rect; reveal?: RevealStep[] }
export function seekOf(a: Findable): Seek {
	const label = /aria-label="(.*)"$/.exec(a.element)?.[1] ?? ''
	const s: Seek = { tag: a.element.split(/[.\s]/)[0] ?? '', text: a.text ?? '', label, comp: a.component ?? '' }
	if (a.layer !== undefined) s.layer = a.layer
	const way = a.reveal?.[a.reveal.length - 1]?.sel
	if (way) s.way = way
	if (a.rect?.w || a.rect?.h) s.at = { x: a.rect.x + a.rect.w / 2, y: a.rect.y + a.rect.h / 2 }
	return s
}
// The tracked target of an anchor: its selector, what must agree, and the way to it.
export const targetOf = (a: Findable & { reveal?: RevealStep[] }, ref?: string): Target => ({ sel: a.selector, ref, seek: seekOf(a), near: nearOf(a) })
// A tracked pin the frame has answered for, whose element is not on the page and has nothing standing in for it.
export const isGone = (id: string) => id in rects && !rects[id] && !nearRects[id]
// Where a pin sits now: on its element at the spot it was made, else on its stand-in's middle; null when neither is on
// the page. `found` says it is on its own element.
export function pinAt(id: string, offset: { x: number; y: number }): { x: number; y: number; found: boolean } | null {
	const r = rects[id]
	if (r) return { x: r.x + offset.x * r.w, y: r.y + offset.y * r.h, found: true }
	const n = nearRects[id]
	return n ? { x: n.x + n.w / 2, y: n.y + n.h / 2, found: false } : null
}
watch(() => JSON.stringify(collect()), () => post('track', collect()), { flush: 'post' })
// A fresh frame knows nothing of what was tracked: tell it again.
const retrack = () => post('track', collect())

// ---- Asks with an answer ---------------------------------------------------------------------
let req = 0
const waiting = new Map<string, (map: Record<string, Rect | null>) => void>()
// Where these selectors' elements are now, each only when what `seek` holds for it agrees. Resolves to an empty map
// when the frame does not answer.
export function resolveRects(selectors: string[], ms = 1000, seek?: Record<string, Seek>): Promise<Record<string, Rect | null>> {
	const id = `r${++req}`
	return new Promise((done) => {
		const t = setTimeout(() => {
			waiting.delete(id)
			done({})
		}, ms)
		waiting.set(id, (map) => {
			clearTimeout(t)
			done(map)
		})
		post('resolve', seek ? { req: id, selectors, seek } : { req: id, selectors })
	})
}
// Where an anchor's own element is now, or null.
export const findRect = async (a: Findable) => (a.selector ? ((await resolveRects([a.selector], 1000, { [a.selector]: seekOf(a) }))[a.selector] ?? null) : null)

// ---- One message in -------------------------------------------------------------------------
export function receive<K extends keyof FromFrame>(type: K, data: FromFrame[K]) {
	const d = data as any
	switch (type) {
		case 'ready':
			Object.assign(page, { ready: true, status: d.status, routes: d.routes, pages: d.pages })
			forgetRefs()
			retrack()
			break
		case 'route':
			Object.assign(page, { fullPath: d.fullPath, path: d.path, key: d.key })
			break
		case 'layout':
			Object.assign(page, d)
			break
		case 'demo':
			page.demo = d.entries
			break
		case 'track':
			for (const k of Object.keys(rects)) if (!(k in d.map)) delete rects[k]
			Object.assign(rects, d.map)
			for (const k of Object.keys(nearRects)) if (!(k in d.near)) delete nearRects[k]
			Object.assign(nearRects, d.near)
			Object.assign(labels, d.labels)
			behind.clear()
			for (const id of d.behind) behind.add(id)
			break
		case 'rects':
			waiting.get(d.req)?.(d.map)
			waiting.delete(d.req)
			break
	}
	for (const fn of (listeners[type] ?? []) as Set<Handler<K>>) fn(data)
}

// The frame is being replaced (a live reload): what it said no longer holds.
const gone = new Set<() => void>()
export const onGone = (fn: () => void) => (gone.add(fn), () => gone.delete(fn))
export function frameGone() {
	page.ready = false
	for (const k of Object.keys(rects)) delete rects[k]
	for (const k of Object.keys(nearRects)) delete nearRects[k]
	behind.clear()
	forgetRefs()
	gone.forEach((fn) => fn())
}

// The element refs a frame handed out (runtime/agent/refs.ts) name elements of that load only. Whatever the shell keeps
// them in drops them when the frame goes or a new one says it is ready (it may have reloaded itself), and falls back to
// its selectors.
const refHolders = new Set<() => void>()
export const onRefsGone = (fn: () => void) => (refHolders.add(fn), () => refHolders.delete(fn))
function forgetRefs() {
	refHolders.forEach((fn) => fn())
}
