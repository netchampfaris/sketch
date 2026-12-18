// The messages between the Viewer shell (Sketch's page, on Sketch's origin) and the Prototype's frame
// (sandboxed, an opaque origin). The frame runs code anyone may have written, so every message from it
// is untrusted input: the shell takes one only from its own iframe (`e.source === iframe.contentWindow`
// and `e.origin === 'null'`), only of a type named here, and only after that type's validator has
// rebuilt it from scratch with every number clamped and every string and list capped. A validator
// returns null for anything it cannot read, and the shell drops it.
//
// No message can cause a write, but one: `theme:choose`, the Prototype's own theme switch, which the shell saves only
// as one of three values on the reader's own display preference, and only right after the person's own click or key.
// Every other write starts from a click or key on a shell element; a message can only move what the shell draws.
// Strings from the frame are shown as text, never as HTML.
//
// The shell posts to the frame with targetOrigin '*' (an opaque origin has no name to target), so
// nothing it sends is ever secret: never comment or note text, never people's data, never a token.

import type { DemoEntry, DemoPick } from './picks'

export const CHANNEL = 'sketch-shell'

export const CAPS = {
	number: 1e5,
	route: 2000,
	label: 300,
	selector: 2000,
	text: 2000,
	tiles: 500,
	rects: 200,
	// The pins and outlines the shell tracks on the page at once: every note and comment of a page, and a few more.
	tracked: 2000,
	options: 200,
	sets: 200,
	list: 200,
	// Tweak: the alike elements of a pick (runtime/agent/tweakDom.ts alikeOf stops at 300), the tweaks kept, the classes
	// of one element, the token names of one group.
	alike: 300,
	tweaks: 500,
	classes: 120,
	tokens: 200,
} as const

// The most findings one review pins (sketch/mcp/tools.py MAX_REVIEW_NOTES), with room for a page's older ones.
export const MAX_REVIEW = 30

export type Rect = { x: number; y: number; w: number; h: number }
type Obj = Record<string, unknown>

// ---- Readers ------------------------------------------------------------------------------
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)

export function num(v: unknown): number | null {
	if (typeof v !== 'number' || !Number.isFinite(v)) return null
	return Math.max(-CAPS.number, Math.min(v, CAPS.number))
}
export const str = (v: unknown, cap: number = CAPS.label): string | null =>
	typeof v === 'string' ? v.slice(0, cap) : null
export const bool = (v: unknown): boolean | null => (typeof v === 'boolean' ? v : null)
export const oneOf = <T extends string>(v: unknown, values: readonly T[]): T | null =>
	typeof v === 'string' && (values as readonly string[]).includes(v) ? (v as T) : null

