// The frame's half of the Viewer shell (sketch/viewer.py). boot.js imports it when the payload says
// `chrome: 'shell'`. It draws nothing and holds no credential: it tells the shell what the page is doing (the
// route, the theme, the viewport, the Demo and the canvas), and measures, picks and writes tweaks for it.
// Messages go to the parent alone; one from anywhere else, or of a type it does not know, is dropped.
import { watch } from 'vue'
import { envelope, read, toFrame, type FromFrame, type Rect, type Theme, type TileSpot, type TileTracked, type ToFrame } from '../shared/protocol'
import { clamp, componentOf, findIn, isOurs, pageLayerOpen, routeKey, selectorIn, setSourceFiles, stateOf, summaryOf, tagOf, targetAt, textOf, traitsOf, typing } from './dom'
import { startPicking } from './pick'
import { startReview } from './review'
import { startTweak } from './tweakPick'
// `sketch:variants` as the Prototype's page loaded it (its types only: the module is the page's, imported at run time).
import type * as VariantsModule from '../variants/index'

type Variants = typeof VariantsModule

type Router = {
	afterEach: (fn: () => void) => void
	currentRoute: { value: { fullPath: string; path: string; query: Record<string, any>; matched: unknown[] } }
	push: (path: string) => Promise<unknown>
	getRoutes: () => { path: string }[]
}
export type AgentStart = {
	status: string
	routes: string[]
	router: Router | null
	// The Prototype's tree, for the component names a pick reports (dom.ts componentOf). Never sent on.
	files: Record<string, string>
	// Repaints boot.js's status screen with the shell's wording for this reader.
	repaint: (hints: ToFrame['copy']) => void
}

// frappe-ui's MobileNav on a phone-width screen.
const PHONE = '(max-width: 767px)'
const NAV = '[data-slot="mobile-nav"]'
// The keys the shell hears from here, with the focus in the page: Escape, and the tool shortcuts.
const SHORTCUTS = ['n', 'c', 't']

let started = false

function post<K extends keyof FromFrame>(type: K, data: FromFrame[K]) {
	// An opaque origin cannot name the shell's origin, and nothing here is secret. Plain data only: what the canvas
	// learned of the pages is partly reactive, which cannot be cloned across.
	parent.postMessage(JSON.parse(JSON.stringify(envelope(type, data))), '*')
}

const themeNow = (): Theme => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light')

// A page dialog is open. The shell is told so with each Escape; while no tool is on, the dialog takes it.
const dialogOpen = () => [...document.querySelectorAll('[role="dialog"][data-state="open"]')].some((d) => !isOurs(d))

// A page dialog leaving: closed, but still drawn while its leave animation plays (the page removes it at the end). It
// counts for that long, and never past CLOSING_MS, so a missed end cannot keep the pill hidden.
const CLOSING_MS = 600
const closedAt = new WeakMap<Element, number>()
function shown(d: Element): boolean {
	if (d.getAttribute('data-state') !== 'closed') {
		closedAt.delete(d)
		return true
	}
	const now = performance.now()
	if (!closedAt.has(d)) {
		closedAt.set(d, now)
		setTimeout(postLayout, CLOSING_MS + 20)
	}
	return now - closedAt.get(d)! < CLOSING_MS
}
const dialogs = () => [...document.querySelectorAll('[role="dialog"][data-state]')].filter((d) => !isOurs(d) && shown(d))

