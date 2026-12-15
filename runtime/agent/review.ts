// The boxes of a review's findings (sketch/mcp/tools.py add_notes). The agent names each finding's area by selectors
// and words; it never saw the page, so nothing here guesses. A selector counts only when exactly one drawn element
// matches it, and words only when exactly one smallest element says them (the file whose template drew it may tell two
// apart). The box takes in every element that counts, 4px out, and is measured again as the page scrolls and changes,
// never kept as coordinates.
//
// When none counts, the box goes, in turn: around the control that shows the area (the one the agent named, or the
// deepest one of the way the page learned when the area was last on screen: a dialog's button, a tab); around the
// nearest container of everything the anchors did match, or else the root of the file's component, when either is no
// more than half the screen ("Around here"); or nowhere. Never at a stored or guessed spot.
import { componentOf, drawn, fileOfName, isBehind, isOpener, isOurs, layerOf, nameOfType, openerSelector, resolve, revealOf, textOf, topModal } from './dom'
import type { FromFrame, Rect, ReviewBox, ReviewItem, ReviewMiss, RevealStep, ToFrame } from '../shared/protocol'

type Post = <K extends keyof FromFrame>(type: K, data: FromFrame[K]) => void
type Outcome = { el: Element } | { miss: ReviewMiss; seen: Element[] }
// What one finding resolved to, until the page changes: the elements its box is around, and what to tell the shell.
type Found = { kind: ReviewBox['kind']; els: Element[]; miss: ReviewMiss | ''; count: number; way: RevealStep[]; inside: string }

const NOT_CONTENT = new Set(['SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT', 'HEAD', 'META', 'LINK', 'TITLE'])
// Worst last: the reason given when anchors miss for different reasons.
const MISS_ORDER: ReviewMiss[] = ['no match', 'hidden', 'more than one match']
const PAD = 4
// A burst of changes (a dialog's enter animation) is looked at once it settles.
const SETTLE_MS = 200

const squash = (t: string) => t.replace(/\s+/g, ' ').trim().toLowerCase()
const shown = (el: Element) => drawn(el) && getComputedStyle(el).visibility === 'visible'
const worst = (misses: ReviewMiss[]) => MISS_ORDER[Math.max(0, ...misses.map((m) => MISS_ORDER.indexOf(m)))]

function bySelector(selector: string): Outcome {
	let all: Element[]
	try {
		all = [...document.querySelectorAll(selector)].filter((el) => !isOurs(el))
	} catch {
		return { miss: 'no match', seen: [] }
	}
	const on = all.filter(shown)
	if (on.length === 1) return { el: on[0] }
	return { miss: on.length ? 'more than one match' : all.length ? 'hidden' : 'no match', seen: on }
}

// The smallest elements whose own words are `text`: none of their children says it all by itself.
function sayers(text: string): Element[] {
	const want = squash(text)
	if (!want) return []
	const hits = [...document.body.querySelectorAll('*')].filter(
		(el) => !NOT_CONTENT.has(el.tagName) && !isOurs(el) && squash(el.textContent ?? '').includes(want) && squash(textOf(el, 4000)) === want,
	)
	return hits.filter((el) => !hits.some((o) => o !== el && el.contains(o)))
}

// The control words are on, when they are all it says (a button's label is in a span): the box is the control's.
const CONTROL = 'button, a, label, summary, [role="button"], [role="tab"], [role="menuitem"], [role="option"]'
function ownerOf(el: Element, want: string): Element {
	const c = el.closest(CONTROL)
	return c && !isOurs(c) && squash(textOf(c, 4000)) === want ? c : el
}

function byText(text: string, file: string): Outcome {
	const all = sayers(text).map((el) => ownerOf(el, squash(text)))
	const on = all.filter(shown)
	if (on.length === 1) return { el: on[0] }
	if (!on.length) return { miss: all.length ? 'hidden' : 'no match', seen: [] }
	const own = file ? on.filter((el) => componentOf(el).file === file) : []
	return own.length === 1 ? { el: own[0] } : { miss: 'more than one match', seen: on }
}

// The root elements of every mounted instance of the component `file` holds, in page order.
function rootsOf(file: string): Element[] {
	const out: Element[] = []
	const elsOf = (vn: any): Element[] => (vn?.el instanceof Element ? [vn.el] : Array.isArray(vn?.children) ? vn.children.flatMap(elsOf) : [])
	const walk = (vn: any) => {
		if (!vn || typeof vn !== 'object') return
		if (vn.component) {
			if (fileOfName(nameOfType(vn.component.type)) === file) out.push(...elsOf(vn.component.subTree))
			else walk(vn.component.subTree)
			return
		}
		if (vn.suspense) walk(vn.suspense.activeBranch)
		if (Array.isArray(vn.children)) vn.children.forEach(walk)
	}
	walk((document.querySelector('#app') as any)?._vnode)
	return out.filter((el) => !isOurs(el))
}

const fits = (el: Element) => {
	if (el === document.body || el === document.documentElement || el.id === 'app') return false
	const r = el.getBoundingClientRect()
	return shown(el) && r.width * r.height <= (innerWidth * innerHeight) / 2
}
function commonAncestor(els: Element[]): Element | null {
	let a: Element | null = els[0] ?? null
	for (const el of els.slice(1)) while (a && !a.contains(el)) a = a.parentElement
	return a
}