export function rect(v: unknown): Rect | null {
	if (!isObj(v)) return null
	const [x, y, w, h] = [num(v.x), num(v.y), num(v.w ?? v.width), num(v.h ?? v.height)]
	return x === null || y === null || w === null || h === null ? null : { x, y, w, h }
}
export function list<T>(v: unknown, cap: number, item: (x: unknown) => T | null): T[] | null {
	if (!Array.isArray(v)) return null
	const out: T[] = []
	for (const x of v.slice(0, cap)) {
		const read = item(x)
		if (read !== null) out.push(read)
	}
	return out
}
// A map of id to value, at most `cap` entries; ids are capped strings.
export function record<T>(v: unknown, cap: number, item: (x: unknown) => T | null): Record<string, T> | null {
	if (!isObj(v)) return null
	const out: Record<string, T> = {}
	for (const [k, x] of Object.entries(v).slice(0, cap)) {
		const read = item(x)
		if (read !== null) out[k.slice(0, CAPS.label)] = read
	}
	return out
}
// A computed CSS colour, or ''. Only colour functions and hex: nothing the shell's style could fetch.
export const color = (v: unknown): string | null =>
	typeof v === 'string' && /^(|transparent|#[0-9a-f]{3,8}|(rgba?|hsla?|oklch|oklab|lab|lch|color)\([a-z0-9.,%\s/+-]*\))$/i.test(v) && v.length <= 80 ? v : null
const strings = (v: unknown, cap: number = CAPS.list, len: number = CAPS.label) => list(v, cap, (x) => str(x, len))

// Every field must read, or the whole message is dropped.
function all<T extends Obj>(out: { [K in keyof T]: T[K] | null }): T | null {
	return Object.values(out).some((x) => x === null) ? null : (out as T)
}
// Optional fields read when present and are left out when absent or unreadable.
function some<T extends Obj>(out: Obj): T {
	for (const k of Object.keys(out)) if (out[k] === null || out[k] === undefined) delete out[k]
	return out as T
}

// ---- Shared shapes --------------------------------------------------------------------------
export const THEMES = ['light', 'dark'] as const
export type Theme = (typeof THEMES)[number]
export const CHOICES = [...THEMES, 'system'] as const
export type Choice = (typeof CHOICES)[number]
export const MODES = ['note', 'tweak', 'comment'] as const
export type Mode = (typeof MODES)[number]

// Which canvas tile a pin sits on: runtime/variants/bridge.ts TileRef, in plain data.
export type TileRef = {
	kind: 'set' | 'state' | 'default'
	view: string
	page: string
	group: string
	groupKey: string
	option: string
	optionLabel: string
}
export const tileRef = (v: unknown): TileRef | null =>
	isObj(v)
		? all<TileRef>({
				kind: oneOf(v.kind, ['set', 'state', 'default'] as const),
				view: str(v.view, CAPS.route),
				page: str(v.page),
				group: str(v.group),
				groupKey: str(v.groupKey),
				option: str(v.option),
				optionLabel: str(v.optionLabel),
			})
		: null

export type TileSpot = { route: string; tile: TileRef }
const tileSpot = (v: unknown): TileSpot | null => (isObj(v) ? all<TileSpot>({ route: str(v.route, CAPS.route), tile: tileRef(v.tile) }) : null)
// The element a tile click landed on: a selector inside the tile's drawing, and the click as a fraction of the element.
// Its tag, its words and its aria-label find it again once the selector misses: a sibling added or removed above it
// shifts the selector's places. Those three are '' on a target saved before they were kept.
export type TileTarget = { selector: string; x: number; y: number; tag: string; text: string; label: string }
const tileTarget = (v: unknown): TileTarget | null =>
	isObj(v)
		? all<TileTarget>({
				selector: str(v.selector, CAPS.selector),
				x: num(v.x),
				y: num(v.y),
				tag: str(v.tag ?? '', 40),
				text: str(v.text ?? ''),
				label: str(v.label ?? ''),
			})
		: null

// The element a tile click landed on, in the words a pin on the page keeps (dom.ts componentOf, summaryOf): the
// component of ours that wrote it, its path and file, the element and its words, and what that component was showing.
export type TileAbout = { component: string; chain: string[]; file: string; element: string; text: string; state: string }
const tileAbout = (v: unknown): TileAbout | null =>
	isObj(v)
		? all<TileAbout>({
				component: str(v.component),
				chain: strings(v.chain, 10),
				file: str(v.file ?? '', CAPS.route),
				element: str(v.element),
				text: str(v.text, CAPS.text),
				state: str(v.state ?? '', CAPS.text),
			})
		: null

// `layer`: the element sat in a floating layer (a dialog, popover, menu or sheet) when it was picked.
export type ElInfo = { selector: string; component: string; element: string; text: string; state: string; layer?: boolean }
const elInfo = (v: unknown): ElInfo | null => {
	if (!isObj(v)) return null
	const base = all<ElInfo>({
		selector: str(v.selector, CAPS.selector),
		component: str(v.component),
		element: str(v.element),
		text: str(v.text, CAPS.text),
		state: str(v.state ?? '', CAPS.text),
	})
	return base && some<ElInfo>({ ...base, layer: v.layer === undefined ? null : bool(v.layer) })
}

// What finds a pinned element again besides its selector (runtime/agent/dom.ts findOn): its tag, its words and its
// aria-label must agree, it must be drawn by the same component of ours (`comp`, '' when none), and with `layer` known
// it must sit in a floating layer exactly when the pin's did. An empty `tag` asks for the selector alone; a pin saved
// before `layer` was kept is found by its selector and tag (its component was named otherwise then).
// `way`: the selector of the control that opens what the element sits in (the last step of its reveal path): an
// element inside something another control opened is not the pin's. `at`: the middle of the element's box when it was
// last seen, which a look-alike found when the selector misses must be near.
export type Seek = { tag: string; text: string; label: string; comp: string; layer?: boolean; way?: string; at?: { x: number; y: number } }
const seek = (v: unknown): Seek | null => {
	if (!isObj(v)) return null
	const base = all<Seek>({ tag: str(v.tag, 40), text: str(v.text, CAPS.text), label: str(v.label ?? ''), comp: str(v.comp ?? '') })
	return (
		base &&
		some<Seek>({
			...base,
			layer: v.layer === undefined ? null : bool(v.layer),
			way: v.way === undefined ? null : str(v.way, CAPS.selector),
			at: v.at === undefined ? null : point(v.at),
		})
	)
}

// A review's finding (sketch/mcp/tools.py add_notes), as the frame looks for it (runtime/agent/review.ts): the selectors
// and words the agent named its area by, the file whose template draws it, the control the agent said shows it, and the
// way back to it the page learned once it was on screen (a note's `reveal`).
export type ReviewItem = { id: string; selectors: string[]; texts: string[]; file: string; click?: { selector: string; text: string }; way: RevealStep[] }
const reviewItem = (v: unknown): ReviewItem | null => {
	if (!isObj(v)) return null
	const base = all({
		id: str(v.id, 40),
		selectors: strings(v.selectors ?? [], 10, CAPS.selector),
		texts: strings(v.texts ?? [], 10, CAPS.text),
		file: str(v.file ?? '', CAPS.route),
		way: revealPath(v.way ?? []),
	})
	const click = isObj(v.click) ? all({ selector: str(v.click.selector ?? '', CAPS.selector), text: str(v.click.text ?? '', CAPS.text) }) : null
	return base && (click ? { ...base, click } : base)
}
// Why a finding's area is not exact: nothing fits, more than one thing does, or what fits is not drawn.
export const REVIEW_MISSES = ['no match', 'more than one match', 'hidden'] as const
export type ReviewMiss = (typeof REVIEW_MISSES)[number]
// Where a finding's box is now, in the page's viewport (no `rect`: not drawn). `exact`: around every element its selectors and words found, one
// each; `around`: around the nearest container of what they matched; `trigger`: around the control that shows it (a
// dialog's button, a tab), with the `way` to press; `none`: no box. `miss`: why it is not exact ('' when every anchor
// was). `tag` and `text`: what the box is on (its first element). `count`: the exact elements. `inside`: the title of
// the dialog an exact area sits in. `behind`: under the page's open dialog.
export const REVIEW_KINDS = ['exact', 'around', 'trigger', 'none'] as const
export type ReviewBox = {
	id: string
	kind: (typeof REVIEW_KINDS)[number]
	rect?: Rect
	miss: ReviewMiss | ''
	tag: string
	text: string
	count: number
	inside: string
	behind: boolean
	way: RevealStep[]
}
const reviewBox = (v: unknown): ReviewBox | null => {
	if (!isObj(v)) return null
	const base = all<Omit<ReviewBox, 'rect'>>({
		id: str(v.id, 40),
		kind: oneOf(v.kind, REVIEW_KINDS),
		miss: v.miss === '' ? '' : oneOf(v.miss, REVIEW_MISSES),
		tag: str(v.tag ?? '', 40),
		text: str(v.text ?? '', 80),
		count: num(v.count ?? 0),
		inside: str(v.inside ?? '', 80),
		behind: bool(v.behind ?? false),
		way: revealPath(v.way ?? []),
	})
	const at = v.rect === undefined ? undefined : rect(v.rect)
	return base && at !== null ? { ...base, ...(at ? { rect: at } : {}) } : null
}

// One step of the way back to an element inside something that closes (runtime/agent/dom.ts revealOf): the control
// that opened it and how it shows it is open. A path is outermost first, at most MAX_REVEAL steps.
// `press` is a plain control seen opening a floating layer (runtime/agent/openers.ts), with nothing on it that says
// so: its `text` must still agree before it is pressed or stood in for. In a pick, `layer` names that layer while it
// is open, until the frame says whether focus went back to the control when it closed (FromFrame `opener`); the
// shell never saves it.
export const REVEAL_KINDS = ['expanded', 'tab', 'details', 'press'] as const
export const MAX_REVEAL = 6
export type RevealStep = { sel: string; kind: (typeof REVEAL_KINDS)[number]; text?: string; layer?: string }
const revealStep = (v: unknown): RevealStep | null => {
	if (!isObj(v)) return null
	const base = all<RevealStep>({ sel: str(v.sel, CAPS.selector), kind: oneOf(v.kind, REVEAL_KINDS) })
	return base && some<RevealStep>({ ...base, text: v.text === undefined ? null : str(v.text, CAPS.text), layer: v.layer === undefined ? null : str(v.layer, 40) })
}
// A path with a step missing leads nowhere: one unreadable step drops it all.
const revealPath = (v: unknown): RevealStep[] | null => {
	if (!Array.isArray(v) || v.length > MAX_REVEAL) return null
	const out = list(v, MAX_REVEAL, revealStep)
	return out && out.length === v.length ? out : null
}

export type BoxInfo = {
	kind: 'content' | 'empty'
	fx: number
	fy: number
	fw: number
	fh: number
	covers?: string[]
	coversMore?: number
	before?: string
	after?: string
	gap?: number
	axis?: 'vertical' | 'horizontal'
}
const box = (v: unknown): BoxInfo | null => {
	if (!isObj(v)) return null
	const base = all({ kind: oneOf(v.kind, ['content', 'empty'] as const), fx: num(v.fx), fy: num(v.fy), fw: num(v.fw), fh: num(v.fh) })
	if (!base) return null
	return some<BoxInfo>({
		...base,
		covers: strings(v.covers, CAPS.list, CAPS.selector),
		coversMore: num(v.coversMore),
		before: str(v.before, CAPS.text),
		after: str(v.after, CAPS.text),
		gap: num(v.gap),
		axis: oneOf(v.axis, ['vertical', 'horizontal'] as const),
	})
}

// The Demo picks a comment was made on (runtime/shared/picks.ts), as the frame reports them.
const demoPick = (v: unknown): DemoPick | null =>
	isObj(v)
		? all<DemoPick>({
				kind: oneOf(v.kind, ['set', 'state'] as const),
				path: str(v.path, CAPS.route),
				key: str(v.key),
				label: str(v.label),
				option: str(v.option),
				optionLabel: str(v.optionLabel),
				default: bool(v.default),
			})
		: null
const demoEntry = (v: unknown): DemoEntry | null =>
	isObj(v)
		? all<DemoEntry>({
				kind: oneOf(v.kind, ['set', 'state'] as const),
				path: str(v.path, CAPS.route),
				key: str(v.key),
				value: str(v.value),
				options: strings(v.options, CAPS.options),
			})
		: null

// A canvas pill's box and its corner radius.
export type Pill = Rect & { r: number }
const pill = (v: unknown): Pill | null => {
	const b = rect(v)
	const r = isObj(v) ? num(v.r) : null
	return b && r !== null ? { ...b, r: Math.max(0, r) } : null
}

export type Redline = Rect & { label: string; lx: number; ly: number }
const redline = (v: unknown): Redline | null => {
	const r = rect(v)
	if (!r || !isObj(v)) return null
	const rest = all({ label: str(v.label, 20), lx: num(v.lx), ly: num(v.ly) })
	return rest && { ...r, ...rest }
}

// ---- Frame -> shell -----------------------------------------------------------------------
export type FromFrame = {
	// `pages` names each route record the way the canvas does (meta.title, else the component), for the lists.
	ready: { status: string; routes: string[]; pages: Page[] }
	// `key` is the route a note belongs to (runtime/agent/dom.ts routeKey); `path` the route's path alone.
	route: { fullPath: string; path: string; key: string }
	theme: { theme: Theme }
	// The Prototype's own theme switch chose light, dark or system (runtime/viewer/boot.js): the shell saves it, only
	// on the person's own click or key (runtime/shell/theme.ts).
	'theme:choose': { theme: Choice }
	// `backdrop` is the colour a page dialog's backdrop lays over the page ('' with none open), and `layers` the rects of
	// what the page draws above it (the dialog's panel, a menu from it): the shell's Demo pill sits under both, as it
	// did in the page.
	layout: { vw: number; vh: number; navBottom: number; pageLayerOpen: boolean; dialogOpen: boolean; backdrop: string; layers: Rect[] }
	// The Demo pill's rows on this page, in page order, and whether the card's foot offers "Open canvas".
	model: { sets: ModelSet[]; states: ModelState[]; canOpen: boolean }
	// The element under the pointer while a tool picks, its label, and with Alt held the distances to the selection.
	hover: { rect: Rect | null; label: string; lines: Redline[]; alt: boolean; shift: boolean }
	pick: Pick
	// A box being dragged out while a tool picks, or null when the drag ends.
	drag: { rect: Rect | null }
	// Every mounted Demo set and state, with what it shows.
	demo: { entries: DemoEntry[] }
	rects: { req: string; map: Record<string, Rect | null> }
	// `near`: for a tracked element that is gone, the box of what stands in for it (ToFrame track `near`). `behind`: the
	// ids whose element, or stand-in, sits behind the modal dialog on top of the page (dom.ts isBehind).
	track: { map: Record<string, Rect | null>; labels: Record<string, string>; near: Record<string, Rect>; behind: string[] }
	// A floating layer a pick saw open has closed: `ok` when focus went back to the control seen opening it, so that
	// control is its opener (a `press` RevealStep with this `layer`); else it is not.
	opener: { layer: string; ok: boolean }
	// Where the boxes of the review findings the shell tracks (ToFrame `review:track`) are now, every one, whenever any
	// moves or changes. The shell saves how each landed on its note, for the agent to read back: the one message besides
	// `theme:choose` that leads to a write, and it only ever says where an area is, about findings the shell asked after.
	'review:boxes': { boxes: ReviewBox[] }
	// The canvas as it is drawn: what it shows (`view`), the pan and zoom, how wide the zoom pill in the bottom-right
	// corner is, and the boxes of the title and zoom pills (`pills`, with their corner radius), which the pins go under. `tiles` (in the canvas's own coordinates, before pan and zoom), `pages` and `items` (the Show list's rows)
	// come only when they changed: the pan and zoom alone come once per frame while they move.
	canvas: {
		open: boolean
		phone: boolean
		view: string
		zoom: number
		pan: { x: number; y: number }
		corner: number
		pills: Pill[]
		// The live (ringed) tile's id, '' for none: Delete on the keyboard acts on it.
		live: string
		tiles?: CanvasTile[]
		pages?: CanvasPage[]
		items?: PickItem[]
		// One option's states with none built: the option's own tile of its set (where its note goes), and its words.
		empty?: EmptyView | null
	}
	'tile:menu': { tileId: string; rect: Rect }
	// Delete or Backspace on the live tile: the shell asks whether to delete its option. It writes nothing itself.
	'tile:delete': { tileId: string }
	// The zoom pill's %: open its menu at the button's box. `keyboard`: a key pressed it, not a pointer.
	'zoom:menu': { rect: Rect; keyboard: boolean }
	// The phone's title pill: open the Show list under its name, at the name's box, or close it.
	'canvas:show': { rect: Rect; open: boolean }
	// `target`: the element under the click, when the tile's drawing has one there.
	'tile:pick': { spot: TileSpot; fx: number; fy: number; x: number; y: number; target?: TileTarget; about?: TileAbout }
	// The answer to `tile:track` `req`, now and whenever the tiles move: each element's box in its tile, in the canvas's
	// own px from the tile's top left, in the order asked; null when its tile does not draw it.
	'tile:rects': { req: number; list: (Rect | null)[] }
	// A click on the canvas off every tile while a tool is in hand: the shell's comment box closes, as a click outside does.
	'canvas:click': Obj
	// A press in the page while no tool picks (a press while one does comes as a pick): a click outside the shell's
	// notes list and its box, which close.
	down: Obj
	// The answer to `canvas:reveal`: where the spot is on the screen now, or null when the canvas has no such tile.
	'canvas:revealed': { req: string; point: { x: number; y: number } | null }
	// `layer` says whether the page had a layer open when the key went down (a dialog, a menu, a popover, a list).
	// That layer takes Escape itself, before the shell hears of it.
	key: { key: string; mods: string[]; layer: boolean }
	// Tweak's answers: what the selected elements are and hold (`sels`, with the count of alike elements and how many of
	// them could join), the tokens this Runtime styles, how many things each tweaked stack holds, a word next to the
	// pointer (a pick that cannot join), and whether a list row's elements were found. Each part comes only when it
	// changed or was asked for; `req` names the ask it answers ('' when the frame speaks first).
	'tweak:info': TweakInfo
	// Where Tweak's outlines go, once a frame while something moves: the last pick, the others, their alike copies on
	// screen, the hovered element and its name, the elements of a hovered list row. `peek` is Space held in the page.
	'tweak:rects': TweakRects
}
export type TweakCopy = { i: number; from: string; to: string; files: string[]; stem: boolean }
// The element's own facts, for the tweak a first edit makes: where it is and what it says.
export type TweakWhere = {
	selector: string
	component: string
	file: string
	path: string[]
	element: string
	text: string
	label: string
	items: number
	opener: string
	viewport: string
}
// One selected element. `tweak` is the id of the tweak the frame holds for it ('' for none); `classes` and `props` are what
// it has now (props only for a frappe-ui component, `known` being the ones its instance declares); `cs` the computed
// sizes the empty fields show; `notes` the responsive and state variants per category.
export type TweakFacts = {
	ref: string
	tweak: string
	name: string
	kind: string
	classes: string[]
	known: string[]
	props: Record<string, PropValue>
	cs: Record<string, string>
	notes: Record<string, string>
	hasText: boolean
	bordered: boolean
	rolled: string
	stack: boolean
	copies: TweakCopy[]
	where: TweakWhere
}
export type PropValue = string | number | boolean
export type TweakInfo = {
	req: string
	sels?: TweakFacts[]
	total?: number
	joinable?: number
	anchor?: { fx: number; fy: number } | null
	tokens?: Record<string, string[]>
	stacks?: Record<string, number>
	say?: { text: string; x: number; y: number }
	found?: boolean
	// The page was pressed or scrolled while Tweak is the tool: what the shell has open closes, as on a press outside it.
	outside?: boolean
}
export type TweakRects = { sel: Rect | null; others: Rect[]; faint: Rect[]; hover: Rect | null; hoverName: string; hl: Rect[]; peek: boolean }
export type Page = { path: string; title: string }
export type ModelOption = { value: string; label: string; author: string }
// `id` is `set:<path>::<key>` (or `state:…`), what `state:set` names. `value` is the option on show, `view` the canvas view
// that shows the set, `rect` its box on the page when last measured (null when it draws nothing). `path` '' is app-wide.
export type ModelSet = {
	id: string
	key: string
	name: string
	label: string
	file: string
	path: string
	value: string
	view: string
	rect: Rect | null
	options: ModelOption[]
}
// `groups` is there only when the state was declared in groups ({ Data: ['Default', 'Loading'], Access: [...] }).
export type ModelState = { id: string; label: string; kind?: 'role' | 'state'; path: string; value: string; options: string[]; groups?: { title: string; options: string[] }[] }
// `rect` is in the canvas's own coordinates: the screen point is pan + rect * zoom.
// A set's tile also says which `<Variants>` it is (its name and file) and how many options the set has: what Make default
// and Keep only this ask the server for. A lying frame can only name another option for the owner's real click.
export type CanvasTile = {
	id: string
	route: string
	rect: Rect
	tile: TileRef
	label: string
	isDefault: boolean
	author: string
	setName: string
	setFile: string
	setCount: number
	// How many options of the set are drawn as this one's branches.
	branches: number
}
// What the canvas found on a page, enough to tell whether a pinned tile still exists (sets by key with their option
// values, states by key with their options, and the set options a component state can name, as slugs). A set's `also`:
// the other routes that draw it but do not list it. `main`: the path of its component's main page, on a route that
// lists only the states it adds to it (runtime/variants/picker.ts foldRoutes and oncePerSet).
export type CanvasPage = { path: string; title: string; sets: { key: string; options: string[]; also?: string[] }[]; states: { key: string; options: string[] }[]; ofs: string[]; main?: string }
// An option's States view that has nothing to show (runtime/variants/Canvas.vue): the shell says so and offers Ask
// agent, a note on `spot` that opens with the set, the option and its file.
export type EmptyView = { spot: TileSpot; set: string; option: string; file: string }
const emptyView = (v: unknown): EmptyView | null =>
	isObj(v) ? all<EmptyView>({ spot: tileSpot(v.spot), set: str(v.set), option: str(v.option), file: str(v.file ?? '', CAPS.route) }) : null
// One row of the Show list (runtime/variants/picker.ts PickItem).
export type PickItem = { value: string; label: string; sub: string; short: string; group: 'sets' | 'pages'; options: string[] }
export type ComponentInfo = { component: string; chain: string[]; file: string }
// One element picked in the page. `ref` names it for later messages (selection, step, track), so the frame
// can find the same element again while it lives; `selector` is the fallback once it is gone.
// `kind` is how: a click (`keyboard` when Enter on a focused element made it), a dragged box, or a step to
// the parent or child of the selection. `x, y` is where the box points.
export type Pick = {
	kind: 'click' | 'box' | 'step'
	ref: string
	el: ElInfo
	label: string
	component: ComponentInfo
	rect: Rect
	x: number
	y: number
	shift: boolean
	keyboard: boolean
	picks: DemoPick[]
	box?: BoxInfo
	// What was open around it, for a pin to open it again once it has closed.
	reveal?: RevealStep[]
}

const point = (v: unknown) => (isObj(v) ? all({ x: num(v.x), y: num(v.y) }) : null)
const rectOrNull = (v: unknown): Rect | null => (v === null ? null : rect(v))
// `record` drops a null value, so a rect that is gone (null) is kept as a marker and read back here.
const rectMap = (v: unknown) => {
	if (!isObj(v)) return null
	const out: Record<string, Rect | null> = {}
	for (const [k, x] of Object.entries(v).slice(0, CAPS.tracked)) out[k.slice(0, CAPS.label)] = rectOrNull(x)
	return out
}
const modelOption = (v: unknown): ModelOption | null =>
	isObj(v) ? all<ModelOption>({ value: str(v.value), label: str(v.label), author: str(v.author ?? '') }) : null
// `rect` may be null (a set that draws nothing), which `all` would read as unreadable: it is read on its own.
const modelSet = (v: unknown): ModelSet | null => {
	if (!isObj(v)) return null
	const base = all<Omit<ModelSet, 'rect'>>({
		id: str(v.id),
		key: str(v.key),
		name: str(v.name),
		label: str(v.label),
		file: str(v.file, CAPS.route),
		path: str(v.path, CAPS.route),
		value: str(v.value),
		view: str(v.view, CAPS.route),
		options: list(v.options, CAPS.options, modelOption),
	})
	return base && { ...base, rect: v.rect == null ? null : rect(v.rect) }
}
const stateGroup = (v: unknown) => (isObj(v) ? all<{ title: string; options: string[] }>({ title: str(v.title), options: strings(v.options, CAPS.options) }) : null)
const modelState = (v: unknown): ModelState | null => {
	if (!isObj(v)) return null
	const base = all<Omit<ModelState, 'groups'>>({ id: str(v.id), label: str(v.label), path: str(v.path, CAPS.route), value: str(v.value), options: strings(v.options, CAPS.options) })
	return base && some<ModelState>({ ...base, kind: v.kind === undefined ? null : oneOf(v.kind, ['role', 'state'] as const), groups: v.groups === undefined ? null : list(v.groups, CAPS.options, stateGroup) })
}
const canvasTile = (v: unknown): CanvasTile | null =>
	isObj(v)
		? all<CanvasTile>({
				id: str(v.id),
				route: str(v.route, CAPS.route),
				rect: rect(v.rect),
				tile: tileRef(v.tile),
				label: str(v.label),
				isDefault: bool(v.isDefault ?? false),
				author: str(v.author ?? ''),
				setName: str(v.setName ?? ''),
				setFile: str(v.setFile ?? '', CAPS.route),
				setCount: num(v.setCount ?? 0),
				branches: num(v.branches ?? 0),
			})
		: null
const keyed = (v: unknown) => (isObj(v) ? all<{ key: string; options: string[] }>({ key: str(v.key), options: strings(v.options, CAPS.options) }) : null)
const pageSet = (v: unknown) => {
	const k = keyed(v)
	return k && isObj(v) ? some<CanvasPage['sets'][number]>({ ...k, also: v.also === undefined ? undefined : strings(v.also, CAPS.tiles, CAPS.route) }) : null
}
const canvasPage = (v: unknown): CanvasPage | null => {
	if (!isObj(v)) return null
	const base = all<Omit<CanvasPage, 'main'>>({
		path: str(v.path, CAPS.route),
		title: str(v.title),
		sets: list(v.sets, CAPS.sets, pageSet),
		states: list(v.states, CAPS.sets, keyed),
		ofs: strings(v.ofs ?? [], CAPS.tiles),
	})
	return base && some<CanvasPage>({ ...base, main: str(v.main, CAPS.route) })
}
const pickItem = (v: unknown): PickItem | null =>
	isObj(v)
		? all<PickItem>({
				value: str(v.value, CAPS.route),
				label: str(v.label),
				sub: str(v.sub ?? ''),
				short: str(v.short, 40),
				group: oneOf(v.group, ['sets', 'pages'] as const),
				options: strings(v.options ?? [], CAPS.options),
			})
		: null
// A list that may be left out: absent stays absent, present must read.
const maybe = <T>(v: unknown, read: (v: unknown) => T | null): T | null | undefined => (v === undefined ? undefined : read(v))
const page = (v: unknown): Page | null => (isObj(v) ? all<Page>({ path: str(v.path, CAPS.route), title: str(v.title) }) : null)
const componentInfo = (v: unknown): ComponentInfo | null =>
	isObj(v) ? all<ComponentInfo>({ component: str(v.component), chain: strings(v.chain, 10), file: str(v.file ?? '', CAPS.route) }) : null

// ---- Tweak ---------------------------------------------------------------------------------
const point2 = (v: unknown, a: string, b: string) => {
	if (!isObj(v)) return null
	const [x, y] = [num(v[a]), num(v[b])]
	return x === null || y === null ? null : ({ [a]: x, [b]: y } as { fx: number; fy: number })
}
const classList = (v: unknown) => strings(v, CAPS.classes, 200)
// A prop value: the enum string a frappe-ui prop takes, or a number or boolean. Anything else is left out.
const propValue = (v: unknown): PropValue | null => (typeof v === 'string' ? v.slice(0, CAPS.label) : typeof v === 'number' ? num(v) : typeof v === 'boolean' ? v : null)
const props = (v: unknown) => record(v ?? {}, 20, propValue)
const tweakCopy = (v: unknown): TweakCopy | null =>
	isObj(v)
		? all<TweakCopy>({
				i: typeof v.i === 'number' && Number.isInteger(v.i) && v.i >= 0 && v.i < 1000 ? v.i : null,
				from: str(v.from, CAPS.text),
				to: str(v.to, CAPS.text),
				files: strings(v.files ?? [], 3, CAPS.route),
				stem: bool(v.stem ?? false),
			})
		: null
const tweakWhere = (v: unknown): TweakWhere | null =>
	isObj(v)
		? all<TweakWhere>({
				selector: str(v.selector, CAPS.selector),
				component: str(v.component ?? ''),
				file: str(v.file ?? '', CAPS.route),
				path: strings(v.path ?? [], 10),
				element: str(v.element ?? ''),
				text: str(v.text ?? '', CAPS.text),
				label: str(v.label ?? ''),
				items: num(v.items ?? 0),
				opener: str(v.opener ?? '', CAPS.selector),
				viewport: str(v.viewport ?? '', 40),
			})
		: null
const tweakFacts = (v: unknown): TweakFacts | null =>
	isObj(v)
		? all<TweakFacts>({
				ref: str(v.ref, 40),
				tweak: str(v.tweak ?? '', 40),
				name: str(v.name ?? ''),
				kind: str(v.kind ?? ''),
				classes: classList(v.classes),
				known: strings(v.known ?? [], 20, 40),
				props: props(v.props),
				cs: record(v.cs ?? {}, 30, (x) => str(x, 60)),
				notes: record(v.notes ?? {}, 20, (x) => str(x)),
				hasText: bool(v.hasText ?? false),
				bordered: bool(v.bordered ?? false),
				rolled: str(v.rolled ?? '', 40),
				stack: bool(v.stack ?? false),
				copies: list(v.copies ?? [], 6, tweakCopy),
				where: tweakWhere(v.where),
			})
		: null

export const fromFrame: { [K in keyof FromFrame]: (d: Obj) => FromFrame[K] | null } = {
	ready: (d) => all({ status: str(d.status, 40), routes: strings(d.routes, CAPS.list, CAPS.route), pages: list(d.pages ?? [], CAPS.list, page) }),
	route: (d) => all({ fullPath: str(d.fullPath, CAPS.route), path: str(d.path, CAPS.route), key: str(d.key, CAPS.route) }),
	theme: (d) => all({ theme: oneOf(d.theme, THEMES) }),
	'theme:choose': (d) => all({ theme: oneOf(d.theme, CHOICES) }),
	layout: (d) =>
		all({
			vw: num(d.vw),
			vh: num(d.vh),
			navBottom: num(d.navBottom),
			pageLayerOpen: bool(d.pageLayerOpen),
			dialogOpen: bool(d.dialogOpen ?? false),
			// Only a tint: one that does not read is no tint, and the rest of the layout still holds.
			backdrop: color(d.backdrop ?? '') ?? '',
			layers: list(d.layers ?? [], CAPS.list, rect) ?? [],
		}),
	model: (d) => all({ sets: list(d.sets, CAPS.sets, modelSet), states: list(d.states, CAPS.sets, modelState), canOpen: bool(d.canOpen ?? false) }),
	hover: (d) => {
		const keys = all({ alt: bool(d.alt ?? false), shift: bool(d.shift ?? false) })
		if (!keys) return null
		if (d.rect === null) return { rect: null, label: '', lines: [], ...keys }
		const r = all({ rect: rect(d.rect), label: str(d.label), lines: list(d.lines ?? [], CAPS.list, redline) })
		return r && { ...r, ...keys }
	},
	pick: (d) => {
		const base = all({
			kind: oneOf(d.kind, ['click', 'box', 'step'] as const),
			ref: str(d.ref, 40),
			el: elInfo(d.el),
			label: str(d.label),
			component: componentInfo(d.component),
			rect: rect(d.rect),
			x: num(d.x),
			y: num(d.y),
			shift: bool(d.shift ?? false),
			keyboard: bool(d.keyboard ?? false),
			picks: list(d.picks ?? [], CAPS.sets, demoPick),
		})
		return base && some<Pick>({ ...base, box: d.box === undefined ? null : box(d.box), reveal: d.reveal === undefined ? null : revealPath(d.reveal) })
	},
	drag: (d) => ({ rect: d.rect === null ? null : rect(d.rect) }),
	demo: (d) => all({ entries: list(d.entries, CAPS.sets, demoEntry) }),
	rects: (d) => all({ req: str(d.req, 40), map: rectMap(d.map) }),
	track: (d) => all({ map: rectMap(d.map), labels: record(d.labels ?? {}, CAPS.tracked, (x) => str(x)), near: record(d.near ?? {}, CAPS.tracked, rect), behind: strings(d.behind ?? [], CAPS.tracked) }),
	opener: (d) => all({ layer: str(d.layer, 40), ok: bool(d.ok) }),
	'review:boxes': (d) => all({ boxes: list(d.boxes, MAX_REVIEW, reviewBox) }),
	canvas: (d) => {
		const base = all({
			open: bool(d.open),
			phone: bool(d.phone),
			view: str(d.view, CAPS.route),
			// A zoom of zero or less cannot be drawn (the pins divide by it).
			zoom: typeof d.zoom === 'number' && d.zoom > 0 ? num(Math.max(d.zoom, 0.01)) : null,
			pan: point(d.pan),
			corner: num(d.corner ?? 0),
			pills: list(d.pills ?? [], 4, pill),
			live: str(d.live ?? ''),
		})
		if (!base) return null
		// Unreadable, it is no empty view: the canvas still draws.
		const empty = d.empty == null ? null : emptyView(d.empty)
		const parts = {
			tiles: maybe(d.tiles, (v) => list(v, CAPS.tiles, canvasTile)),
			pages: maybe(d.pages, (v) => list(v, CAPS.list, canvasPage)),
			items: maybe(d.items, (v) => list(v, CAPS.tiles, pickItem)),
		}
		if (Object.values(parts).some((x) => x === null)) return null
		return { ...some<typeof base & typeof parts>({ ...base, ...parts }), empty }
	},
	'tile:menu': (d) => all({ tileId: str(d.tileId), rect: rect(d.rect) }),
	'tile:delete': (d) => all({ tileId: str(d.tileId) }),
	'zoom:menu': (d) => all({ rect: rect(d.rect), keyboard: bool(d.keyboard ?? false) }),
	'canvas:show': (d) => all({ rect: rect(d.rect), open: bool(d.open) }),
	'tile:pick': (d) => {
		const target = d.target === undefined ? undefined : tileTarget(d.target)
		const about = target && d.about !== undefined ? tileAbout(d.about) : null
		const hit = all({ spot: tileSpot(d.spot), fx: num(d.fx), fy: num(d.fy), x: num(d.x), y: num(d.y) })
		return hit && (target ? { ...hit, target, ...(about ? { about } : {}) } : hit)
	},
	'tile:rects': (d) => all({ req: num(d.req), list: Array.isArray(d.list) ? d.list.slice(0, CAPS.rects).map(rectOrNull) : null }),
	'canvas:click': () => ({}),
	down: () => ({}),
	'canvas:revealed': (d) => {
		const req = str(d.req, 40)
		if (req === null) return null
		if (d.point === null) return { req, point: null }
		const p = point(d.point)
		return p && { req, point: p }
	},
	// Escape and the tool shortcuts only: the frame has the focus while a person works in the page.
	key: (d) =>
		all({
			key: oneOf(d.key, ['Escape', 'n', 't', 'c', 'N', 'T', 'C']),
			mods: list(d.mods, 4, (m) => oneOf(m, ['shift', 'alt', 'ctrl', 'meta'] as const)),
			layer: bool(d.layer ?? false),
		}),
	'tweak:info': (d) => {
		const req = str(d.req ?? '', 40)
		if (req === null) return null
		const out: TweakInfo = { req }
		if (d.sels !== undefined) {
			const sels = list(d.sels, CAPS.alike, tweakFacts)
			if (!sels) return null
			out.sels = sels
		}
		for (const k of ['total', 'joinable'] as const) if (d[k] !== undefined) out[k] = num(d[k]) ?? 0
		if (d.anchor !== undefined) out.anchor = d.anchor === null ? null : point2(d.anchor, 'fx', 'fy')
		if (d.tokens !== undefined) out.tokens = record(d.tokens, 20, (x) => strings(x, CAPS.tokens, 60)) ?? undefined
		if (d.stacks !== undefined) out.stacks = record(d.stacks, CAPS.tweaks, num) ?? undefined
		if (d.say !== undefined) out.say = (isObj(d.say) && all({ text: str(d.say.text), x: num(d.say.x), y: num(d.say.y) })) || undefined
		if (d.found !== undefined) out.found = bool(d.found) ?? false
		if (d.outside !== undefined) out.outside = bool(d.outside) ?? false
		return out
	},
	// `sel` and `hover` may be null (nothing picked, nothing under the pointer), which `all` would read as unreadable.
	'tweak:rects': (d) => {
		const sel = d.sel == null ? null : rect(d.sel)
		const hover = d.hover == null ? null : rect(d.hover)
		if ((d.sel != null && !sel) || (d.hover != null && !hover)) return null
		const rest = all({
			others: list(d.others ?? [], CAPS.alike, rect),
			faint: list(d.faint ?? [], CAPS.alike, rect),
			hoverName: str(d.hoverName ?? ''),
			hl: list(d.hl ?? [], CAPS.alike, rect),
			peek: bool(d.peek ?? false),
		})
		return rest && { sel, hover, ...rest }
	},
}

// ---- Shell -> frame -----------------------------------------------------------------------
// A pick to put the Demo back on: which set or state, and the option.
export type PickRef = { kind: 'set' | 'state'; path: string; key: string; option: string }
const pickRef = (v: unknown): PickRef | null =>
	isObj(v) ? all<PickRef>({ kind: oneOf(v.kind, ['set', 'state'] as const), path: str(v.path, CAPS.route), key: str(v.key), option: str(v.option) }) : null

export type TileTracked = { tile: string; fx: number; fy: number; target: TileTarget }
const NO_TILE: TileTracked = { tile: '', fx: 0, fy: 0, target: { selector: '', x: 0, y: 0, tag: '', text: '', label: '' } }

export type ToFrame = {
	// `active` is the tool picking in the page now: the frame catches the pointer only then.
	tool: { mode: Mode; active: boolean }
	// The elements of the open box (by the refs their picks carried), and its dragged box, for Alt's distances. `drop`:
	// the box has just closed, and the hover outline waits for the pointer to move.
	selection: { refs: string[]; box?: BoxInfo; drop?: boolean }
	// Parent or child of the box's first element (the \ and Enter keys). The frame answers with a `step` pick.
	step: { dir: 'parent' | 'child'; ref: string }
	// `seek`, per selector: what else must agree for an element to count as found (Seek).
	resolve: { req: string; selectors: string[]; seek?: Record<string, Seek> }
	// What the shell draws on page elements (pins, outlines): id -> selector, and id -> ref for an element picked
	// this visit, tried first. The frame answers with `track` now and whenever they move. `seek`, per id: what else
	// must agree for an element to count as found.
	// `near`: the controls that may stand in for an element while it is gone (its reveal path), nearest first; the first
	// one drawn, and no bigger than half the viewport, does.
	track: { map: Record<string, string>; refs: Record<string, string>; near: Record<string, RevealStep[]>; seek?: Record<string, Seek> }
	// Press a control on the way to an element (a RevealStep), unless it is open already.
	open: RevealStep
	nav: { path: string }
	'state:set': { id: string; value: string }
	'picks:apply': { picks: PickRef[] }
	// Open the canvas on a view, or show another view in it when it is open.
	'canvas:open': { view?: string }
	'canvas:close': Obj
	// Bring a tile into view, `fx, fy` being the spot on it as a fraction, or on `target` when its tile draws it. The frame
	// answers with `canvas:revealed`.
	'canvas:reveal': { req: string; spot: TileSpot; fx: number; fy: number; target?: TileTarget }
	// The elements pins sit on inside tiles: each tile's id, the pin's element and its fraction of the tile (where to look
	// first among elements alike). The frame answers with `tile:rects`, in the same order.
	'tile:track': { req: number; list: TileTracked[] }
	// The zoom menu's pick: fit the tiles, or a zoom.
	'canvas:zoom': { to: ZoomTo }
	// The tool picking tiles, '' while browsing: a click on a tile is then a `tile:pick`, not opening it live.
	'canvas:tool': { tool: '' | 'comment' | 'note' }
	// Where the shell's chrome sits, for the page's own chrome to keep clear of it. Any field may be left out.
	// `busyTile` is the tile whose action the shell is saving and `menuTile` the one whose menu is open ('' for none);
	// `landed` the option a write has just put in place, which the canvas rings once it is drawn; `showOpen` whether the
	// phone's Show list is open, `zoomMenu` whether the zoom menu is.
	display: {
		newOptions?: string[]
		reserve?: number
		corner?: string
		busyTile?: string
		menuTile?: string
		landed?: { set: string; option: string }
		showOpen?: boolean
		zoomMenu?: boolean
	}
	// Sort and measure the Demo's rows again (the card opened, a row is hovered): the frame answers with `model`.
	'model:measure': Obj
	// The tile menu's Open page, and States (the option's component states).
	'tile:open': { tileId: string }
	'tile:states': { tileId: string }
	// The two facts the frame's status screen (empty, building, needs a fix) words itself by: sent with that screen up,
	// and again whenever the agent starts or stops building.
	copy: { owner: boolean; building: boolean }
	scrollTo: { selector: string; smooth: boolean; seek?: Seek }
	// The review findings of this page: the frame keeps their boxes measured, as it does a pin's element, and answers
	// with `review:boxes`. An empty list stops it. `review:scroll` brings one's area into view.
	'review:track': { items: ReviewItem[] }
	'review:scroll': { id: string }
	// Escape pressed in the shell while a page menu, popover or list is open: the page's own layer takes it.
	escape: Obj
	// A press on the Demo pill: the page's open menus, popovers and dialog close as on a press outside them.
	outside: Obj
	// Tweak's selection, which the frame holds (the page's elements are there): clear it, take every alike copy in, step
	// to the parent or child, find a list row's tweaks (`ids`; the answer says `found`) and then select them, outline a
	// hovered row's elements, or ask for the facts again. `keys` is Shift and Space as the shell hears them.
	'tweak:inspect': { req: string; op: TweakOp; ids?: string[]; shift?: boolean; peek?: boolean }
	// A class list per element, by its ref: tried on while a dropdown hovers a row, kept, or put back.
	'tweak:preview': { req: string; edits: ClassEdit[] }
	'tweak:commit': { req: string; edits: ClassEdit[] }
	'tweak:cancel': { req: string; edits: ClassEdit[] }
	// A frappe-ui prop per element: tried on, kept, or put back. A null value is no value.
	'tweak:props': { req: string; key: string; phase: 'preview' | 'commit' | 'cancel'; edits: PropEdit[] }
	// One of an element's hard-coded texts, written in place.
	'tweak:copy': { req: string; ref: string; i: number; to: string; stem: boolean }
	// The tweaks the person keeps (their own design data: classes, props and copy edits), for the frame to keep applied,
	// and the elements each new one was made on (`bind`: tweak id -> ref).
	'tweak:reapply': { tweaks: TweakSync[]; bind: Record<string, string> }
}
export const ZOOM_TO = ['fit', '0.5', '1', '2'] as const
export type ZoomTo = (typeof ZOOM_TO)[number]
export const TWEAK_OPS = ['clear', 'all', 'parent', 'child', 'find', 'select', 'highlight', 'refresh', 'keys'] as const
export type TweakOp = (typeof TWEAK_OPS)[number]
export type ClassEdit = { ref: string; classes: string[] }
export type PropEdit = { ref: string; value: PropValue | null }
// What the frame needs of a tweak to keep it on the page: never who made it, never a note.
export type TweakSync = {
	id: string
	route: string
	selector: string
	// What opens the floating layer the element lives in, for a list row to open it again.
	opener: string
	original: { classes: string[]; props: Record<string, PropValue> }
	classes: string[]
	props: Record<string, PropValue>
	copies: { i: number; from: string; to: string; stem: boolean }[]
}
const classEdit = (v: unknown): ClassEdit | null => (isObj(v) ? all<ClassEdit>({ ref: str(v.ref, 40), classes: classList(v.classes) }) : null)
const propEdit = (v: unknown): PropEdit | null => {
	if (!isObj(v)) return null
	const ref = str(v.ref, 40)
	if (ref === null) return null
	return { ref, value: v.value === null || v.value === undefined ? null : propValue(v.value) }
}
const tweakSync = (v: unknown): TweakSync | null => {
	if (!isObj(v) || !isObj(v.original)) return null
	const original = all<TweakSync['original']>({ classes: classList(v.original.classes), props: props(v.original.props) })
	return all<TweakSync>({
		id: str(v.id, 40),
		route: str(v.route, CAPS.route),
		selector: str(v.selector, CAPS.selector),
		opener: str(v.opener ?? '', CAPS.selector),
		original,
		classes: classList(v.classes),
		props: props(v.props),
		copies: list(v.copies ?? [], 6, (c) => {
			const r = tweakCopy(c)
			return r && { i: r.i, from: r.from, to: r.to, stem: r.stem }
		}),
	})
}

// The frame checks `e.source === parent` and these, so a message from anywhere else does nothing.
// Stand-ins per tracked element: the steps of its reveal path.
export const NEAR = MAX_REVEAL
export const toFrame: { [K in keyof ToFrame]: (d: Obj) => ToFrame[K] | null } = {
	tool: (d) => all({ mode: oneOf(d.mode, MODES), active: bool(d.active) }),
	selection: (d) => {
		const refs = strings(d.refs, CAPS.rects, 40)
		return refs && some({ refs, box: d.box === undefined ? null : box(d.box), drop: d.drop === undefined ? null : bool(d.drop) })
	},
	step: (d) => all({ dir: oneOf(d.dir, ['parent', 'child'] as const), ref: str(d.ref, 40) }),
	resolve: (d) => {
		const base = all({ req: str(d.req, 40), selectors: strings(d.selectors, CAPS.rects, CAPS.selector) })
		return base && some({ ...base, seek: d.seek === undefined ? null : record(d.seek, CAPS.rects, seek) })
	},
	track: (d) => {
		const map = record(d.map, CAPS.tracked, (x) => str(x, CAPS.selector))
		const refs = record(d.refs ?? {}, CAPS.tracked, (x) => str(x, 40))
		const near = record(d.near ?? {}, CAPS.tracked, (x) => list(x, NEAR, revealStep))
		const seeks = record(d.seek ?? {}, CAPS.tracked, seek)
		return map && refs && near && seeks && { map, refs, near, seek: seeks }
	},
	open: revealStep,
	nav: (d) => all({ path: str(d.path, CAPS.route) }),
	'state:set': (d) => all({ id: str(d.id), value: str(d.value) }),
	'picks:apply': (d) => all({ picks: list(d.picks, CAPS.sets, pickRef) }),
	'canvas:open': (d) => some({ view: str(d.view, CAPS.route) }),
	'canvas:close': () => ({}),
	'canvas:reveal': (d) => {
		const target = d.target === undefined ? undefined : tileTarget(d.target)
		const at = all({ req: str(d.req, 40), spot: tileSpot(d.spot), fx: num(d.fx), fy: num(d.fy) })
		return at && (target ? { ...at, target } : at)
	},
	// An unreadable entry stays as one that finds nothing, so the answer keeps the order.
	'tile:track': (d) =>
		all({
			req: num(d.req),
			list: Array.isArray(d.list)
				? d.list.slice(0, CAPS.rects).map((x) => (isObj(x) && all<TileTracked>({ tile: str(x.tile), fx: num(x.fx), fy: num(x.fy), target: tileTarget(x.target) })) || NO_TILE)
				: null,
		}),
	'canvas:zoom': (d) => all({ to: oneOf(d.to, ZOOM_TO) }),
	'canvas:tool': (d) => all({ tool: oneOf(d.tool, ['', 'comment', 'note'] as const) }),
	display: (d) =>
		some({
			newOptions: strings(d.newOptions, CAPS.options),
			reserve: num(d.reserve),
			corner: str(d.corner, 40),
			busyTile: str(d.busyTile),
			menuTile: str(d.menuTile),
			landed: isObj(d.landed) ? all({ set: str(d.landed.set), option: str(d.landed.option) }) : null,
			showOpen: d.showOpen === undefined ? null : bool(d.showOpen),
			zoomMenu: d.zoomMenu === undefined ? null : bool(d.zoomMenu),
		}),
	'model:measure': () => ({}),
	'tile:open': (d) => all({ tileId: str(d.tileId) }),
	'tile:states': (d) => all({ tileId: str(d.tileId) }),
	copy: (d) => all({ owner: bool(d.owner), building: bool(d.building) }),
	scrollTo: (d) => {
		const base = all({ selector: str(d.selector, CAPS.selector), smooth: bool(d.smooth ?? false) })
		return base && some({ ...base, seek: d.seek === undefined ? null : seek(d.seek) })
	},
	'review:track': (d) => all({ items: list(d.items, MAX_REVIEW, reviewItem) }),
	'review:scroll': (d) => all({ id: str(d.id, 40) }),
	escape: () => ({}),
	outside: () => ({}),
	'tweak:inspect': (d) => {
		const base = all({ req: str(d.req, 40), op: oneOf(d.op, TWEAK_OPS) })
		return base && some({ ...base, ids: d.ids === undefined ? null : strings(d.ids, CAPS.alike, 40), shift: d.shift === undefined ? null : bool(d.shift), peek: d.peek === undefined ? null : bool(d.peek) })
	},
	'tweak:preview': (d) => all({ req: str(d.req, 40), edits: list(d.edits, CAPS.alike, classEdit) }),
	'tweak:commit': (d) => all({ req: str(d.req, 40), edits: list(d.edits, CAPS.alike, classEdit) }),
	'tweak:cancel': (d) => all({ req: str(d.req, 40), edits: list(d.edits, CAPS.alike, classEdit) }),
	'tweak:props': (d) =>
		all({
			req: str(d.req, 40),
			key: str(d.key, 40),
			phase: oneOf(d.phase, ['preview', 'commit', 'cancel'] as const),
			edits: list(d.edits, CAPS.alike, propEdit),
		}),
	'tweak:copy': (d) =>
		all({
			req: str(d.req, 40),
			ref: str(d.ref, 40),
			i: typeof d.i === 'number' && Number.isInteger(d.i) && d.i >= 0 && d.i < 1000 ? d.i : null,
			to: str(d.to, CAPS.text),
			stem: bool(d.stem ?? false),
		}),
	'tweak:reapply': (d) => all({ tweaks: list(d.tweaks, CAPS.tweaks, tweakSync), bind: record(d.bind ?? {}, CAPS.alike, (x) => str(x, 40)) }),
}

// ---- Envelope -----------------------------------------------------------------------------
export type Message<M, K extends keyof M = keyof M> = { type: K; data: M[K] }

// One message on the wire: { channel, type, data }.
export function envelope<M, K extends keyof M>(type: K, data: M[K]) {
	return { channel: CHANNEL, type, data }
}

// Read one message against a validator table: null unless it is ours, of a known type, and valid.
export function read<M>(raw: unknown, table: { [K in keyof M]: (d: Obj) => M[K] | null }): Message<M> | null {
	if (!isObj(raw) || raw.channel !== CHANNEL || typeof raw.type !== 'string') return null
	if (!Object.prototype.hasOwnProperty.call(table, raw.type)) return null
	const type = raw.type as keyof M
	const data = table[type](isObj(raw.data) ? raw.data : {})
	return data === null ? null : { type, data }
}