// A colour's alpha, between 0 and 1 (computed colours are rgb(), rgba(), or a function with "/ alpha").
function alphaOf(c: string): number {
	const a = c.match(/\/\s*([\d.]+%?)\s*\)$/)?.[1] ?? c.match(/^rgba\([^,]+,[^,]+,[^,]+,\s*([\d.]+)\)$/)?.[1]
	if (a === undefined) return c === 'transparent' ? 0 : 1
	return a.endsWith('%') ? parseFloat(a) / 100 : parseFloat(a)
}
// A modal page dialog's backdrop, by its colour ('' with none): the topmost see-through tinted layer over the
// bottom-right corner, where the shell's Demo pill sits, that covers the whole viewport. The dialog's panel may be
// over that corner first; a popover has no backdrop at all.
function backdrop(): string {
	if (!dialogs().length) return ''
	for (const el of document.elementsFromPoint(window.innerWidth - 24, window.innerHeight - 24)) {
		if (isOurs(el)) continue
		const style = getComputedStyle(el)
		const a = alphaOf(style.backgroundColor)
		if (style.position !== 'fixed' || a <= 0 || a >= 1) continue
		const r = el.getBoundingClientRect()
		if (r.left <= 0 && r.top <= 0 && r.right >= window.innerWidth && r.bottom >= window.innerHeight) return style.backgroundColor
	}
	return ''
}
// Over a backdrop, what the page draws on top of it: the dialog's panel (until it has left), and any menu or popover
// opened from it. Where one of them meets the Demo pill, the pill is under it, as it was in the page.
function layers(): Rect[] {
	const layers = [...document.querySelectorAll('[data-dismissable-layer]')].filter((el) => !isOurs(el))
	return [...new Set([...dialogs(), ...layers])].map((el) => {
		const r = el.getBoundingClientRect()
		return { x: r.left, y: r.top, w: r.width, h: r.height }
	})
}

function layout(): FromFrame['layout'] {
	const nav = window.matchMedia(PHONE).matches ? document.querySelector<HTMLElement>(NAV) : null
	const tint = backdrop()
	return {
		vw: window.innerWidth,
		vh: window.innerHeight,
		navBottom: nav?.offsetHeight ?? 0,
		pageLayerOpen: pageLayerOpen(),
		dialogOpen: dialogOpen(),
		backdrop: tint,
		layers: tint ? layers() : [],
	}
}

const modsOf = (e: KeyboardEvent) =>
	(['shift', 'alt', 'ctrl', 'meta'] as const).filter((m) => e[`${m}Key` as 'shiftKey'])

// Escape the shell passes on (focus is in the shell's comment box) is dispatched here, and not sent back.
let dispatching = false
// A tool is on (Note, Comment or Tweak, on the page or over the canvas), as the shell last said.
let toolOn = false
let canvasToolOn = false
function forwardKeys() {
	window.addEventListener(
		'keydown',
		(e) => {
			if (dispatching || e.isComposing) return
			// Heard in the capture phase, before a page layer closes on it: the shell learns what was open. While a tool is
			// on, Escape is the shell's alone (it puts the tool down), so the page's dialog, menu or popover never hears it.
			if (e.key === 'Escape') {
				if (toolOn || canvasToolOn) {
					e.preventDefault()
					e.stopImmediatePropagation()
				}
				return post('key', { key: 'Escape', mods: modsOf(e), layer: dialogOpen() || pageLayerOpen() })
			}
			if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || !SHORTCUTS.includes(e.key.toLowerCase()) || typing(e.target)) return
			post('key', { key: e.key, mods: modsOf(e), layer: false })
		},
		true,
	)
}
function escapeInPage() {
	dispatching = true
	try {
		const at = document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : document.body
		at.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true }))
	} finally {
		dispatching = false
	}
}

// A press on the shell's Demo pill was a press in the page, outside its open layers: they close as they did, whether
// they listen for the press or for the click. It lands on an element of ours, which the tools never pick.
function pressOutside() {
	const el = document.body.appendChild(document.createElement('div'))
	el.setAttribute('data-sketch-ui', 'press')
	try {
		for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'])
			el.dispatchEvent(new (type.startsWith('pointer') ? PointerEvent : MouseEvent)(type, { bubbles: true, cancelable: true, composed: true, button: 0 }))
	} finally {
		el.remove()
	}
}