// The dialog an element sits in, by its title: what labels it, else its first heading.
function insideOf(el: Element): string {
	const layer = layerOf(el)
	if (!layer || !['dialog', 'alertdialog'].includes(layer.getAttribute('role') ?? '')) return ''
	const by = layer.getAttribute('aria-labelledby')
	const label = by ? document.getElementById(by) : null
	const heading = layer.querySelector('h1, h2, h3, h4')
	return (label && textOf(label, 60)) || (heading ? textOf(heading, 60) : '')
}

// The control the agent named as showing the area, as a step the shell can ask to press (pick.ts `open`).
function clickStep(click: ReviewItem['click']): { el: Element; step: RevealStep } | null {
	if (!click) return null
	const o = click.selector ? bySelector(click.selector) : click.text ? byText(click.text, '') : null
	if (!o || !('el' in o)) return null
	const el = o.el.closest('button, [role="button"], [role="tab"], summary, a') ?? o.el
	const kind = el.getAttribute('role') === 'tab' ? 'tab' : el.tagName === 'SUMMARY' ? 'details' : el.hasAttribute('aria-expanded') ? 'expanded' : 'press'
	return { el, step: kind === 'press' ? { sel: openerSelector(el), kind, text: textOf(el) } : { sel: openerSelector(el), kind } }
}
// The deepest control of a learned way that is on the page and still that control, and the steps from it on.
function wayStep(way: RevealStep[]): { el: Element; steps: RevealStep[] } | null {
	for (let i = way.length - 1; i >= 0; i--) {
		const el = resolve(way[i].sel)
		if (el && drawn(el) && isOpener(el, way[i])) return { el, steps: way.slice(i) }
	}
	return null
}

function find(item: ReviewItem): Found {
	const outcomes = [...item.selectors.map(bySelector), ...item.texts.map((t) => byText(t, item.file))]
	const els = outcomes.flatMap((o) => ('el' in o ? [o.el] : []))
	const misses = outcomes.flatMap((o) => ('miss' in o ? [o.miss] : []))
	const miss = misses.length ? worst(misses) : ''
	if (els.length) return { kind: 'exact', els, miss, count: els.length, way: revealOf(els[0]), inside: insideOf(els[0]) }

	const learned = wayStep(item.way)
	const clicked = learned ? null : clickStep(item.click)
	if (learned || clicked) return { kind: 'trigger', els: [(learned ?? clicked)!.el], miss, count: 0, way: learned?.steps ?? [clicked!.step], inside: '' }

	const seen = outcomes.flatMap((o) => ('seen' in o ? o.seen : []))
	const near = seen.length ? commonAncestor(seen) : null
	const roots = near && fits(near) ? [near] : rootsOf(item.file).filter(fits).slice(0, 1)
	if (roots.length) return { kind: 'around', els: roots, miss, count: 0, way: [], inside: '' }
	return { kind: 'none', els: [], miss, count: 0, way: [], inside: '' }
}

// The union of the elements' boxes, PAD out, in the viewport.
function boxOf(els: Element[]): Rect | null {
	const rs = els.filter(shown).map((el) => el.getBoundingClientRect())
	if (!rs.length) return null
	const x = Math.min(...rs.map((r) => r.left)) - PAD
	const y = Math.min(...rs.map((r) => r.top)) - PAD
	return { x, y, w: Math.max(...rs.map((r) => r.right)) + PAD - x, h: Math.max(...rs.map((r) => r.bottom)) + PAD - y }
}

export function startReview(post: Post) {
	let items: ReviewItem[] = []
	let found = new Map<string, Found>()
	let stale = true
	let last = ''
	let timer = 0
	let raf = 0

	function measure() {
		raf = 0
		if (stale) found = new Map(items.map((i) => [i.id, find(i)]))
		stale = false
		const modal = topModal()
		const boxes: ReviewBox[] = items.map((i) => {
			const f = found.get(i.id)!
			const first = f.els[0]
			const rect = boxOf(f.els)
			return {
				id: i.id,
				kind: f.kind,
				...(rect ? { rect } : {}),
				miss: f.miss,
				tag: first ? first.tagName.toLowerCase() : '',
				text: first ? textOf(first, 40) : '',
				count: f.count,
				inside: f.inside,
				behind: !!modal && !!first && isBehind(first, modal),
				way: f.way,
			}
		})
		const json = JSON.stringify(boxes)
		if (json === last) return
		last = json
		post('review:boxes', { boxes })
	}
	const schedule = () => {
		if (items.length && !raf) raf = requestAnimationFrame(measure)
	}
	const changed = () => {
		stale = true
		if (timer) return
		timer = window.setTimeout(() => {
			timer = 0
			schedule()
		}, SETTLE_MS)
	}
	window.addEventListener('scroll', schedule, { capture: true, passive: true })
	window.addEventListener('resize', schedule)
	new MutationObserver((list) => {
		if (items.length && !list.every((m) => isOurs(m.target))) changed()
	}).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['style', 'class', 'hidden', 'open', 'data-state'] })

	return {
		track(d: ToFrame['review:track']) {
			items = d.items
			last = ''
			stale = true
			schedule()
		},
		scroll({ id }: ToFrame['review:scroll']) {
			const f = found.get(id)
			f?.els[0]?.scrollIntoView({ block: 'center', behavior: 'smooth' })
		},
		routed: changed,
	}
}