// One layout message per frame at most, and only when something in it moved.
let lastLayout = ''
let layoutQueued = false
function postLayout() {
	if (layoutQueued) return
	layoutQueued = true
	requestAnimationFrame(() => {
		layoutQueued = false
		const now = layout()
		const key = JSON.stringify(now)
		if (key === lastLayout) return
		lastLayout = key
		post('layout', now)
	})
}

// ---- The canvas ------------------------------------------------------------------------------
// The canvas draws its tiles here; the shell draws its panel, its toolbar and the pins on the tiles. A tile clicked with
// a tool in hand is a `tile:pick` (Canvas.vue `activate`), a click off the tiles a `canvas:click`. What the canvas shows
// goes up at most once a frame: the pan and zoom every time, the tiles, pages and Show rows only when they changed.
// A tile click also names the element under it in the tile's drawing, so its pin can stay on that element whatever size
// the tile becomes; the shell tracks those elements (`tile:track`) and hears where they sit in their tiles (`tile:rects`).
function startCanvas({ bridge, canvasReport, findTile }: Variants) {
	bridge.pick = (hit, box) => {
		const at = { spot: { route: hit.route, tile: hit.tile }, fx: hit.fx, fy: hit.fy, x: hit.x, y: hit.y }
		const drawing = drawingOf(box)
		const el = drawing && targetAt(drawing, hit.x, hit.y)
		const selector = el ? selectorIn(el, drawing!) : ''
		if (!el || !selector) return post('tile:pick', at)
		const r = el.getBoundingClientRect()
		const x = clamp((hit.x - r.left) / r.width, 0, 1)
		post('tile:pick', { ...at, target: { selector, x, y: clamp((hit.y - r.top) / r.height, 0, 1), ...traitsOf(el) }, about: aboutOf(el) })
	}
	hoverTiles(bridge)
	bridge.onEmptyClick = () => post('canvas:click', {})
	// The live tile's ⋯: the shell opens its menu at the button (runtime/shell/TileMenu.vue).
	bridge.tileMenu = (tileId, rect) => post('tile:menu', { tileId, rect })
	bridge.deleteTile = (tileId) => post('tile:delete', { tileId })
	// The phone's title pill: the shell opens its Show list under the name (runtime/shell/CanvasLayer.vue).
	bridge.showMenu = (rect, open) => post('canvas:show', { rect, open })
	// The zoom pill's %: the shell opens the zoom menu at it (runtime/shell/ZoomMenu.vue).
	bridge.zoomMenu = (rect, keyboard) => post('zoom:menu', { rect, keyboard })

	const PARTS = ['tiles', 'pages', 'items'] as const
	let sent = { tiles: '', pages: '', items: '' }
	let queued = false
	const send = () => {
		queued = false
		const { tiles, pages, items, ...msg }: FromFrame['canvas'] = canvasReport()
		// Closed, it has nothing to show, and opened again it says everything again.
		if (!msg.open) {
			sent = { tiles: '', pages: '', items: '' }
			return post('canvas', msg)
		}
		const parts = { tiles, pages, items }
		const changed: Pick<FromFrame['canvas'], (typeof PARTS)[number]> = {}
		for (const k of PARTS) {
			if (parts[k] === undefined) continue
			const json = JSON.stringify(parts[k])
			if (json === sent[k]) continue
			sent[k] = json
			Object.assign(changed, { [k]: parts[k] })
		}
		post('canvas', { ...msg, ...changed })
	}
	watch(
		() => [bridge.open, bridge.phone, bridge.view, bridge.zoom, bridge.pan, bridge.corner, bridge.pills, bridge.live, bridge.tiles, bridge.model, bridge.items, bridge.empty],
		() => {
			if (queued) return
			queued = true
			requestAnimationFrame(send)
		},
		{ immediate: true },
	)

	let tracked: ToFrame['tile:track'] = { req: 0, list: [] }
	let sentRects = ''
	let measuring = false
	const measure = () => {
		measuring = false
		const msg = { req: tracked.req, list: tracked.list.map(boxInTile) }
		const json = JSON.stringify(msg)
		if (json === sentRects) return
		sentRects = json
		post('tile:rects', msg)
	}
	const remeasure = () => {
		if (measuring || !bridge.open) return
		measuring = true
		requestAnimationFrame(measure)
	}
	// A snapshot is drawn when its tile comes near the view and again for a new layout: either moves what it shows.
	watch(() => [bridge.open, bridge.tiles, bridge.view], remeasure)
	new MutationObserver(() => tracked.list.length && remeasure()).observe(document.body, { childList: true, subtree: true })
	return {
		track: (d: ToFrame['tile:track']) => {
			tracked = d
			remeasure()
		},
		// A tile's element on the screen now, for a pin brought into view.
		pointOf: (spot: TileSpot, at: Omit<TileTracked, 'tile'>) => {
			const { target } = at
			const t = findTile(bridge.tiles, spot, bridge.view)
			const box = t && boxInTile({ tile: t.id, ...at })
			const tile = t && document.querySelector(`[data-tile-id="${CSS.escape(t.id)}"]`)?.getBoundingClientRect()
			if (!box || !tile) return null
			const k = tile.width / (t.w || 1)
			return { x: tile.left + (box.x + target.x * box.w) * k, y: tile.top + (box.y + target.y * box.h) * k }
		},
	}
}

// What a pin on a tile's element tells the agent, as a pin on the page does: the component of ours that wrote it, its
// file and path, and the element in words (dom.ts componentOf, which reads a snapshot's marks).
function aboutOf(el: Element): FromFrame['tile:pick']['about'] {
	const c = componentOf(el)
	return { component: c.component, chain: c.chain, file: c.file ?? '', element: summaryOf(el), text: textOf(el), state: stateOf(el) }
}

// With Note or Comment in hand, the element under the pointer in a tile is outlined and named, as on the page (pick.ts
// postHover): the shell draws the outline from the same `hover` message. Off the tiles, or with no tool, there is none.
function hoverTiles(bridge: Variants['bridge']) {
	let at: { x: number; y: number; tile: Element } | null = null
	let last = ''
	let queued = false
	const send = () => {
		queued = false
		const drawing = bridge.tool && at?.tile.isConnected ? drawingOf(at.tile) : null
		const el = drawing && targetAt(drawing, at!.x, at!.y)
		const r = el?.getBoundingClientRect()
		const data: FromFrame['hover'] =
			el && r ? { rect: { x: r.left, y: r.top, w: r.width, h: r.height }, label: tagOf(el), lines: [], alt: false, shift: false } : { rect: null, label: '', lines: [], alt: false, shift: false }
		const key = JSON.stringify(data)
		if (key === last) return
		last = key
		post('hover', data)
	}
	const later = () => {
		if (queued) return
		queued = true
		requestAnimationFrame(send)
	}
	document.addEventListener(
		'pointermove',
		(e) => {
			if (!bridge.tool) return
			const tile = (e.target as Element | null)?.closest?.('[data-tile]')
			at = tile ? { x: e.clientX, y: e.clientY, tile } : null
			later()
		},
		{ capture: true, passive: true },
	)
	document.documentElement.addEventListener('mouseleave', () => {
		at = null
		later()
	})
	// The tool put down, or the canvas panned or zoomed under a still pointer.
	watch(() => [bridge.tool, bridge.zoom, bridge.pan], later)
}

// The tile's drawing: its live render while it is live, else its snapshot. A live tile keeps its snapshot too, unseen
// under the live render (Tile.vue).
const drawingOf = (box: Element | null) =>
	box?.querySelector<HTMLElement>('[data-live] [data-tile-drawing]') ?? box?.querySelector<HTMLElement>('[data-tile-drawing]') ?? null
// Where an element sits in its tile, in the canvas's own px from the tile's top left (the canvas may be zoomed). Null when
// the tile does not draw it now: far from the view, or the element gone or hidden.
function boxInTile({ tile: tileId, fx, fy, target }: TileTracked): Rect | null {
	const tile = document.querySelector<HTMLElement>(`[data-tile-id="${CSS.escape(tileId)}"]`)
	const t = tile?.getBoundingClientRect()
	const drawing = drawingOf(tile)
	const el = t && drawing && findIn(drawing, target, { x: t.left + fx * t.width, y: t.top + fy * t.height })
	if (!tile || !t || !el || getComputedStyle(el).visibility !== 'visible') return null
	const r = el.getBoundingClientRect()
	if (!r.width || !r.height) return null
	const k = tile.offsetWidth ? t.width / tile.offsetWidth : 1
	return { x: (r.left - t.left) / k, y: (r.top - t.top) / k, w: r.width / k, h: r.height / k }
}

export async function startAgent({ status, routes, router, files, repaint }: AgentStart) {
	if (started || window.parent === window) return
	started = true
	setSourceFiles(files)
	// The Demo's module, which the page shares (same URL, same instance). Only a page that mounted has one to
	// read; a status screen goes without, and so does a Runtime whose module failed to load.
	const variants: Variants | null = router ? await import('sketch:variants').catch(() => null) : null

	let theme = themeNow()
	const picker = startPicking(post, () => (variants && router ? variants.currentPicks(router.currentRoute.value) : []))
	// Tweak hears its keys before forwardKeys below sends Escape on: started first, its window listener runs first.
	const tweak = router ? startTweak(post, () => routeKey(router.currentRoute.value)) : null
	const review = startReview(post)
	let canvasAgent: ReturnType<typeof startCanvas> | null = null
	const handlers: { [K in keyof ToFrame]?: (d: ToFrame[K]) => void } = {
		tool: (d) => {
			toolOn = d.active
			picker.tool(d)
			tweak?.tool(d)
		},
		'tweak:inspect': (d) => void tweak?.inspect(d),
		'tweak:preview': (d) => tweak?.preview(d),
		'tweak:commit': (d) => tweak?.commit(d),
		'tweak:cancel': (d) => tweak?.cancel(d),
		'tweak:props': (d) => tweak?.props(d),
		'tweak:copy': (d) => tweak?.copy(d),
		'tweak:reapply': (d) => tweak?.reapply(d),
		selection: picker.selection,
		step: picker.step,
		track: picker.track,
		resolve: picker.resolve,
		open: picker.open,
		scrollTo: picker.scrollTo,
		'review:track': review.track,
		'review:scroll': review.scroll,
		escape: escapeInPage,
		outside: pressOutside,
		'picks:apply': ({ picks }) => router && variants?.applyPicks(picks, router),
		// The shell's Demo pill: an option or a state picked in it, and a fresh look at where the rows sit.
		'state:set': ({ id, value }) => router && variants?.setDemo(id, value, router),
		'model:measure': () => router && variants?.measureDemo(router.currentRoute.value),
		'tile:open': ({ tileId }) => variants?.bridge.openTile?.(tileId),
		'tile:states': ({ tileId }) => variants?.bridge.statesTile?.(tileId),
		// The canvas fits its tiles in the room the shell's panel leaves. The options new to this reader get their "New"
		// badge. The tile whose action the shell saves spins, the one whose menu is open looks pressed, and the option a
		// write landed on is ringed once drawn.
		display: (d) => {
			if (!variants) return
			if (d.reserve !== undefined) variants.bridge.shellReserve = Math.max(0, d.reserve)
			for (const o of d.newOptions ?? []) variants.badges.fresh[o] = true
			if (d.busyTile !== undefined) variants.bridge.busyTile = d.busyTile
			if (d.menuTile !== undefined) variants.bridge.menuTile = d.menuTile
			if (d.landed && variants.landed) variants.landed.value = d.landed
			if (d.showOpen !== undefined) variants.bridge.showOpen = d.showOpen
			if (d.zoomMenu !== undefined) variants.bridge.zoomOpen = d.zoomMenu
		},
		'canvas:open': ({ view }) => {
			if (!router || !variants) return
			const id = view || 'page:' + router.currentRoute.value.path
			// Open, it shows another view in place (as the panel's rows do); closed, it opens on top of the page, so Back leaves it.
			if (variants.bridge.open) router.replace({ query: { ...router.currentRoute.value.query, canvas: id } }).catch(() => {})
			else variants.openCanvas(router, id)
		},
		'canvas:close': () => router && variants?.bridge.open && variants.closeCanvas(router),
		'canvas:tool': ({ tool }) => {
			canvasToolOn = !!tool
			if (variants) variants.bridge.tool = tool
		},
		'tile:track': (d) => canvasAgent?.track(d),
		'canvas:zoom': ({ to }) => variants?.bridge.zoomTo?.(to),
		// A pin on an element of the tile is brought into view on that element, wherever it now sits.
		'canvas:reveal': async ({ req, spot, fx, fy, target }) => {
			const point = (await variants?.bridge.reveal?.(spot, { fx, fy }).catch(() => null)) ?? null
			post('canvas:revealed', { req, point: (point && target && canvasAgent?.pointOf(spot, { fx, fy, target })) || point })
		},
		copy: (hints) => repaint(hints),
		nav: ({ path }) => {
			if (router && path !== router.currentRoute.value.fullPath) router.push(path).catch(() => {})
		},
	}
	window.addEventListener('message', (e) => {
		if (e.source !== window.parent) return
		const msg = read<ToFrame>(e.data, toFrame)
		if (!msg) return
		;(handlers[msg.type] as ((d: unknown) => void) | undefined)?.(msg.data)
	})

	const pages = router && variants ? router.getRoutes().map((r) => ({ path: r.path, title: variants.titleOfRoute(r) })) : []
	post('ready', { status, routes, pages })
	post('theme', { theme })

	if (router) {
		const postRoute = () => {
			const r = router.currentRoute.value
			post('route', { fullPath: r.fullPath, path: r.path, key: routeKey(r) })
		}
		postRoute()
		router.afterEach(() => {
			postRoute()
			postLayout()
			picker.routed()
			review.routed()
			tweak?.routed(routeKey(router.currentRoute.value))
		})
	}
	forwardKeys()

	// The Demo's sets and states, and what each shows, whenever they change: the shell tells from them whether a
	// comment's picks are on show. The canvas, for the shell's panel and the pins it draws on the tiles.
	if (variants) {
		const { demoEntries } = variants
		watch(() => JSON.stringify(demoEntries()), () => post('demo', { entries: demoEntries() }), { immediate: true })
		// The Demo pill's rows, which the shell draws.
		if (router) watch(() => JSON.stringify(variants.demoModel(router)), (json) => post('model', JSON.parse(json)), { immediate: true })
		canvasAgent = startCanvas(variants)
	}

	// The Prototype may switch its own theme (a toggle in the page writes data-theme); the shell follows it.
	new MutationObserver(() => {
		const next = themeNow()
		if (next === theme) return
		theme = next
		post('theme', { theme })
	}).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })

	window.addEventListener('resize', postLayout)
	// A tall dialog scrolls its panel past the pill, and a panel is where it is drawn once it has slid or scaled in.
	for (const type of ['scroll', 'animationend', 'transitionend']) window.addEventListener(type, postLayout, { capture: true, passive: true })
	// A page layer opening or closing, or the bottom bar arriving, is a change in the DOM, not in the viewport.
	new MutationObserver(postLayout).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-state'] })
	postLayout()
}
